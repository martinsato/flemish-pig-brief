"""Shared ingestion and validation for the Belgian market-price series."""
from datetime import date
import json
import math
from pathlib import Path
import tempfile
import warnings

import pandas as pd

from market_reports import refresh

COUNTRY = "BE"
HISTORY_START = pd.Timestamp("2015-11-16")


def atomic_write(path, content):
    """Replace a file only after all of its bytes have been written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(content)
        tmp.replace(path)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()


def load_rows(series, required_columns, raw_file=None, raw_dir=Path("data/raw")):
    """Load Commission reports with historical seed, or replay archived JSON."""
    raw_dir = Path(raw_dir)
    if raw_file is not None:
        raw = Path(raw_file).read_bytes()
    else:
        today = date.today()
        rows, workbook, metadata = refresh(series, raw_dir, today)
        raw = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    try:
        rows = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{series}: invalid JSON response") from exc
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{series}: expected a nonempty array of records")
    required = set(required_columns) | {"memberStateCode"}
    if any(not required.issubset(row) for row in rows):
        raise ValueError(f"{series}: missing required fields in data response")
    df = pd.DataFrame(rows)
    if not df["memberStateCode"].eq(COUNTRY).all():
        raise ValueError(f"{series}: response contains non-Belgian records")
    if raw_file is None:
        if today.isoformat() == "2026-12-16":
            raise ValueError("Refusing to overwrite the frozen historical seed")
        atomic_write(raw_dir / f"{series}_{today}.xlsx", workbook)
        atomic_write(raw_dir / f"{series}_{today}_provenance.json",
                     json.dumps(metadata, indent=2).encode("utf-8"))
        atomic_write(raw_dir / f"{series}_{today}.json", raw)
    return df


def parse_prices(df):
    df = df.copy()
    df["week_start"] = pd.to_datetime(df["beginDate"], format="%d/%m/%Y", errors="raise")
    prices = df["price"].astype("string").str.replace("€", "", regex=False)
    prices = prices.str.replace(",", ".", regex=False).str.strip()
    df["price_eur"] = pd.to_numeric(prices, errors="raise").astype(float)
    if df["week_start"].isna().any() or not df["price_eur"].map(
        lambda p: math.isfinite(p) and p > 0
    ).all():
        raise ValueError("Missing or non-positive/non-finite price or missing date")
    return df


def validate_history(weeks, label, *, as_of=None, complete=False, max_age_days=28, minimum_coverage=None):
    """Protect the historical model window against truncated/obsolete downloads."""
    weeks = pd.DatetimeIndex(weeks).unique().sort_values()
    if weeks.empty or weeks.min() > HISTORY_START:
        raise ValueError(f"{label}: history must reach at least {HISTORY_START.date()}")
    if complete:
        expected = pd.date_range(HISTORY_START, weeks.max(), freq="7D")
        observed = weeks[weeks >= HISTORY_START]
        if not observed.equals(expected):
            raise ValueError(f"{label}: missing or misaligned historical weeks")
    if minimum_coverage is not None:
        expected = pd.date_range(HISTORY_START, weeks.max(), freq="7D")
        coverage = len(expected.intersection(weeks)) / len(expected)
        if coverage < minimum_coverage:
            raise ValueError(f"{label}: historical coverage is only {coverage:.1%}")
    if as_of is not None:
        age = (pd.Timestamp(as_of).normalize() - weeks.max()).days
        if age < 0:
            raise ValueError(f"{label}: future-dated observation")
        if age > max_age_days:
            raise ValueError(f"{label}: latest observation is {age} days old; refusing stale refresh")
        if age > 14:
            warnings.warn(f"{label}: latest observation is {age} days old", stacklevel=2)


def write_csv(df, path, *, index=False):
    atomic_write(path, df.to_csv(index=index).encode("utf-8"))
