"""Shared ingestion and validation for the Belgian market-price series."""
from datetime import date, datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import warnings

import pandas as pd

BASE_URL = "https://api.tech.ec.europa.eu/agrifood/api"
COUNTRY = "BE"
HISTORY_START = pd.Timestamp("2015-11-16")

# Use a frozen, checked-in historical seed and refresh recent observations
# through the documented inclusive whole-week date filters. Never silently
# fall back to the seed if a live request fails.
ENDPOINTS = {"pigs": "pigmeat/prices", "cereals": "cereal/prices"}
SEED_DATE = "2026-12-16"
OVERLAP_WEEKS = 8
WINDOW_WEEKS = 13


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


def fetch_bytes(series, start, end, attempts=3):
    """Fetch one bounded, inclusive Monday–Sunday date range."""
    if start.weekday() != 0 or end.weekday() != 6 or start > end:
        raise ValueError("API date range must cover complete Monday–Sunday weeks")
    params = {"memberStateCodes": COUNTRY,
              "beginDate": start.strftime("%d/%m/%Y"),
              "endDate": end.strftime("%d/%m/%Y")}
    url = f"{BASE_URL}/{ENDPOINTS[series]}?{urlencode(params)}"
    request = Request(url, headers={"Accept": "application/json",
                                    "User-Agent": "flemish-pig-brief/1.1"})
    for attempt in range(attempts):
        print(f"[market data] {series}: {start} through {end}, "
              f"attempt {attempt + 1}/{attempts}", flush=True)
        try:
            with urlopen(request, timeout=60) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code != 429 and not 500 <= exc.code < 600:
                raise
            if attempt == attempts - 1:
                raise
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            delay = min(60, int(retry_after)) if retry_after.isdigit() else 2 ** (attempt + 1)
            reason = f"HTTP {exc.code}"
        except (URLError, TimeoutError) as exc:
            if attempt == attempts - 1:
                raise
            delay = 2 ** (attempt + 1)
            reason = type(exc).__name__
        print(f"[market data] {series}: {reason}; retrying in {delay}s", flush=True)
        time.sleep(delay)


def decode_rows(raw, series, required_columns, *, allow_empty=False):
    try:
        rows = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{series}: invalid JSON response") from exc
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{series}: expected an array of records")
    if not rows and not allow_empty:
        raise ValueError(f"{series}: expected a nonempty array of records")
    required = set(required_columns) | {"memberStateCode"}
    if any(not required.issubset(row) for row in rows):
        raise ValueError(f"{series}: missing required fields in API response")
    if any(row["memberStateCode"] != COUNTRY for row in rows):
        raise ValueError(f"{series}: response contains non-Belgian records")
    return rows


def week_bounds(row, series):
    """Verify provider dates and preserve actual observations, not guessed weeks."""
    try:
        start = datetime.strptime(row["beginDate"], "%d/%m/%Y").date()
        end = datetime.strptime(row["endDate"], "%d/%m/%Y").date()
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{series}: invalid week dates") from exc
    if start.weekday() != 0 or end != start + timedelta(days=6):
        raise ValueError(f"{series}: invalid Monday–Sunday week")
    return start, end


def refresh_rows(series, required_columns, raw_dir, as_of):
    """Retain frozen history, re-query the recent overlap and all subsequent weeks."""
    seed = Path(raw_dir) / f"{series}_{SEED_DATE}.json"
    if not seed.is_file():
        raise FileNotFoundError(f"{series}: missing historical seed {seed}")
    required = set(required_columns) | {"beginDate", "endDate"}
    seed_bytes = seed.read_bytes()
    history = decode_rows(seed_bytes, series, required)
    weeks = [week_bounds(row, series)[0] for row in history]
    latest = max(weeks)
    if as_of <= date.fromisoformat(SEED_DATE):
        raise ValueError(f"{series}: live refresh must follow the archived seed date")
    # Request only complete weeks; the API filters on the entire Monday–Sunday week.
    through = as_of - timedelta(days=as_of.weekday() + 1)
    start = max(min(weeks), latest - timedelta(weeks=OVERLAP_WEEKS))
    if through < latest + timedelta(days=6):
        raise ValueError(f"{series}: refresh date precedes the seed's latest week")
    retained = [row for row, week in zip(history, weeks) if week < start]
    live = []
    windows = []
    cursor = start
    while cursor <= through:
        end = min(through, cursor + timedelta(weeks=WINDOW_WEEKS, days=-1))
        rows = decode_rows(fetch_bytes(series, cursor, end), series, required,
                           allow_empty=end == through)
        for row in rows:
            week_start, week_end = week_bounds(row, series)
            if week_start < cursor or week_end > end:
                raise ValueError(f"{series}: API returned a week outside the requested range")
        live.extend(rows)
        windows.append({"begin_date": cursor.isoformat(), "end_date": end.isoformat(),
                        "records": len(rows)})
        cursor = end + timedelta(days=1)
    if not live:
        raise ValueError(f"{series}: no live observations returned; refusing archived-only refresh")
    # Replace the entire overlap, rather than duplicating old and revised prices.
    rows = retained + live
    provenance = {"source": BASE_URL + "/" + ENDPOINTS[series], "country": COUNTRY,
                  "refresh_date": as_of.isoformat(), "seed": seed.name,
                  "seed_sha256": hashlib.sha256(seed_bytes).hexdigest(),
                  "retained_seed_records": len(retained), "live_records": len(live),
                  "live_windows": windows}
    print(f"[market data] {series}: {len(retained)} archived + {len(live)} live records", flush=True)
    return rows, provenance


def load_rows(series, required_columns, raw_file=None, raw_dir=Path("data/raw")):
    """Refresh from the API plus frozen history, or replay a saved snapshot offline."""
    raw_dir = Path(raw_dir)
    if raw_file is not None:
        rows = decode_rows(Path(raw_file).read_bytes(), series, required_columns)
    else:
        today = date.today()
        rows, provenance = refresh_rows(series, required_columns, raw_dir, today)
        # Save a reproducible combined snapshot and its provenance separately.
        atomic_write(raw_dir / f"{series}_{today}.json", json.dumps(rows, ensure_ascii=False).encode("utf-8"))
        atomic_write(raw_dir / f"{series}_{today}.provenance.json",
                     json.dumps(provenance, indent=2).encode("utf-8"))
    return pd.DataFrame(rows)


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
