import importlib
from datetime import date, timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, parse_qs

import numpy as np
import pandas as pd

from market_data import (HISTORY_START, SEED_DATE, WINDOW_WEEKS, fetch_bytes,
                         load_rows, parse_prices, refresh_rows, validate_history)
from forecast_model import build_features, forecast, regression_forecast

pigs = importlib.import_module("01_pigs")
feeds = importlib.import_module("02_feed")


class MarketDataTests(unittest.TestCase):
    def pig_rows(self):
        dates = pd.date_range(HISTORY_START, periods=5, freq="7D")
        return pd.DataFrame({
            "beginDate": dates.strftime("%d/%m/%Y"),
            "price": ["€120.00"] * 5,
            "pigClass": ["E"] * 5,
            "unit": ["100 KG"] * 5,
        })

    def feed_rows(self):
        rows = []
        for week in pd.date_range(HISTORY_START, periods=5, freq="7D"):
            for product in feeds.PRODUCTS:
                rows.append(dict(beginDate=week.strftime("%d/%m/%Y"),
                                 price="€190,50", productName=product,
                                 marketName=feeds.MARKET, stageName=feeds.STAGE,
                                 unit="TONNES"))
        return pd.DataFrame(rows)

    def test_api_query_uses_whole_weeks_and_country(self):
        start, end = date(2026, 10, 12), date(2026, 12, 20)
        for series in ("pigs", "cereals"):
            with patch("market_data.urlopen") as mock:
                mock.return_value.__enter__.return_value.read.return_value = b"[]"
                fetch_bytes(series, start, end)
                url = mock.call_args.args[0].full_url
                self.assertEqual(parse_qs(urlparse(url).query), {
                    "memberStateCodes": ["BE"], "beginDate": ["12/10/2026"],
                    "endDate": ["20/12/2026"]})

    def test_retries_transient_error(self):
        with patch("market_data.urlopen") as mock, patch("market_data.time.sleep"):
            response = mock.return_value
            response.__enter__.return_value.read.return_value = b"[]"
            mock.side_effect = [URLError("temporary"), response]
            self.assertEqual(fetch_bytes("pigs", date(2026, 12, 7), date(2026, 12, 13)), b"[]")
            self.assertEqual(mock.call_count, 2)

    def test_repeated_504_is_not_silently_accepted(self):
        error = HTTPError("https://example.test", 504, "timeout", {}, io.BytesIO())
        with patch("market_data.urlopen", side_effect=error) as mock, \
                patch("market_data.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                fetch_bytes("pigs", date(2026, 12, 7), date(2026, 12, 13))
            self.assertEqual(mock.call_count, 3)
            self.assertEqual(sleep.call_count, 2)

    def test_non_retryable_http_error(self):
        with patch("market_data.urlopen", side_effect=HTTPError(
            "https://example.test", 404, "not found", {}, io.BytesIO()
        )) as mock, patch("market_data.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                fetch_bytes("pigs", date(2026, 12, 7), date(2026, 12, 13))
            self.assertEqual(mock.call_count, 1)
            sleep.assert_not_called()

    @staticmethod
    def row(week, price="€100"):
        return {"memberStateCode": "BE", "beginDate": week.strftime("%d/%m/%Y"),
                "endDate": (week + timedelta(days=6)).strftime("%d/%m/%Y"), "price": price}

    def seed(self, directory):
        path = Path(directory) / f"pigs_{SEED_DATE}.json"
        weeks = [date(2026, 9, 7) + timedelta(weeks=n) for n in range(14)]
        path.write_text(json.dumps([self.row(week) for week in weeks]))
        return path

    def test_incremental_refresh_replaces_overlap_and_keeps_old_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = self.seed(tmp)
            original = seed.read_bytes()
            start, through = date(2026, 10, 12), date(2026, 12, 20)
            new = [self.row(start + timedelta(weeks=n), "€120") for n in range(10)]
            with patch("market_data.fetch_bytes", return_value=json.dumps(new).encode()) as fetch:
                rows, metadata = refresh_rows("pigs", {"price"}, Path(tmp), date(2026, 12, 24))
            fetch.assert_called_once_with("pigs", start, through)
            self.assertEqual([row["price"] for row in rows], ["€100"] * 5 + ["€120"] * 10)
            self.assertEqual(seed.read_bytes(), original)
            self.assertEqual(metadata["live_records"], 10)
            self.assertEqual(metadata["retained_seed_records"], 5)

    def test_long_refresh_splits_into_contiguous_bounded_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.seed(tmp)
            def fake_fetch(series, start, end):
                self.assertLessEqual((end - start).days + 1, 7 * WINDOW_WEEKS)
                count = ((end - start).days + 1) // 7
                return json.dumps([self.row(start + timedelta(weeks=n)) for n in range(count)]).encode()
            with patch("market_data.fetch_bytes", side_effect=fake_fetch) as fetch:
                rows, metadata = refresh_rows("pigs", {"price"}, Path(tmp), date(2027, 5, 6))
            self.assertGreater(fetch.call_count, 1)
            self.assertEqual(len({r["beginDate"] for r in rows}), len(rows))
            windows = metadata["live_windows"]
            for previous, following in zip(windows, windows[1:]):
                self.assertEqual(date.fromisoformat(previous["end_date"]) + timedelta(days=1),
                                 date.fromisoformat(following["begin_date"]))
            self.assertEqual(windows[-1]["end_date"], "2027-05-02")

    def test_archived_pig_and_cereal_overlap_reproduces_clean_history(self):
        # Simulate the API returning exactly the archived weekly records for
        # the requested interval, using the real historical seed for both feeds.
        raw_dir = Path(__file__).resolve().parents[1] / "data" / "raw"
        for series, cleaner, fields in (
            ("pigs", pigs.clean_pigs, {"beginDate", "price", "pigClass", "unit"}),
            ("cereals", feeds.clean_feed, {"beginDate", "price", "productName", "marketName", "stageName", "unit"}),
        ):
            with self.subTest(series=series):
                archived = json.loads((raw_dir / f"{series}_{SEED_DATE}.json").read_bytes())
                def fake_fetch(_series, start, end):
                    selected = [r for r in archived if start <= pd.to_datetime(r["beginDate"], format="%d/%m/%Y").date()
                                and pd.to_datetime(r["endDate"], format="%d/%m/%Y").date() <= end]
                    return json.dumps(selected).encode()
                with patch("market_data.fetch_bytes", side_effect=fake_fetch):
                    combined, provenance = refresh_rows(series, fields, raw_dir, date(2026, 12, 24))
                self.assertGreater(provenance["live_records"], 0)
                self.assertEqual(len(combined), len(archived))
                expected = cleaner(pd.DataFrame(archived)).reset_index(drop=True)
                actual = cleaner(pd.DataFrame(combined)).reset_index(drop=True)
                pd.testing.assert_frame_equal(actual, expected)

    def test_refresh_rejects_empty_and_out_of_range_payloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = self.seed(tmp)
            for payload, expected in (([], "no live observations"),
                ([self.row(date(2026, 9, 7))], "outside the requested range")):
                with self.subTest(payload=payload):
                    with patch("market_data.fetch_bytes", return_value=json.dumps(payload).encode()):
                        with self.assertRaisesRegex(ValueError, expected):
                            refresh_rows("pigs", {"price"}, Path(tmp), date(2026, 12, 24))
            self.assertEqual(list(Path(tmp).iterdir()), [seed])

    def test_refresh_failure_does_not_fall_back_to_archived_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = self.seed(tmp)
            with patch("market_data.fetch_bytes", side_effect=TimeoutError("API unavailable")):
                with self.assertRaises(TimeoutError):
                    refresh_rows("pigs", {"price"}, Path(tmp), date(2026, 12, 24))
            self.assertEqual(list(Path(tmp).iterdir()), [seed])

    def test_offline_snapshot_does_not_contact_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            path.write_text(json.dumps([{"memberStateCode": "BE", "price": "€100"}]))
            with patch("market_data.fetch_bytes") as fetch:
                result = load_rows("pigs", {"price"}, raw_file=path)
            fetch.assert_not_called()
            self.assertEqual(len(result), 1)

    def test_invalid_payloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            for payload in ("not json", "[]", '[{"price":"€100"}]',
                            '[{"memberStateCode":"DE","price":"€100"}]'):
                with self.subTest(payload=payload):
                    path.write_text(payload)
                    with self.assertRaises(ValueError):
                        load_rows("pigs", {"price"}, raw_file=path)

    def test_prices_reject_zero_nan_and_infinity(self):
        for price in ["€0", "€-1", None, "inf"]:
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    parse_prices(pd.DataFrame({"beginDate":["16/11/2015"], "price":[price]}))

    def test_pig_exact_duplicates_are_removed_but_conflicts_rejected(self):
        raw = self.pig_rows()
        dup = pd.concat([raw, raw.iloc[[0]]], ignore_index=True)
        self.assertEqual(len(pigs.clean_pigs(dup)), 5)
        dup.loc[5, "price"] = "€125.00"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            pigs.clean_pigs(dup)

    def test_pig_rejects_truncated_or_missing_weeks(self):
        raw = self.pig_rows()
        for subset in (raw.iloc[1:], raw.drop(index=2)):
            with self.assertRaises(ValueError):
                pigs.clean_pigs(subset)

    def test_pig_rejects_wrong_unit(self):
        raw = self.pig_rows()
        raw.loc[1, "unit"] = "P"
        with self.assertRaisesRegex(ValueError, "unit"):
            pigs.clean_pigs(raw)

    def test_feed_prices_preserve_missing_weeks_and_parse_decimal_comma(self):
        raw = self.feed_rows().drop(index=3)
        clean = feeds.clean_feed(raw)
        self.assertEqual(len(clean), 5)
        self.assertEqual(clean.isna().sum().sum(), 1)
        self.assertEqual(clean.iloc[0, 0], 190.5)

    def test_feed_rejects_missing_product_or_wrong_unit(self):
        raw = self.feed_rows()
        with self.assertRaises(ValueError):
            feeds.clean_feed(raw[raw["productName"] != "Feed wheat"])
        raw.loc[1, "unit"] = "KG"
        with self.assertRaisesRegex(ValueError, "unit"):
            feeds.clean_feed(raw)

    def test_history_rejects_stale_or_future_dates(self):
        dates = pd.date_range(HISTORY_START, periods=5, freq="7D")
        with self.assertRaisesRegex(ValueError, "stale"):
            validate_history(dates, "test", as_of=date(2016, 3, 1))
        with self.assertRaisesRegex(ValueError, "future"):
            validate_history(dates, "test", as_of=date(2015, 11, 16))

    def test_feed_history_rejects_large_gaps(self):
        dates = pd.date_range(HISTORY_START, periods=52, freq="7D")
        with self.assertRaisesRegex(ValueError, "coverage"):
            validate_history(dates[[0, -1]], "test", minimum_coverage=0.80)


class ForecastModelTests(unittest.TestCase):
    def test_forecast_does_not_use_prices_after_origin(self):
        dates = pd.date_range(HISTORY_START, periods=250, freq="7D")
        t = np.arange(len(dates))
        y = pd.Series(150 + np.sin(t / 10) * 10 + t / 10, index=dates)
        now = 180
        changed = y.copy()
        changed.iloc[now+1:] += 500
        for h in (1, 4, 8, 12):
            with self.subTest(h=h):
                left = regression_forecast(y, build_features(y), now, h)
                right = regression_forecast(changed, build_features(changed), now, h)
                self.assertAlmostEqual(left, right, places=10)
        self.assertEqual(forecast(y, build_features(y), now, 1), y.iloc[now])


if __name__ == "__main__":
    unittest.main()
