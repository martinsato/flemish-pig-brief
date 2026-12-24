from datetime import date, datetime
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from openpyxl import Workbook

import market_reports as reports
from market_data import load_rows

START = date(2026, 12, 7)
NEXT = date(2026, 12, 14)
AS_OF = date(2026, 12, 24)


def pack(wb):
    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()


def pigs_workbook(bad_unit=False):
    wb = Workbook()
    cover = wb.active
    cover.title = "COVER"
    cover["I2"] = "Last update : "
    cover["J2"] = AS_OF
    for group in reports.PIG_CLASSES:
        ws = wb.create_sheet("Piglet Prices" if group == "Piglet" else f"Class {group} Prices")
        ws["A5"] = ("EU PRICES of PIGLET in EUR / head" if group == "Piglet" else
                    f"EU PRICES of CLASS {group} in EURO/100 kg carcass")
        if bad_unit and group == "E":
            ws["A5"] = "USD/kg"
        # Deliberately put Belgium at column E to test country-header lookup.
        ws["A10"], ws["D10"], ws["E10"] = group, "DE", "BE"
        ws["A11"], ws["D11"], ws["E11"] = "Week beginning date", "EUR", "EUR"
        ws["A12"], ws["D12"], ws["E12"] = START, 999, 130.0
        ws["A13"], ws["D13"], ws["E13"] = NEXT, 888, 136.31
    return pack(wb)


def cereals_workbook():
    wb = Workbook()
    graph = wb.active
    graph.title = "Graphs"
    graph["C1"] = "07/12/2026 - 13/12/2026"
    graph["F1"] = "NEXT UPDATE: THURSDAY 7 JANUARY 2027"
    ws = wb.create_sheet("Data_excl.conf.")
    ws.append(["Member State Code","Detailed Product","Marketing Stage","Ds Currency Short",
               "Dt Begin Period","Dt End Period","Ds Period Type","Vl Euro Price",
               "Fl Is Confidential","Place of Quotation","Nr Week MY"])
    for product in reports.PRODUCTS:
        ws.append(["BE",product,"DEPPROD","EUR",START,date(2026,12,13),"Week",200,0,reports.MARKET,24])
        ws.append(["DE",product,"DEPPROD","EUR",START,date(2026,12,13),"Week",999,0,reports.MARKET,24])
        ws.append(["BE",product,"DEPSILO","EUR",START,date(2026,12,13),"Week",999,0,reports.MARKET,24])
        ws.append(["BE",product,"DEPPROD","EUR",START,date(2026,12,13),"Week",999,1,reports.MARKET,24])
    return pack(wb)


class ReportTests(unittest.TestCase):
    def test_pig_report_uses_belgian_column_and_units(self):
        rows, metadata = reports.parse_report("pigs", pigs_workbook())
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[1]["price"], "€136.31")
        self.assertEqual(rows[0]["unit"], "100 KG")
        self.assertEqual(rows[-1]["unit"], "P")
        self.assertEqual(metadata["publication_date"], AS_OF.isoformat())

    def test_reject_changed_workbook_units(self):
        with self.assertRaisesRegex(ValueError, "unit"):
            reports.parse_report("pigs", pigs_workbook(bad_unit=True))

    def test_cereals_select_only_public_brussels_feed_prices(self):
        rows, metadata = reports.parse_report("cereals", cereals_workbook())
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["price"] == "€200" and r["unit"] == "TONNES" for r in rows))
        self.assertIn("7 JANUARY", metadata["next_update_notice"])

    def test_merge_retains_history_and_records_revisions(self):
        published, _ = reports.parse_report("pigs", pigs_workbook())
        seed = [dict(r, price="€129") for r in published if r["beginDate"] == "07/12/2026"]
        older = dict(seed[0], beginDate="30/11/2026", endDate="06/12/2026")
        combined, details = reports.merge_report("pigs", seed + [older], published, AS_OF)
        self.assertEqual(len(combined), 7)
        self.assertIn(older, combined)
        self.assertEqual(details["E"]["new_observations"], 1)
        self.assertEqual(details["E"]["revisions"][0]["archived_eur"], "129")

    def test_no_overlap_stale_and_conflicting_reports_fail(self):
        published, _ = reports.parse_report("pigs", pigs_workbook())
        seed = [r for r in published if r["beginDate"] == "07/12/2026"]
        with self.assertRaisesRegex(ValueError, "overlap"):
            reports.merge_report("pigs", seed, published[1:], AS_OF)
        with self.assertRaisesRegex(ValueError, "freshness"):
            reports.merge_report("pigs", seed, published, date(2027,2,1))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            reports.merge_report("pigs", seed, published+[dict(published[0],price="€999")], AS_OF)

    def test_missing_known_observation_fails(self):
        published, _ = reports.parse_report("pigs", pigs_workbook())
        older = dict(published[0], beginDate="30/11/2026", endDate="06/12/2026")
        seed = [r for r in published if r["beginDate"] == "07/12/2026"] + [older]
        incomplete = [older] + published[1:]
        # Ensure overlap exists for E but a known interior week is omitted.
        seed.append(published[1])
        with self.assertRaisesRegex(ValueError, "omits"):
            reports.merge_report("pigs", seed, incomplete, AS_OF)

    def test_failed_live_source_never_falls_back_to_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = root / "pigs_2026-12-16.json"
            seed.write_text("[]")
            with patch("market_reports.fetch_workbook", side_effect=TimeoutError("unavailable")):
                with self.assertRaises(TimeoutError):
                    load_rows("pigs", {"price"}, raw_dir=root)
            self.assertEqual(list(root.iterdir()), [seed])

    def test_download_uses_official_workbook_urls_and_retries(self):
        with patch("market_reports.urlopen") as mock, patch("market_reports.time.sleep"):
            response = mock.return_value
            response.__enter__.return_value.read.return_value = b"PK\x03\x04workbook"
            mock.side_effect = [URLError("temporary"), response]
            self.assertEqual(reports.fetch_workbook("pigs"), b"PK\x03\x04workbook")
            self.assertEqual(mock.call_args.args[0].full_url, reports.REPORT_URLS["pigs"])
            self.assertEqual(mock.call_count, 2)

    def test_non_retryable_http_error_and_html_rejected(self):
        with patch("market_reports.urlopen", side_effect=HTTPError(
                reports.REPORT_URLS["pigs"],404,"not found",{},BytesIO())) as mock:
            with self.assertRaises(HTTPError):
                reports.fetch_workbook("pigs")
            self.assertEqual(mock.call_count, 1)
        with patch("market_reports.urlopen") as mock:
            mock.return_value.__enter__.return_value.read.return_value = b"<html>error</html>"
            with self.assertRaisesRegex(ValueError, "XLSX"):
                reports.fetch_workbook("pigs")

    def test_live_load_archives_source_and_provenance(self):
        raw = pigs_workbook()
        published, _ = reports.parse_report("pigs", raw)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = root / "pigs_2026-12-16.json"
            seed.write_text(json.dumps(published[::2]))
            with patch("market_reports.fetch_workbook", return_value=raw), patch("market_data.date") as clock:
                clock.today.return_value = AS_OF
                df = load_rows("pigs", {"price", "pigClass", "beginDate", "unit"}, raw_dir=root)
            self.assertEqual(len(df), 6)
            self.assertEqual((root / "pigs_2026-12-24.xlsx").read_bytes(), raw)
            metadata = json.loads((root / "pigs_2026-12-24_provenance.json").read_text())
            self.assertEqual(metadata["historical_seed"], seed.name)
            self.assertEqual(metadata["series"]["E"]["new_observations"], 1)
            self.assertEqual(len(json.loads((root / "pigs_2026-12-24.json").read_text())), 6)


if __name__ == "__main__":
    unittest.main()
