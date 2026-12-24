"""Descriptive EU Class E weekly price comparisons (no imputation or causal claims)."""
from datetime import date, datetime
import hashlib
from io import BytesIO
import json
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from market_reports import REPORT_URLS

COUNTRIES = ("BE", "BG", "CZ", "DK", "DE", "EE", "IE", "EL", "ES", "FR", "HR",
             "IT", "CY", "LV", "LT", "LU", "HU", "MT", "NL", "AT", "PL", "PT",
             "RO", "SI", "SK", "FI", "SE")
MARKETS = COUNTRIES + ("EU",)
PEERS = ("BE", "DE", "NL", "FR", "DK", "ES", "PL", "EU")
NAMES = dict(zip(MARKETS, ("Belgium", "Bulgaria", "Czechia", "Denmark", "Germany",
    "Estonia", "Ireland", "Greece", "Spain", "France", "Croatia", "Italy", "Cyprus",
    "Latvia", "Lithuania", "Luxembourg", "Hungary", "Malta", "Netherlands",
    "Austria", "Poland", "Portugal", "Romania", "Slovenia", "Slovakia", "Finland",
    "Sweden", "EU (published)")))
MIN_VOLATILITY = 39  # 75% of 52 exact weekly changes
MIN_CORRELATION = 26
SOURCE = REPORT_URLS["pigs"]
UNIT = "EUR/100 kg carcass"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def validate_panel(panel):
    if list(panel.columns) != list(MARKETS):
        raise ValueError("Panel must include all 27 member states and the published EU series in canonical order")
    dates = pd.DatetimeIndex(panel.index)
    if (len(dates) < 2 or dates.hasnans or dates.duplicated().any()
            or (dates.dayofweek != 0).any() or not dates.is_monotonic_increasing):
        raise ValueError("Expected unique, increasing Monday observations")
    if not dates.equals(pd.date_range(dates[0], dates[-1], freq="7D")):
        raise ValueError("Missing calendar rows; source weeks must be explicit, including missing quotes")
    panel = panel.apply(pd.to_numeric, errors="raise").astype(float)
    arr = panel.to_numpy()
    if np.isinf(arr).any() or (arr[np.isfinite(arr)] <= 0).any():
        raise ValueError("Prices must be finite and positive where reported")
    if not panel[["BE", "EU"]].notna().all(axis=1).any():
        raise ValueError("No matched Belgian and EU observations")
    panel.index = dates.rename("week_start")
    return panel


def parse_workbook(raw):
    """Parse the same published workbook already used by Belgian ingestion."""
    book = load_workbook(BytesIO(raw), read_only=True, data_only=True)
    try:
        ws = book["Class E Prices"]
        header = list(ws.iter_rows(min_row=5, max_row=11, values_only=True))
        if header[0][0] != "EU PRICES of CLASS E in EURO/100 kg carcass":
            raise ValueError("Unexpected Class E workbook title/units")
        codes, units = header[5], header[6]
        if "Week" not in str(units[0]) or "Year" != units[1] or "number" not in str(units[2]):
            raise ValueError("Unexpected calendar columns")
        if any(codes.count(code) != 1 for code in MARKETS):
            raise ValueError("Missing or duplicated member-state/EU header")
        col = {code: codes.index(code) for code in MARKETS}
        if any(units[col[code]] != ("EURO" if code == "EU" else "EUR") for code in MARKETS):
            raise ValueError("Unexpected price currency header")
        rows = []
        for record in ws.iter_rows(min_row=12, values_only=True):
            if not isinstance(record[0], (date, datetime)):
                # Non-date footers are allowed, but a price row must have a valid date.
                if isinstance(record[1], (int, float)) and isinstance(record[2], (int, float)):
                    raise ValueError("Price row has no real Excel date")
                continue
            week = record[0].date() if isinstance(record[0], datetime) else record[0]
            if tuple(week.isocalendar()[:2]) != (record[1], record[2]):
                raise ValueError(f"ISO year/week mismatch: {week}")
            values = {}
            for code, idx in col.items():
                value = record[idx]
                if value in (None, "", "c", "(*)"):
                    values[code] = np.nan  # report missing/withheld, not zero
                elif isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"Unexpected {code} value {value!r} in {week}")
                else:
                    values[code] = value
            rows.append({"week_start": week, **values})
        cover = next(book["COVER"].iter_rows(min_row=2, max_row=2, values_only=True))
        if str(cover[8]).strip() != "Last update :" or not isinstance(cover[9], (date, datetime)):
            raise ValueError("Unexpected workbook publication date")
        pub = cover[9].date() if isinstance(cover[9], datetime) else cover[9]
    finally:
        book.close()
    if not rows:
        raise ValueError("No Class E observations")
    return validate_panel(pd.DataFrame(rows).set_index("week_start")), pub


def panel_bytes(panel):
    # Preserve source precision to normal double roundtrip accuracy.
    return panel.to_csv(date_format="%Y-%m-%d", float_format="%.17g", lineterminator="\n").encode()


def metadata_for(panel_raw, workbook_raw, publication, retrieved):
    return {"source_url": SOURCE, "sheet": "Class E Prices", "unit": UNIT,
            "publication_date": publication.isoformat(), "retrieved_on": retrieved.isoformat(),
            "workbook_sha256": sha256(workbook_raw), "panel_csv_sha256": sha256(panel_raw)}


def validate_metadata(meta, panel, raw):
    if (meta["source_url"] != SOURCE or meta["sheet"] != "Class E Prices" or meta["unit"] != UNIT
            or meta["panel_csv_sha256"] != sha256(raw)):
        raise ValueError("Source provenance, unit or CSV hash mismatch")
    workbook_hash = meta["workbook_sha256"]
    if not isinstance(workbook_hash, str) or len(workbook_hash) != 64 or any(c not in "0123456789abcdef" for c in workbook_hash):
        raise ValueError("Invalid source workbook hash")
    pub, retrieved = date.fromisoformat(meta["publication_date"]), date.fromisoformat(meta["retrieved_on"])
    latest = panel.index[-1].date()
    if not latest <= pub <= retrieved or (retrieved - latest).days > 28:
        raise ValueError("Future or stale workbook reference")
    matched = panel[["BE", "EU"]].dropna()
    if (retrieved - matched.index[-1].date()).days > 28:
        raise ValueError("No recent matched BE/EU reference")


def load_snapshot(csv_path, meta_path):
    raw = Path(csv_path).read_bytes()
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    data = pd.read_csv(BytesIO(raw), float_precision="round_trip")
    if data.columns[0] != "week_start":
        raise ValueError("Missing week_start")
    data["week_start"] = pd.to_datetime(data["week_start"], format="%Y-%m-%d", errors="raise")
    panel = validate_panel(data.set_index("week_start"))
    validate_metadata(meta, panel, raw)
    return panel, meta, raw


def load_live(workbook_path, provenance_path, belgian_path, today):
    raw = Path(workbook_path).read_bytes()
    existing = json.loads(Path(provenance_path).read_text(encoding="utf-8"))
    if (existing["source_url"] != SOURCE or existing["workbook_sha256"] != sha256(raw)
            or existing["retrieved_on"] != today.isoformat()):
        raise ValueError("Belgian ingestion provenance mismatch; run current ingestion first")
    panel, publication = parse_workbook(raw)
    if existing["publication_date"] != publication.isoformat():
        raise ValueError("Belgian ingestion publication date mismatch")
    panel_raw = panel_bytes(panel)
    meta = metadata_for(panel_raw, raw, publication, today)
    validate_metadata(meta, panel, panel_raw)
    # The Belgian country column must reconcile with the original pipeline,
    # including the latest Belgian week. Do not mix independent vintages.
    belgium = pd.read_csv(belgian_path, parse_dates=["week_start"]).query("pigClass == 'E'")
    if belgium.week_start.duplicated().any() or not belgium.unit.eq("100 KG").all():
        raise ValueError("Invalid Belgian clean Class E series")
    be = panel.BE.dropna()
    comparison = belgium.set_index("week_start").price_eur.reindex(be.index)
    if (comparison.isna().any() or not np.allclose(comparison, be, rtol=0, atol=1e-8)
            or belgium.week_start.max() != be.index.max()):
        raise ValueError("European workbook BE prices do not reconcile with Belgian pipeline")
    return panel, meta, panel_raw


def exact_change(panel, weeks):
    """Percentage change over exact calendar weeks; no fill or bridging gaps."""
    return 100 * (panel / panel.shift(weeks) - 1)


def calculate(panel):
    panel = validate_panel(panel)
    # Use one common anchor for the entire cross-country snapshot.
    ref = panel[["BE", "EU"]].dropna().index[-1]
    observed = panel.loc[:ref]
    current = observed.loc[ref]
    changes4, changes52 = exact_change(observed, 4), exact_change(observed, 52)
    log_changes = 100 * np.log(observed).diff()
    last52 = log_changes.tail(52)
    summary = []
    for code in MARKETS:
        actual = observed[code].dropna()
        recent = last52[code].dropna()
        price = current[code]
        summary.append({
            "reference_week": ref.date().isoformat(), "market_code": code, "market": NAMES[code],
            "price_eur_100kg": price, "last_observed_week": actual.index[-1].date().isoformat() if len(actual) else "",
            "reported_weeks": len(actual), "calendar_weeks": len(observed),
            "coverage_fraction": len(actual) / len(observed), "change_4w_pct": changes4[code].iloc[-1],
            "change_52w_pct": changes52[code].iloc[-1], "weekly_log_change_sd_52w_pct": (
                recent.std(ddof=1) if len(recent) >= MIN_VOLATILITY else np.nan),
            "weekly_log_change_n_52w": len(recent),
            "spread_to_eu_eur_100kg": price - current.EU,
            "spread_to_eu_pct": 100 * (price / current.EU - 1),
        })
    summary = pd.DataFrame(summary)
    # Pearson association on pairwise overlapping weekly log changes, not price levels.
    pairwise = []
    for code in MARKETS:
        if code == "BE":
            continue
        paired = pd.concat([log_changes.BE.rename("be"), log_changes[code].rename("peer")], axis=1).dropna()
        n = len(paired)
        corr = (paired.be.corr(paired.peer) if n >= MIN_CORRELATION and
                paired.be.std(ddof=1) > 0 and paired.peer.std(ddof=1) > 0 else np.nan)
        pairwise.append({"reference_week": ref.date().isoformat(), "market_code": code,
                         "market": NAMES[code], "matched_weekly_log_changes": n,
                         "pearson_log_change_correlation": corr})
    spread = pd.DataFrame({"week_start": observed.index, "be_eur_100kg": observed.BE.to_numpy(),
                           "eu_eur_100kg": observed.EU.to_numpy(),
                           "be_minus_eu_eur_100kg": (observed.BE - observed.EU).to_numpy(),
                           "be_minus_eu_pct": (100 * (observed.BE / observed.EU - 1)).to_numpy()})
    return ref, summary, pd.DataFrame(pairwise), spread, observed
