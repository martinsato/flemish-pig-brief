import csv
import importlib.util
import io
import json
from contextlib import ExitStack, redirect_stderr
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import URLError


MODULE_PATH = Path(__file__).resolve().parents[1] / "08_summary.py"
SPEC = importlib.util.spec_from_file_location("weekly_summary", MODULE_PATH)
summary = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(summary)


class SummaryTests(unittest.TestCase):
    def write_sources(self, directory):
        signal_path = Path(directory) / "signal.csv"
        forecast_path = Path(directory) / "forecast.csv"
        signal_rows = [
            ("2026-01-05", "100", "200", "5"),
            ("2026-01-12", "140", "200", "7"),
            ("2026-01-19", "160", "200", "8"),
            ("2026-01-26", "120", "200", "6"),
        ]
        with signal_path.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(
                ["week_start", "pig_eur_100kg", "grain_eur_t", "signal"]
            )
            writer.writerows(signal_rows)

        latest_week = date.fromisoformat(signal_rows[-1][0])
        forecast_rows = []
        for horizon, point in [(1, 121), (4, 125), (8, 130), (12, 135)]:
            forecast_rows.append(
                [
                    (latest_week + timedelta(weeks=horizon)).isoformat(),
                    horizon,
                    point,
                    point - 10,
                    point + 10,
                ]
            )
        with forecast_path.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(["week_start", "weeks_ahead", "forecast", "low", "high"])
            writer.writerows(forecast_rows)
        return signal_path, forecast_path

    def test_builds_source_grounded_summary_without_model_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            signal_path, forecast_path = self.write_sources(directory)
            metrics = summary.load_metrics(signal_path, forecast_path)
            text = summary.render_summary(metrics)

        self.assertIn("week starting **2026-01-26**", text)
        self.assertIn("**6.00 kg** of grain", text)
        self.assertIn("historical median is **6.50 kg**", text)
        self.assertIn("EUR 120.00 per 100 kg", text)
        self.assertIn("At **12 weeks** (week starting **2026-04-20**)", text)
        self.assertIn("EUR 135.00 per 100 kg", text)
        self.assertIn("Weather is omitted", text)
        self.assertNotIn("AI-generated", text)
        self.assertIn(
            "AI-generated",
            summary.render_summary(metrics, "Feed affordability appears tighter."),
        )
        self.assertIsNone(summary.get_model_config({}))

    def test_rejects_signal_that_does_not_match_its_source_prices(self):
        with tempfile.TemporaryDirectory() as directory:
            signal_path, forecast_path = self.write_sources(directory)
            text = signal_path.read_text(encoding="utf-8")
            signal_path.write_text(text.replace(",200,5\n", ",200,5.5\n", 1), encoding="utf-8")
            with self.assertRaisesRegex(summary.SummaryError, "does not match its prices"):
                summary.load_metrics(signal_path, forecast_path)

    def test_model_config_requires_endpoint_and_model_and_protects_remote_transport(self):
        with self.assertRaisesRegex(summary.SummaryError, "Set both"):
            summary.get_model_config({"SUMMARY_API_URL": "https://example.test/chat"})
        with self.assertRaisesRegex(summary.SummaryError, "HTTPS"):
            summary.get_model_config(
                {
                    "SUMMARY_API_URL": "http://example.test/chat",
                    "SUMMARY_MODEL": "test-model",
                }
            )
        with self.assertRaisesRegex(summary.SummaryError, "without credentials"):
            summary.get_model_config(
                {
                    "SUMMARY_API_URL": "https://user:pass@example.test/chat",
                    "SUMMARY_MODEL": "test-model",
                }
            )
        config = summary.get_model_config(
            {
                "SUMMARY_API_URL": "http://localhost:11434/v1/chat/completions",
                "SUMMARY_MODEL": "local-model",
            }
        )
        self.assertEqual(config["model"], "local-model")
        self.assertEqual(config["api_key"], "")

    def test_optional_model_receives_categories_and_must_not_return_numbers_or_dates(self):
        class FakeResponse:
            def __init__(self, content):
                self.content = content

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return self.content

        with tempfile.TemporaryDirectory() as directory:
            signal_path, forecast_path = self.write_sources(directory)
            metrics = summary.load_metrics(signal_path, forecast_path)
            config = {
                "endpoint": "https://example.test/v1/chat/completions",
                "model": "test-model",
                "api_key": "test-secret",
            }
            response = json.dumps(
                {"choices": [{"message": {"content": "Feed affordability is tighter than usual."}}]}
            ).encode("utf-8")
            opener = MagicMock()
            opener.open.return_value = FakeResponse(response)
            with patch.object(summary.request, "build_opener", return_value=opener):
                lead = summary.generate_qualitative_lead(metrics, config)

        self.assertEqual(lead, "Feed affordability is tighter than usual.")
        request_call = opener.open.call_args.args[0]
        request_body = json.loads(request_call.data.decode("utf-8"))
        self.assertIn("below its historical median", request_body["messages"][1]["content"])
        self.assertNotRegex(request_body["messages"][1]["content"], r"\d|2026|January")
        self.assertEqual(
            request_call.get_header("Authorization"),
            "Bearer test-secret",
        )

    def test_model_output_with_numeric_or_date_tokens_is_rejected(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return json.dumps(
                    {"choices": [{"message": {"content": "Prices may rise by 4% in January."}}]}
                ).encode("utf-8")

        with tempfile.TemporaryDirectory() as directory:
            signal_path, forecast_path = self.write_sources(directory)
            metrics = summary.load_metrics(signal_path, forecast_path)
            opener = MagicMock()
            opener.open.return_value = FakeResponse()
            with patch.object(summary.request, "build_opener", return_value=opener):
                with self.assertRaisesRegex(summary.SummaryError, "number or date token"):
                    summary.generate_qualitative_lead(
                        metrics,
                        {
                            "endpoint": "https://example.test/v1/chat/completions",
                            "model": "test-model",
                            "api_key": "",
                        },
                    )

    def test_invalid_model_response_shape_is_reported(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return b"[]"

        with tempfile.TemporaryDirectory() as directory:
            signal_path, forecast_path = self.write_sources(directory)
            metrics = summary.load_metrics(signal_path, forecast_path)
            opener = MagicMock()
            opener.open.return_value = FakeResponse()
            with patch.object(summary.request, "build_opener", return_value=opener):
                with self.assertRaisesRegex(summary.SummaryError, "must be an object"):
                    summary.generate_qualitative_lead(
                        metrics,
                        {
                            "endpoint": "https://example.test/v1/chat/completions",
                            "model": "test-model",
                            "api_key": "",
                        },
                    )

    def test_model_network_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            signal_path, forecast_path = self.write_sources(directory)
            metrics = summary.load_metrics(signal_path, forecast_path)
            opener = MagicMock()
            opener.open.side_effect = URLError("offline")
            with patch.object(summary.request, "build_opener", return_value=opener):
                with self.assertRaisesRegex(summary.SummaryError, "LLM request failed"):
                    summary.generate_qualitative_lead(
                        metrics,
                        {
                            "endpoint": "https://example.test/v1/chat/completions",
                            "model": "test-model",
                            "api_key": "",
                        },
                    )

    def test_authenticated_model_requests_do_not_follow_redirects(self):
        handler = summary._RejectRedirectHandler()
        self.assertIsNone(
            handler.redirect_request(None, None, 302, "Found", {}, "https://other.test/")
        )

    def test_configured_model_failure_does_not_replace_existing_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "weekly_summary.md"
            output_path.write_text("previous summary\n", encoding="utf-8")
            with ExitStack() as stack:
                stack.enter_context(patch.object(summary, "load_metrics", return_value={}))
                stack.enter_context(
                    patch.object(summary, "get_model_config", return_value={"endpoint": "x"})
                )
                stack.enter_context(
                    patch.object(
                        summary,
                        "generate_qualitative_lead",
                        side_effect=summary.SummaryError("LLM request failed"),
                    )
                )
                stack.enter_context(patch.object(summary, "OUTPUT_PATH", output_path))
                stack.enter_context(redirect_stderr(io.StringIO()))
                status = summary.main()

            self.assertEqual(status, 1)
            self.assertEqual(output_path.read_text(encoding="utf-8"), "previous summary\n")


if __name__ == "__main__":
    unittest.main()
