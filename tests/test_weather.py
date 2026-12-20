import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "07_weather.py"
SPEC = importlib.util.spec_from_file_location("weather_report", MODULE_PATH)
weather = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(weather)


def sample_payload():
    dates = [
        (datetime(2026, 12, 20) + timedelta(days=index)).date().isoformat()
        for index in range(weather.FORECAST_DAYS)
    ]
    return {
        "timezone": "Europe/Brussels",
        "utc_offset_seconds": 3600,
        "current": {"time": "2026-12-20T13:00"},
        "daily_units": {
            "temperature_2m_min": "°C",
            "temperature_2m_max": "°C",
            "precipitation_sum": "mm",
            "wind_speed_10m_max": "km/h",
        },
        "daily": {
            "time": dates,
            "temperature_2m_min": [2.0] * weather.FORECAST_DAYS,
            "temperature_2m_max": [7.0] * weather.FORECAST_DAYS,
            "precipitation_sum": [0.0] * weather.FORECAST_DAYS,
            "wind_speed_10m_max": [20.0] * weather.FORECAST_DAYS,
        },
    }


FETCHED_AT = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)


class ParseForecastTests(unittest.TestCase):
    def test_parses_fourteen_days_and_records_fetch_time(self):
        result = weather.parse_forecast(sample_payload(), FETCHED_AT)
        self.assertEqual(len(result["days"]), 14)
        self.assertEqual(result["days"][0]["date"], "2026-12-20")
        self.assertEqual(result["fetched_at_utc"], "2026-12-20T12:00:00Z")
        self.assertEqual(result["days"][0]["data_status"], "Complete")

    def test_rejects_stale_or_incomplete_date_coverage(self):
        payload = sample_payload()
        payload["daily"]["time"].pop()
        with self.assertRaisesRegex(weather.WeatherDataError, "exactly 14"):
            weather.parse_forecast(payload, FETCHED_AT)

        payload = sample_payload()
        payload["current"]["time"] = "2026-12-19T13:00"
        with self.assertRaisesRegex(weather.WeatherDataError, "stale"):
            weather.parse_forecast(payload, FETCHED_AT)

    def test_missing_measurement_is_explicit_and_not_a_no_alert_result(self):
        payload = sample_payload()
        payload["daily"]["precipitation_sum"][0] = None
        result = weather.parse_forecast(payload, FETCHED_AT)
        first_day = result["days"][0]
        self.assertIsNone(first_day["precipitation_mm"])
        self.assertEqual(first_day["data_status"], "Partial; missing precipitation")
        self.assertIn("Assessment incomplete: missing precipitation", first_day["alerts"])
        self.assertNotIn("No configured thresholds reached", first_day["alerts"])

    def test_missing_non_alert_measurement_is_still_reported(self):
        payload = sample_payload()
        payload["daily"]["temperature_2m_max"][0] = None
        first_day = weather.parse_forecast(payload, FETCHED_AT)["days"][0]
        self.assertEqual(first_day["data_status"], "Partial; missing maximum temperature")
        self.assertEqual(first_day["alerts"], ["No configured thresholds reached"])

    def test_rejects_missing_daily_series_and_invalid_units(self):
        payload = sample_payload()
        del payload["daily"]["wind_speed_10m_max"]
        with self.assertRaisesRegex(weather.WeatherDataError, "complete wind_speed"):
            weather.parse_forecast(payload, FETCHED_AT)

        payload = sample_payload()
        payload["daily_units"]["precipitation_sum"] = "cm"
        with self.assertRaisesRegex(weather.WeatherDataError, "Unexpected unit"):
            weather.parse_forecast(payload, FETCHED_AT)


class AlertThresholdTests(unittest.TestCase):
    def make_day(self, temperature, precipitation, wind):
        return {
            "minimum_temperature_c": temperature,
            "precipitation_mm": precipitation,
            "maximum_wind_kmh": wind,
        }

    def test_thresholds_are_inclusive_at_the_documented_boundaries(self):
        alerts, missing = weather.classify_alerts(self.make_day(0, 20, 60))
        self.assertEqual(missing, [])
        self.assertEqual(len(alerts), 3)

    def test_values_just_outside_thresholds_do_not_alert(self):
        alerts, missing = weather.classify_alerts(self.make_day(0.1, 19.9, 59.9))
        self.assertEqual(missing, [])
        self.assertEqual(alerts, ["No configured thresholds reached"])

    def test_missing_measurements_are_named(self):
        alerts, missing = weather.classify_alerts(self.make_day(None, None, None))
        self.assertEqual(
            missing,
            ["minimum temperature", "precipitation", "maximum wind"],
        )
        self.assertIn("Assessment incomplete", alerts[0])


class FetchForecastTests(unittest.TestCase):
    def test_network_failure_is_reported_without_a_live_request(self):
        class RequestException(Exception):
            pass

        def fail_request(*args, **kwargs):
            raise RequestException("offline")

        fake_requests = SimpleNamespace(
            RequestException=RequestException,
            get=fail_request,
        )
        with patch.dict(sys.modules, {"requests": fake_requests}):
            with self.assertRaisesRegex(weather.WeatherFetchError, "request failed: offline"):
                weather.fetch_forecast()


class WriteOutlookTests(unittest.TestCase):
    def test_writes_csv_with_partial_measurements_and_metadata(self):
        outlook = weather.parse_forecast(sample_payload(), FETCHED_AT)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outlook.csv"
            weather.write_outlook_csv(outlook, path)
            content = path.read_text(encoding="utf-8")
        self.assertIn("reference_location", content.splitlines()[0])
        self.assertIn("Ghent, Belgium", content)
        self.assertIn("No configured thresholds reached", content)


if __name__ == "__main__":
    unittest.main()
