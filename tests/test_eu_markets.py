from datetime import date, datetime
from io import BytesIO
import importlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd
from openpyxl import Workbook

from eu_markets import (MARKETS, calculate, load_live, load_snapshot, metadata_for,
                        panel_bytes, parse_workbook, sha256, validate_panel, SOURCE)

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/raw/eu_class_e_2026-12-24.csv"
METADATA = ROOT / "data/raw/eu_class_e_2026-12-24_provenance.json"


def workbook_bytes(modify=None):
    """Small synthetic schema fixture; never used as production or archive data."""
    book = Workbook()
    cover = book.active
    cover.title = "COVER"
    cover.cell(2, 9, "Last update :")
    cover.cell(2, 10, datetime(2026, 12, 16))
    ws = book.create_sheet("Class E Prices")
    ws.cell(5, 1, "EU PRICES of CLASS E in EURO/100 kg carcass")
    ws.cell(11, 1, "Week beginning date")
    ws.cell(11, 2, "Year")
    ws.cell(11, 3, "Week number")
    # Reverse all columns to show code-based rather than position-based selection.
    codes = list(reversed(MARKETS))
    for j, code in enumerate(codes, 4):
        ws.cell(10, j, code)
        ws.cell(11, j, "EURO" if code == "EU" else "EUR")
    for i, dt in enumerate((datetime(2026,12,7), datetime(2026,12,14)), 12):
        ws.cell(i, 1, dt)
        ws.cell(i, 2, dt.isocalendar().year)
        ws.cell(i, 3, dt.isocalendar().week)
        for j, code in enumerate(codes, 4):
            ws.cell(i, j, 100 + j + i)
    ws.cell(13, codes.index("DK")+4, "c")
    if modify:
        modify(ws)
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


class EuropeanMarketsTests(unittest.TestCase):
    def panel(self, weeks=60):
        weeks = pd.date_range("2025-01-06", periods=weeks, freq="7D", name="week_start")
        # Vary log changes; DE exactly proportional to Belgium.
        t = np.arange(len(weeks))
        a = 100 + t + np.sin(t) * 2
        panel = pd.DataFrame(np.nan, index=weeks, columns=MARKETS)
        panel["BE"], panel["EU"], panel["DE"] = a, a*1.1, a*1.2
        return panel

    def test_actual_archived_source_hash_and_facts(self):
        panel, meta, raw = load_snapshot(SNAPSHOT, METADATA)
        self.assertEqual(len(panel), 120)
        self.assertEqual(meta["publication_date"], "2026-12-23")
        self.assertEqual(meta["panel_csv_sha256"], sha256(raw))
        ref, stats, corr, spread, _ = calculate(panel)
        self.assertEqual(str(ref.date()), "2026-12-14")
        s = stats.set_index("market_code")
        self.assertAlmostEqual(s.loc["BE","price_eur_100kg"], 136.31)
        self.assertAlmostEqual(s.loc["EU","price_eur_100kg"], 139.2646457844837)
        self.assertEqual(s.drop("EU").price_eur_100kg.notna().sum(), 17)
        self.assertTrue(np.isnan(s.loc["NL","price_eur_100kg"]))
        self.assertEqual(len(corr), 27)
        self.assertEqual(len(spread), 120)

    def test_workbook_country_mapping_and_missing_codes(self):
        panel, pub = parse_workbook(workbook_bytes())
        self.assertEqual(pub, date(2026,12,16))
        self.assertEqual(list(panel.columns), list(MARKETS))
        self.assertTrue(np.isnan(panel.DK.iloc[-1]))
        self.assertAlmostEqual(panel.BE.iloc[-1], 100 + list(reversed(MARKETS)).index("BE") + 4 + 13)

    def test_invalid_workbook_schema_and_prices(self):
        for modify in (
            lambda w: w.cell(5,1,"incorrect"),
            lambda w: w.cell(11,4,"GBP"),
            lambda w: w.cell(10,4,"DE"),
            lambda w: w.cell(13,3,1),
            lambda w: w.cell(13,4,0),
            lambda w: w.cell(13,4,"unknown"),
        ):
            with self.subTest(modify=modify), self.assertRaises(ValueError):
                parse_workbook(workbook_bytes(modify))

    def test_invalid_panel_dates_and_units(self):
        panel = self.panel()
        for malformed in (panel.drop(panel.index[2]), panel.iloc[::-1],
                          pd.concat([panel, panel.iloc[-1:]]), panel.drop(columns=["EU"]),
                          panel.assign(BE=np.inf), panel.assign(BE=-1),
                          panel.assign(BE=np.nan)):
            with self.subTest(shape=malformed.shape), self.assertRaises(ValueError):
                validate_panel(malformed)

    def test_exact_lags_and_sample_sd_without_imputation(self):
        panel = self.panel()
        panel.loc[panel.index[-5], "DE"] = np.nan
        panel.loc[panel.index[-1], "DK"] = 130
        ref, stats, corr, _, _ = calculate(panel)
        s = stats.set_index("market_code")
        self.assertTrue(np.isnan(s.loc["DE","change_4w_pct"]))
        self.assertAlmostEqual(s.loc["BE","change_52w_pct"], (panel.BE.iloc[-1]/panel.BE.iloc[-53]-1)*100)
        self.assertEqual(s.loc["DE","weekly_log_change_n_52w"], 50)
        self.assertAlmostEqual(s.loc["BE","weekly_log_change_sd_52w_pct"], (100*np.log(panel.BE).diff()).tail(52).std())
        self.assertTrue(np.isnan(s.loc["DK","weekly_log_change_sd_52w_pct"]))
        self.assertAlmostEqual(corr.set_index("market_code").loc["DE","pearson_log_change_correlation"],1)
        self.assertEqual(corr.set_index("market_code").loc["DE","matched_weekly_log_changes"],57)

    def test_reference_is_same_week_and_older_quotes_not_substituted(self):
        panel = self.panel()
        panel.loc[panel.index[-1], "EU"] = np.nan
        panel.loc[panel.index[-2], "DE"] = np.nan
        ref, stats, _, spread, _ = calculate(panel)
        self.assertEqual(ref, panel.index[-2])
        row = stats.set_index("market_code").loc["DE"]
        self.assertTrue(np.isnan(row.price_eur_100kg))
        self.assertEqual(row.last_observed_week, str(panel.index[-3].date()))
        self.assertEqual(len(spread), len(panel)-1)

    def test_constant_series_or_too_few_pairs_do_not_return_correlation(self):
        panel = self.panel()
        panel["DE"] = 100.
        panel.loc[panel.index[-20:], "DK"] = panel.BE.iloc[-20:].to_numpy()
        _, stats, corr, _, _ = calculate(panel)
        c = corr.set_index("market_code")
        self.assertTrue(np.isnan(c.loc["DE","pearson_log_change_correlation"]))
        self.assertEqual(c.loc["DK","matched_weekly_log_changes"], 19)
        self.assertTrue(np.isnan(c.loc["DK","pearson_log_change_correlation"]))

    def test_snapshot_rejects_bad_hash_unit_and_stale_vintage(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta_path = Path(tmp) / "meta.json"
            original = json.loads(METADATA.read_text())
            for updates in ({"panel_csv_sha256":"a"*64}, {"unit":"USD"}, {"retrieved_on":"2027-03-01"},
                            {"publication_date":"2027-01-01"}):
                meta_path.write_text(json.dumps({**original, **updates}))
                with self.assertRaises(ValueError):
                    load_snapshot(SNAPSHOT, meta_path)

    def test_live_reconciles_belgian_quotes_and_provenance(self):
        wb = workbook_bytes()
        panel, pub = parse_workbook(wb)
        today = date(2026,12,16)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            workbook, prov, be = tmp/"pigs.xlsx", tmp/"prov.json", tmp/"be.csv"
            workbook.write_bytes(wb)
            prov.write_text(json.dumps({"source_url":SOURCE,"workbook_sha256":sha256(wb),
                                        "retrieved_on":today.isoformat(),"publication_date":pub.isoformat()}))
            data = pd.DataFrame({"week_start":panel.index,"price_eur":panel.BE.to_numpy(),
                                 "pigClass":"E","unit":"100 KG"})
            data.to_csv(be,index=False)
            got, _, _ = load_live(workbook,prov,be,today)
            pd.testing.assert_frame_equal(got,panel)
            data.loc[0,"price_eur"] += 1
            data.to_csv(be,index=False)
            with self.assertRaisesRegex(ValueError,"do not reconcile"):
                load_live(workbook,prov,be,today)

    def test_report_outputs_with_missingness_and_provenance(self):
        panel, meta, raw = load_snapshot(SNAPSHOT,METADATA)
        with tempfile.TemporaryDirectory() as out:
            out=Path(out)
            importlib.import_module("10_eu_markets").run(panel,meta,raw,out)
            self.assertEqual((out/"eu_class_e_prices.csv").read_bytes(),raw)
            self.assertIn("10 member-state quotations are unavailable", (out/"eu_market_comparison.md").read_text())
            self.assertGreater((out/"eu_market_comparison.png").stat().st_size,1000)
            s=pd.read_csv(out/"eu_market_statistics.csv")
            self.assertEqual(len(s),28)
            self.assertTrue(np.isnan(s.set_index("market_code").loc["DK","price_eur_100kg"]))


if __name__ == "__main__":
    unittest.main()
