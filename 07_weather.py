"""Fetch and report a 14-day weather outlook for Ghent, Belgium."""

import csv
from datetime import date, datetime, timedelta, timezone
import math
from pathlib import Path
import sys

API_URL = "https://api.open-meteo.com/v1/forecast"
LOCATION = "Ghent, Belgium"
LATITUDE = 51.05
LONGITUDE = 3.72
TIMEZONE = "Europe/Brussels"
FORECAST_DAYS = 14
MAX_CURRENT_AGE = timedelta(hours=6)

ALERT_THRESHOLDS = {
    "minimum_temperature_c": 0.0,
    "precipitation_mm": 20.0,
    "maximum_wind_kmh": 60.0,
}

DAILY_FIELDS = {
    "temperature_2m_min": "minimum_temperature_c",
    "temperature_2m_max": "maximum_temperature_c",
    "precipitation_sum": "precipitation_mm",
    "wind_speed_10m_max": "maximum_wind_kmh",
}

DAILY_UNITS = {
    "temperature_2m_min": "°C",
    "temperature_2m_max": "°C",
    "precipitation_sum": "mm",
    "wind_speed_10m_max": "km/h",
}

FIELD_LABELS = {
    "minimum_temperature_c": "minimum temperature",
    "maximum_temperature_c": "maximum temperature",
    "precipitation_mm": "precipitation",
    "maximum_wind_kmh": "maximum wind",
}

CSV_FIELDS = [
    "date",
    "minimum_temperature_c",
    "maximum_temperature_c",
    "precipitation_mm",
    "maximum_wind_kmh",
    "alerts",
    "data_status",
    "fetched_at_utc",
    "reference_location",
    "latitude",
    "longitude",
]


class WeatherDataError(ValueError):
    """Raised when an API response cannot be safely reported as a forecast."""


class WeatherFetchError(RuntimeError):
    """Raised when Open-Meteo cannot be reached or returns invalid JSON."""


def fetch_forecast():
    """Return the Open-Meteo JSON payload and the unchanged response bytes."""
    try:
        import requests
    except ImportError as exc:
        raise WeatherFetchError(
            "The requests package is required. Install project dependencies "
            "with: pip install numpy pandas requests matplotlib"
        ) from exc

    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "timezone": TIMEZONE,
        "forecast_days": FORECAST_DAYS,
        "current": "temperature_2m",
        "daily": ",".join(DAILY_FIELDS),
        "wind_speed_unit": "kmh",
    }
    try:
        response = requests.get(API_URL, params=params, timeout=30)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise WeatherFetchError(f"Open-Meteo request failed: {exc}") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise WeatherFetchError("Open-Meteo returned invalid JSON.") from exc
    return payload, response.content


def _number_or_missing(value, field, forecast_date):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WeatherDataError(
            f"Invalid {field} value for {forecast_date}: expected a number or null."
        )
    number = float(value)
    if not math.isfinite(number):
        raise WeatherDataError(
            f"Invalid {field} value for {forecast_date}: value is not finite."
        )
    return number


def _parse_current_time(payload, fetched_at):
    current = payload.get("current")
    if not isinstance(current, dict) or not isinstance(current.get("time"), str):
        raise WeatherDataError("Forecast is missing its current-time timestamp.")

    try:
        current_time = datetime.fromisoformat(current["time"])
    except ValueError as exc:
        raise WeatherDataError("Forecast has an invalid current-time timestamp.") from exc

    offset = payload.get("utc_offset_seconds")
    if isinstance(offset, bool) or not isinstance(offset, int):
        raise WeatherDataError("Forecast is missing a valid UTC offset.")

    if current_time.tzinfo is None:
        current_time_utc = (
            current_time - timedelta(seconds=offset)
        ).replace(tzinfo=timezone.utc)
    else:
        current_time_utc = current_time.astimezone(timezone.utc)

    fetched_at_utc = fetched_at.astimezone(timezone.utc)
    if abs(fetched_at_utc - current_time_utc) > MAX_CURRENT_AGE:
        raise WeatherDataError(
            "Forecast is stale: its current-time timestamp is more than "
            "6 hours from the time it was fetched."
        )
    return current_time.date(), fetched_at_utc.isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def classify_alerts(day):
    """Return threshold alerts and any measurements preventing a full assessment."""
    alerts = []
    missing = []

    minimum = day["minimum_temperature_c"]
    if minimum is None:
        missing.append(FIELD_LABELS["minimum_temperature_c"])
    elif minimum <= ALERT_THRESHOLDS["minimum_temperature_c"]:
        alerts.append("Freezing-temperature threshold (minimum <=0 C)")

    precipitation = day["precipitation_mm"]
    if precipitation is None:
        missing.append(FIELD_LABELS["precipitation_mm"])
    elif precipitation >= ALERT_THRESHOLDS["precipitation_mm"]:
        alerts.append("High daily precipitation threshold (>=20 mm)")

    wind = day["maximum_wind_kmh"]
    if wind is None:
        missing.append(FIELD_LABELS["maximum_wind_kmh"])
    elif wind >= ALERT_THRESHOLDS["maximum_wind_kmh"]:
        alerts.append("High wind threshold (10 m max >=60 km/h)")

    if missing:
        alerts.append("Assessment incomplete: missing " + ", ".join(missing))
    elif not alerts:
        alerts.append("No configured thresholds reached")

    return alerts, missing


def parse_forecast(payload, fetched_at):
    """Validate an Open-Meteo response and return daily rows for the report."""
    if not isinstance(payload, dict):
        raise WeatherDataError("Open-Meteo response must be a JSON object.")
    if payload.get("error"):
        reason = payload.get("reason", "unspecified API error")
        raise WeatherDataError(f"Open-Meteo API error: {reason}")
    if payload.get("timezone") != TIMEZONE:
        raise WeatherDataError(
            f"Unexpected forecast timezone: {payload.get('timezone')!r}."
        )
    if not isinstance(fetched_at, datetime) or fetched_at.tzinfo is None:
        raise WeatherDataError("Fetch time must include a timezone.")

    first_date, fetched_at_utc = _parse_current_time(payload, fetched_at)
    daily = payload.get("daily")
    if not isinstance(daily, dict):
        raise WeatherDataError("Forecast is missing daily data.")

    dates = daily.get("time")
    if not isinstance(dates, list) or len(dates) != FORECAST_DAYS:
        raise WeatherDataError(
            f"Forecast must contain exactly {FORECAST_DAYS} daily dates."
        )

    parsed_dates = []
    for value in dates:
        if not isinstance(value, str):
            raise WeatherDataError("Forecast contains an invalid daily date.")
        try:
            parsed_dates.append(date.fromisoformat(value))
        except ValueError as exc:
            raise WeatherDataError(f"Forecast contains an invalid date: {value!r}.") from exc

    expected_dates = [first_date + timedelta(days=index) for index in range(FORECAST_DAYS)]
    if parsed_dates != expected_dates:
        raise WeatherDataError(
            "Forecast dates are stale, incomplete, or not consecutive; "
            "expected 14 days starting on the current local date."
        )

    units = payload.get("daily_units")
    if not isinstance(units, dict):
        raise WeatherDataError("Forecast is missing daily measurement units.")
    for api_field, expected_unit in DAILY_UNITS.items():
        if units.get(api_field) != expected_unit:
            raise WeatherDataError(
                f"Unexpected unit for {api_field}: {units.get(api_field)!r}."
            )

    values_by_field = {}
    for api_field in DAILY_FIELDS:
        values = daily.get(api_field)
        if not isinstance(values, list) or len(values) != FORECAST_DAYS:
            raise WeatherDataError(
                f"Forecast is missing a complete {api_field} series."
            )
        values_by_field[api_field] = values

    days = []
    for index, forecast_date in enumerate(parsed_dates):
        day = {"date": forecast_date.isoformat()}
        for api_field, output_field in DAILY_FIELDS.items():
            day[output_field] = _number_or_missing(
                values_by_field[api_field][index], api_field, forecast_date
            )

        minimum = day["minimum_temperature_c"]
        maximum = day["maximum_temperature_c"]
        if minimum is not None and maximum is not None and minimum > maximum:
            raise WeatherDataError(
                f"Minimum temperature exceeds maximum temperature for {forecast_date}."
            )
        for field in ("precipitation_mm", "maximum_wind_kmh"):
            if day[field] is not None and day[field] < 0:
                raise WeatherDataError(
                    f"{field} cannot be negative for {forecast_date}."
                )

        alerts, _ = classify_alerts(day)
        day["alerts"] = alerts
        missing_measurements = [
            FIELD_LABELS[output_field]
            for output_field in DAILY_FIELDS.values()
            if day[output_field] is None
        ]
        day["data_status"] = (
            "Complete"
            if not missing_measurements
            else "Partial; missing " + ", ".join(missing_measurements)
        )
        days.append(day)

    return {
        "fetched_at_utc": fetched_at_utc,
        "reference_location": LOCATION,
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "days": days,
    }


def write_outlook_csv(outlook, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for day in outlook["days"]:
            row = {field: day.get(field) for field in CSV_FIELDS}
            row.update({
                "alerts": "; ".join(day["alerts"]),
                "fetched_at_utc": outlook["fetched_at_utc"],
                "reference_location": outlook["reference_location"],
                "latitude": outlook["latitude"],
                "longitude": outlook["longitude"],
            })
            writer.writerow(row)


def _display_value(value, unit):
    if value is None:
        return "Unavailable"
    return f"{value:g}{unit}"


def print_outlook(outlook):
    print(
        f"14-day weather outlook for {outlook['reference_location']} "
        f"({outlook['latitude']}, {outlook['longitude']})"
    )
    print(f"Fetched: {outlook['fetched_at_utc']}")
    print(
        "Thresholds: minimum temperature <=0 C; precipitation >=20 mm/day; "
        "maximum 10 m wind >=60 km/h."
    )
    print("Thresholds are informational only, not veterinary or operational advice.")
    for day in outlook["days"]:
        values = (
            f"min {_display_value(day['minimum_temperature_c'], ' C')}, "
            f"max {_display_value(day['maximum_temperature_c'], ' C')}, "
            f"rain {_display_value(day['precipitation_mm'], ' mm')}, "
            f"wind {_display_value(day['maximum_wind_kmh'], ' km/h')}"
        )
        print(f"{day['date']}: {values} | {'; '.join(day['alerts'])}")


def main():
    try:
        payload, response_bytes = fetch_forecast()
        fetched_at = datetime.now(timezone.utc)
        raw_directory = Path("data/raw")
        raw_directory.mkdir(parents=True, exist_ok=True)
        raw_path = raw_directory / f"weather_{fetched_at.date().isoformat()}.json"
        raw_path.write_bytes(response_bytes)

        outlook = parse_forecast(payload, fetched_at)
        output_path = Path("data/clean/weather_outlook.csv")
        write_outlook_csv(outlook, output_path)
    except (WeatherFetchError, WeatherDataError, OSError) as exc:
        print(f"Weather outlook unavailable: {exc}", file=sys.stderr)
        return 1

    print_outlook(outlook)
    print(f"CSV written to {output_path}. Raw API response saved to {raw_path}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
