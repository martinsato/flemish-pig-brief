"""One acquisition per location; no fabrication or silent reuse of stale weather."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import os

TZ = ZoneInfo("Europe/Brussels")
API = "https://api.open-meteo.com/v1/forecast"
LOCATIONS = {"roeselare": (50.95, 3.13), "ghent": (51.05, 3.72), "turnhout": (51.32, 4.94)}
FIELDS = {"temperature_2m_min": ("°C", "min_c"),
          "temperature_2m_max": ("°C", "max_c"),
          "precipitation_sum": ("mm", "rain_mm"),
          "wind_gusts_10m_max": ("km/h", "gust_kmh")}
COLUMNS = ["location", "retrieved_utc", "date", "min_c", "max_c", "rain_mm", "gust_kmh"]
OUT = Path(__file__).resolve().parent / "data/clean/weather_forecast.csv"


def fetch(location, coords):
    params = {"latitude": coords[0], "longitude": coords[1],
              "timezone": "Europe/Brussels", "forecast_days": 14,
              "daily": ",".join(FIELDS), "temperature_unit": "celsius",
              "precipitation_unit": "mm", "wind_speed_unit": "kmh"}
    request = Request(API + "?" + urlencode(params), headers={"User-Agent": "FlemishPigBrief/1.0"})
    with urlopen(request, timeout=30) as resp:
        return json.load(resp)


def normalize(payload, location, retrieved):
    if location not in LOCATIONS or retrieved.tzinfo is None:
        raise ValueError("Invalid location or retrieval time")
    if payload.get("timezone") != "Europe/Brussels" or payload.get("error"):
        raise ValueError("Wrong weather timezone or upstream error")
    # Open-Meteo returns the nearest model grid cell. Reject an unrelated grid.
    lat, lon = LOCATIONS[location]
    for key, expected in (("latitude", lat), ("longitude", lon)):
        value = payload.get(key)
        if not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value - expected) > 0.3:
            raise ValueError("Wrong weather location")
    daily, units = payload["daily"], payload["daily_units"]
    start = retrieved.astimezone(TZ).date()
    dates = [(start + timedelta(days=n)).isoformat() for n in range(14)]
    if daily.get("time") != dates or units.get("time") != "iso8601":
        raise ValueError("Forecast must cover 14 consecutive local days starting today")
    for field, (unit, _) in FIELDS.items():
        if units.get(field) != unit or not isinstance(daily.get(field), list) or len(daily[field]) != 14:
            raise ValueError(f"Bad weather unit or incomplete field: {field}")
    stamp = retrieved.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    for n, day in enumerate(dates):
        row = dict(location=location, retrieved_utc=stamp, date=day)
        for field, (_, col) in FIELDS.items():
            value = daily[field][n]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"Invalid weather value for {field}")
            row[col] = value
        if not (-60 <= row["min_c"] <= row["max_c"] <= 60 and
                0 <= row["rain_mm"] <= 500 and 0 <= row["gust_kmh"] <= 300):
            raise ValueError("Implausible weather observation")
        rows.append(row)
    return rows


def refresh(output=OUT, retrieve=fetch, now=None):
    """Replace the whole file atomically only after all locations validate."""
    retrieved = now or datetime.now(timezone.utc)
    rows = []
    for location, coords in LOCATIONS.items():
        rows.extend(normalize(retrieve(location, coords), location, retrieved))
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8",
                                         dir=output.parent, delete=False) as handle:
            tmp = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, output)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return rows


if __name__ == "__main__":
    print(f"Validated {len(refresh())} Open-Meteo daily weather rows.")
