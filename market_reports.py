"""Read the European Commission's official weekly market-price workbooks.

The reports publish a rolling window. Keep the older frozen history and
replace observations in the published window with the official report values.
No scraping of charts, imputation, or request to the Agri-food JSON API.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
from io import BytesIO
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from openpyxl import load_workbook

REPORT_URLS = {
    "pigs": "https://agriculture.ec.europa.eu/document/download/8ecf65ae-208f-4630-8958-05bf13f09575_en?filename=pig-weekly-prices-eu_en.xlsx",
    "cereals": "https://circabc.europa.eu/rest/download/2f167193-3c01-46fb-b1da-a951cbb4b0db",
}
SEED_DATE = "2026-12-16"
MARKET = "Brussel - Bruxelles"
STAGE = "Departure from farm or from production area - on truck or other transport means"
PRODUCTS = ("Feed wheat", "Feed barley")
PIG_CLASSES = ("E", "S", "Piglet")
MAX_BYTES = 30 * 1024 * 1024


def fetch_workbook(series, attempts=3):
    request = Request(REPORT_URLS[series], headers={
        "Accept": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "User-Agent": "flemish-pig-brief/1.0",
    })
    for attempt in range(attempts):
        try:
            print(f"{series}: downloading Commission workbook (attempt {attempt + 1})", flush=True)
            with urlopen(request, timeout=60) as response:
                raw = response.read(MAX_BYTES + 1)
            if not raw.startswith(b"PK\x03\x04") or len(raw) > MAX_BYTES:
                raise ValueError(f"{series}: response is not a supported XLSX workbook")
            return raw
        except HTTPError as exc:
            if (exc.code != 429 and not 500 <= exc.code < 600) or attempt == attempts - 1:
                raise
            retry = exc.headers.get("Retry-After", "") if exc.headers else ""
            delay = min(60, int(retry)) if retry.isdigit() else 2 ** (attempt + 1)
        except (URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            delay = 2 ** (attempt + 1)
        time.sleep(delay)


def _price(value):
    # Source cells must be numeric, not suppressed observations or Excel errors.
    try:
        result = Decimal(str(value).replace("€", "").replace(",", ".").strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid price: {value!r}") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError(f"Invalid price: {value!r}")
    return result


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise ValueError(f"Expected Excel date, got {value!r}")


def _date(value):
    return datetime.strptime(value, "%d/%m/%Y").date()


def _base(week, price, unit):
    if week.weekday() != 0:
        raise ValueError(f"Expected a Monday week start, got {week}")
    return dict(memberStateCode="BE", memberStateName="Belgium",
                beginDate=week.strftime("%d/%m/%Y"),
                endDate=(week + timedelta(days=6)).strftime("%d/%m/%Y"),
                price=f"€{_price(price):f}", unit=unit,
                weekNumber=week.isocalendar().week)


def parse_pigs(workbook):
    rows = []
    for group in PIG_CLASSES:
        name = "Piglet Prices" if group == "Piglet" else f"Class {group} Prices"
        label = ("EU PRICES of PIGLET in EUR / head" if group == "Piglet"
                 else f"EU PRICES of CLASS {group} in EURO/100 kg carcass")
        ws = workbook[name]
        units = "P" if group == "Piglet" else "100 KG"
        # The country header can move; never infer Belgium from a column index.
        headers = list(ws.iter_rows(min_row=5, max_row=11, values_only=True))
        if headers[0][0] != label:
            raise ValueError(f"{name}: unexpected unit/title")
        countries = headers[5]
        if countries.count("BE") != 1:
            raise ValueError(f"{name}: expected one BE column")
        col = countries.index("BE")
        if "Week" not in str(headers[6][0]) or headers[6][col] != "EUR":
            raise ValueError(f"{name}: unexpected date/currency header")
        for record in ws.iter_rows(min_row=12, values_only=True):
            if not isinstance(record[0], (date, datetime)):
                continue
            value = record[col]
            if value in (None, "", "c", "(*)"):
                continue
            if not isinstance(value, (int, float)):
                raise ValueError(f"{name}: nonnumeric Belgian price at {record[0]}")
            rows.append(dict(_base(_day(record[0]), value, units), pigClass=group))
    cover = list(workbook["COVER"].iter_rows(min_row=2, max_row=2, values_only=True))[0]
    if str(cover[8]).strip() != "Last update :":
        raise ValueError("Pig workbook: unexpected publication-date header")
    return rows, {"publication_date": _day(cover[9]).isoformat()}


def parse_cereals(workbook):
    data = iter(workbook["Data_excl.conf."].values)
    header = next(data)
    columns = ("Member State Code", "Detailed Product", "Marketing Stage",
               "Ds Currency Short", "Dt Begin Period", "Dt End Period",
               "Ds Period Type", "Vl Euro Price", "Fl Is Confidential",
               "Place of Quotation", "Nr Week MY")
    if any(header.count(name) != 1 for name in columns):
        raise ValueError("Cereals workbook: missing/ambiguous price columns")
    idx = {name: header.index(name) for name in columns}
    rows = []
    for record in data:
        if (record[idx["Member State Code"]] != "BE"
                or record[idx["Detailed Product"]] not in PRODUCTS
                or record[idx["Place of Quotation"]] != MARKET
                or record[idx["Marketing Stage"]] != "DEPPROD"
                or record[idx["Ds Period Type"]] != "Week"):
            continue
        if record[idx["Fl Is Confidential"]] != 0:
            continue
        if record[idx["Ds Currency Short"]] != "EUR":
            raise ValueError("Cereals workbook: unexpected currency")
        week = _day(record[idx["Dt Begin Period"]])
        if _day(record[idx["Dt End Period"]]) != week + timedelta(days=6):
            raise ValueError("Cereals workbook: unexpected weekly period")
        value = record[idx["Vl Euro Price"]]
        if value is None:
            continue
        if not isinstance(value, (int, float)):
            raise ValueError("Cereals workbook: nonnumeric price")
        row = _base(week, value, "TONNES")
        row.update(productName=record[idx["Detailed Product"]], marketName=MARKET,
                   stageName=STAGE, weekNumber=record[idx["Nr Week MY"]])
        rows.append(row)
    graph = next(workbook["Graphs"].iter_rows(min_row=1, max_row=1, values_only=True))
    return rows, {"reported_week": str(graph[2]), "next_update_notice": str(graph[5] or "")}


def parse_report(series, raw):
    workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
    try:
        return (parse_pigs if series == "pigs" else parse_cereals)(workbook)
    finally:
        workbook.close()


def _group(series, row):
    if row["memberStateCode"] != "BE":
        raise ValueError("Expected Belgian observations")
    if series == "pigs":
        return row["pigClass"] if row["pigClass"] in PIG_CLASSES else None
    if row["marketName"] == MARKET and row["stageName"] == STAGE and row["productName"] in PRODUCTS:
        return row["productName"]
    return None


def _index(series, rows):
    result = {}
    for row in rows:
        group = _group(series, row)
        if group is None:
            continue
        expected_unit = ("TONNES" if series == "cereals" else
                         "P" if group == "Piglet" else "100 KG")
        if row["unit"] != expected_unit:
            raise ValueError(f"{group}: unexpected price unit")
        week = _date(row["beginDate"])
        key = (group, week)
        if key in result and _price(result[key]["price"]) != _price(row["price"]):
            raise ValueError(f"{group}: conflicting prices for {week}")
        result[key] = row
    return result


def merge_report(series, seed, report, as_of):
    old, new = _index(series, seed), _index(series, report)
    groups = PIG_CLASSES if series == "pigs" else PRODUCTS
    details = {}
    for group in groups:
        previous = {week for g, week in old if g == group}
        published = {week for g, week in new if g == group}
        common = previous & published
        if not common:
            raise ValueError(f"{group}: no overlap with archived history")
        latest = max(published)
        if latest < max(previous):
            raise ValueError(f"{group}: report is older than archived history")
        age = (as_of - latest).days
        max_age = 28 if series == "pigs" else 56
        if age < 0 or age > max_age:
            raise ValueError(f"{group}: report observation outside freshness limits ({age} days)")
        absent = {week for week in previous if min(published) <= week <= latest} - published
        if absent:
            raise ValueError(f"{group}: report omits {len(absent)} archived observations in its coverage")
        revisions = []
        for week in sorted(common):
            before = _price(old[group, week]["price"])
            after = _price(new[group, week]["price"])
            if before != after:
                revisions.append({"week_start": week.isoformat(),
                                  "archived_eur": str(before), "reported_eur": str(after)})
        details[group] = {
            "first_report_week": min(published).isoformat(),
            "latest_report_week": latest.isoformat(),
            "overlapping_observations": len(common),
            "new_observations": len(published - previous),
            "revisions": revisions,
        }
    # Keep older history and unrelated series exactly as archived. Replace only
    # published observations, including official revisions. Never invent weeks.
    combined = [row for row in seed
                if (_group(series, row), _date(row["beginDate"])) not in new]
    combined.extend(new.values())
    return combined, details


def refresh(series, raw_dir, as_of):
    seed_path = Path(raw_dir) / f"{series}_{SEED_DATE}.json"
    seed_raw = seed_path.read_bytes()
    raw = fetch_workbook(series)
    report, metadata = parse_report(series, raw)
    if "publication_date" in metadata and date.fromisoformat(metadata["publication_date"]) > as_of:
        raise ValueError("Pig workbook: future publication date")
    combined, details = merge_report(series, json.loads(seed_raw), report, as_of)
    metadata.update({
        "source_url": REPORT_URLS[series],
        "workbook_sha256": hashlib.sha256(raw).hexdigest(),
        "retrieved_on": as_of.isoformat(),
        "historical_seed": seed_path.name,
        "historical_seed_sha256": hashlib.sha256(seed_raw).hexdigest(),
        "series": details,
    })
    print(json.dumps(metadata, indent=2), flush=True)
    return combined, raw, metadata
