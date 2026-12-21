import importlib
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import numpy as np
import pandas as pd

from market_data import HISTORY_START, fetch_bytes, load_rows, parse_prices, validate_history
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

    def test_api_query_requests_all_belgian_history(self):
        for series in ("pigs", "cereals"):
            with patch("market_data.urlopen") as mock:
                mock.return_value.__enter__.return_value.read.return_value = b"[]"
                fetch_bytes(series)
                url = mock.call_args.args[0].full_url
                self.assertEqual(url.split("?")[1], "memberStateCodes=BE")

    def test_retries_transient_error(self):
        with patch("market_data.urlopen") as mock, patch("market_data.time.sleep"):
            response = mock.return_value
            response.__enter__.return_value.read.return_value = b"[]"
            mock.side_effect = [URLError("temporary"), response]
            self.assertEqual(fetch_bytes("pigs"), b"[]")
            self.assertEqual(mock.call_count, 2)

    def test_non_retryable_http_error(self):
        with patch("market_data.urlopen", side_effect=HTTPError(
            "https://example.test", 404, "not found", {}, io.BytesIO()
        )) as mock, patch("market_data.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                fetch_bytes("pigs")
            self.assertEqual(mock.call_count, 1)
            sleep.assert_not_called()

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
