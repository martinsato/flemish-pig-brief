"""Shared ingestion and validation for the Belgian market-price series."""
from datetime import date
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

# Both price endpoints accept memberStateCodes, beginDate/endDate and
# marketingYears (different formats); "years" is not a documented filter.
# Request all Belgian history, not just the current calendar year.
ENDPOINTS = {"pigs": "pigmeat/prices", "cereals": "cereal/prices"}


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


def fetch_bytes(series, attempts=3):
    url = f"{BASE_URL}/{ENDPOINTS[series]}?{urlencode({'memberStateCodes': COUNTRY})}"
    request = Request(url, headers={"Accept": "application/json",
                                    "User-Agent": "flemish-pig-brief/1.0"})
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=60) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code != 429 and not 500 <= exc.code < 600:
                raise
            if attempt == attempts - 1:
                raise
            # Respect a numeric Retry-After from the service, up to 60 seconds.
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            delay = min(60, int(retry_after)) if retry_after.isdigit() else 2 ** (attempt + 1)
        except (URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            delay = 2 ** (attempt + 1)
        time.sleep(delay)


def load_rows(series, required_columns, raw_file=None, raw_dir=Path("data/raw")):
    """Load live data or replay an archived API JSON without network access."""
    raw = Path(raw_file).read_bytes() if raw_file is not None else fetch_bytes(series)
    try:
        rows = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{series}: invalid JSON response") from exc
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{series}: expected a nonempty array of records")
    required = set(required_columns) | {"memberStateCode"}
    if any(not required.issubset(row) for row in rows):
        raise ValueError(f"{series}: missing required fields in API response")
    df = pd.DataFrame(rows)
    if not df["memberStateCode"].eq(COUNTRY).all():
        raise ValueError(f"{series}: response contains non-Belgian records")
    if raw_file is None:
        atomic_write(raw_dir / f"{series}_{date.today()}.json", raw)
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
