import csv
import json
import os
import re
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from urllib import error, parse, request


SIGNAL_PATH = Path("data/clean/signal.csv")
FORECAST_PATH = Path("data/clean/forecast.csv")
OUTPUT_PATH = Path("data/clean/weekly_summary.md")
EXPECTED_HORIZONS = {1, 4, 8, 12}
MISSING_VALUES = {"", "nan", "none"}
NUMBER_OR_DATE_TOKEN = re.compile(
    r"\d|"
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|million|single|double|triple|"
    r"half|quarter|couple|few|several|dozen|first|second|third|"
    r"fourth|fifth|sixth|seventh|eighth|ninth|tenth|once|twice|"
    r"january|february|march|april|may|june|july|august|september|"
    r"october|november|december|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday|today|yesterday|tomorrow)\b|"
    r"\b(?:this|last|next)\s+(?:week|month|year)\b",
    re.IGNORECASE,
)


class SummaryError(Exception):
    """Expected input, configuration, or model-generation failure."""


class _RejectRedirectHandler(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_csv(path, required_columns):
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if reader.fieldnames is None:
                raise SummaryError(f"{path} is empty or has no header")
            missing = set(required_columns) - set(reader.fieldnames)
            if missing:
                raise SummaryError(
                    f"{path} is missing required columns: {', '.join(sorted(missing))}"
                )
            rows = [
                (line_number, row)
                for line_number, row in enumerate(reader, start=2)
                if any(value and value.strip() for value in row.values() if value)
            ]
    except OSError as exc:
        raise SummaryError(f"Could not read {path}: {exc}") from exc
    return rows


def _parse_date(value, path, line_number):
    try:
        parsed = date.fromisoformat(value.strip())
    except (AttributeError, ValueError) as exc:
        raise SummaryError(
            f"{path} row {line_number} has an invalid week_start date"
        ) from exc
    if parsed.isoformat() != value.strip():
        raise SummaryError(
            f"{path} row {line_number} week_start must use YYYY-MM-DD"
        )
    return parsed


def _parse_decimal(value, name, path, line_number, allow_missing=False):
    text = "" if value is None else value.strip()
    if text.lower() in MISSING_VALUES:
        if allow_missing:
            return None
        raise SummaryError(f"{path} row {line_number} is missing {name}")
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise SummaryError(
            f"{path} row {line_number} has invalid {name}"
        ) from exc
    if not number.is_finite():
        if allow_missing and number.is_nan():
            return None
        raise SummaryError(f"{path} row {line_number} has non-finite {name}")
    return number


def _median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / Decimal(2)


def load_metrics(signal_path=SIGNAL_PATH, forecast_path=FORECAST_PATH):
    signal_rows = _read_csv(
        signal_path, {"week_start", "pig_eur_100kg", "grain_eur_t", "signal"}
    )
    if not signal_rows:
        raise SummaryError(f"{signal_path} contains no data")

    weekly_rows = []
    seen_weeks = set()
    valid_signals = []
    for line_number, row in signal_rows:
        week = _parse_date(row["week_start"], signal_path, line_number)
        if week in seen_weeks:
            raise SummaryError(f"{signal_path} contains duplicate week {week}")
        seen_weeks.add(week)

        pig_price = _parse_decimal(
            row["pig_eur_100kg"], "pig_eur_100kg", signal_path, line_number
        )
        if pig_price <= 0:
            raise SummaryError(f"{signal_path} row {line_number} has non-positive pig price")

        grain_price = _parse_decimal(
            row["grain_eur_t"], "grain_eur_t", signal_path, line_number, allow_missing=True
        )
        signal = _parse_decimal(
            row["signal"], "signal", signal_path, line_number, allow_missing=True
        )
        if grain_price is not None and grain_price <= 0:
            raise SummaryError(f"{signal_path} row {line_number} has non-positive grain price")
        if signal is not None:
            if signal <= 0 or grain_price is None:
                raise SummaryError(
                    f"{signal_path} row {line_number} has an inconsistent signal"
                )
            recomputed = (pig_price / Decimal(100)) / (grain_price / Decimal(1000))
            if abs(signal - recomputed) > Decimal("0.00001"):
                raise SummaryError(
                    f"{signal_path} row {line_number} signal does not match its prices"
                )
            valid_signals.append((week, signal))
        weekly_rows.append({"week": week, "pig_price": pig_price})

    if not valid_signals:
        raise SummaryError(f"{signal_path} contains no valid signal values")

    latest_week = max(weekly_rows, key=lambda row: row["week"])
    latest_signal_week, latest_signal = max(valid_signals, key=lambda item: item[0])

    forecast_rows = _read_csv(
        forecast_path, {"week_start", "weeks_ahead", "forecast", "low", "high"}
    )
    if not forecast_rows:
        raise SummaryError(f"{forecast_path} contains no data")

    forecasts = {}
    seen_forecast_weeks = set()
    for line_number, row in forecast_rows:
        week = _parse_date(row["week_start"], forecast_path, line_number)
        try:
            horizon = int(row["weeks_ahead"].strip())
        except (AttributeError, ValueError) as exc:
            raise SummaryError(
                f"{forecast_path} row {line_number} has invalid weeks_ahead"
            ) from exc
        if horizon not in EXPECTED_HORIZONS or horizon in forecasts:
            raise SummaryError(
                f"{forecast_path} row {line_number} has an unexpected or duplicate horizon"
            )
        if week in seen_forecast_weeks:
            raise SummaryError(f"{forecast_path} contains duplicate forecast week {week}")
        seen_forecast_weeks.add(week)

        point = _parse_decimal(row["forecast"], "forecast", forecast_path, line_number)
        low = _parse_decimal(row["low"], "low", forecast_path, line_number)
        high = _parse_decimal(row["high"], "high", forecast_path, line_number)
        if low > point or point > high:
            raise SummaryError(
                f"{forecast_path} row {line_number} has a range that excludes its forecast"
            )
        expected_week = latest_week["week"] + timedelta(weeks=horizon)
        if week != expected_week:
            raise SummaryError(
                f"{forecast_path} row {line_number} week does not match its horizon "
                f"from the latest observed week ({latest_week['week']})"
            )
        forecasts[horizon] = {
            "week": week,
            "point": point,
            "low": low,
            "high": high,
        }

    if set(forecasts) != EXPECTED_HORIZONS:
        missing = sorted(EXPECTED_HORIZONS - set(forecasts))
        raise SummaryError(
            f"{forecast_path} is missing forecast horizons: "
            + ", ".join(str(horizon) for horizon in missing)
        )

    return {
        "latest_week": latest_week["week"],
        "latest_pig_price": latest_week["pig_price"],
        "signal_week": latest_signal_week,
        "latest_signal": latest_signal,
        "signal_median": _median([value for _, value in valid_signals]),
        "signal_weeks": len(valid_signals),
        "forecasts": forecasts,
    }


def _format_amount(value):
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _qualitative_facts(metrics):
    signal_position = (
        "below its historical median"
        if metrics["latest_signal"] < metrics["signal_median"]
        else "above its historical median"
        if metrics["latest_signal"] > metrics["signal_median"]
        else "at its historical median"
    )
    forecast = metrics["forecasts"][12]["point"]
    if forecast > metrics["latest_pig_price"]:
        forecast_direction = "above the latest observed pig price"
    elif forecast < metrics["latest_pig_price"]:
        forecast_direction = "below the latest observed pig price"
    else:
        forecast_direction = "at the latest observed pig price"
    return {
        "signal_position": signal_position,
        "twelve_week_forecast_direction": forecast_direction,
    }


def get_model_config(environ=None):
    environ = os.environ if environ is None else environ
    endpoint = environ.get("SUMMARY_API_URL", "").strip()
    model = environ.get("SUMMARY_MODEL", "").strip()
    api_key = environ.get("SUMMARY_API_KEY", "").strip()
    if not endpoint and not model:
        if api_key:
            raise SummaryError(
                "SUMMARY_API_KEY is set without SUMMARY_API_URL and SUMMARY_MODEL"
            )
        return None
    if not endpoint or not model:
        raise SummaryError("Set both SUMMARY_API_URL and SUMMARY_MODEL to enable the LLM")

    parsed = parse.urlparse(endpoint)
    if (
        parsed.scheme not in {"https", "http"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise SummaryError(
            "SUMMARY_API_URL must be an HTTP(S) chat-completions URL without credentials or query parameters"
        )
    if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise SummaryError("Use HTTPS for non-local SUMMARY_API_URL endpoints")
    return {"endpoint": endpoint, "model": model, "api_key": api_key}


def generate_qualitative_lead(metrics, config):
    facts = _qualitative_facts(metrics)
    body = {
        "model": config["model"],
        "temperature": 0.2,
        "max_tokens": 120,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Write one or two plain-language sentences for Flemish pig farmers. "
                    "Use only the supplied categorical facts, make no additional claims, "
                    "and do not include any numbers, dates, number words, weekdays, or "
                    "month names. Do not give advice or present a forecast as certain."
                ),
            },
            {"role": "user", "content": json.dumps(facts, sort_keys=True)},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if config["api_key"]:
        headers["Authorization"] = f"Bearer {config['api_key']}"
    call = request.Request(
        config["endpoint"],
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        opener = request.build_opener(_RejectRedirectHandler())
        with opener.open(call, timeout=30) as response:
            response_body = response.read(1_048_577)
    except error.HTTPError as exc:
        raise SummaryError(f"LLM request failed with HTTP {exc.code}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise SummaryError(f"LLM request failed: {exc}") from exc
    if len(response_body) > 1_048_576:
        raise SummaryError("LLM response exceeded the 1 MiB limit")
    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SummaryError("LLM returned invalid JSON") from exc

    if not isinstance(payload, dict):
        raise SummaryError("LLM response JSON must be an object")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise SummaryError("LLM response did not contain a completion")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    lead = message.get("content") if isinstance(message, dict) else None
    if not isinstance(lead, str) or not lead.strip():
        raise SummaryError("LLM response contained no summary text")
    lead = lead.strip()
    if len(lead) > 500 or NUMBER_OR_DATE_TOKEN.search(lead):
        raise SummaryError(
            "LLM prose contained a number or date token, or exceeded 500 characters"
        )
    return lead


def render_summary(metrics, qualitative_lead=None):
    facts = _qualitative_facts(metrics)
    model_assisted = qualitative_lead is not None
    if qualitative_lead is None:
        if facts["signal_position"] == "below its historical median":
            qualitative_lead = (
                "The latest price-cost signal points to tighter feed-grain "
                "affordability than its historical midpoint."
            )
        elif facts["signal_position"] == "above its historical median":
            qualitative_lead = (
                "The latest price-cost signal points to better feed-grain "
                "affordability than its historical midpoint."
            )
        else:
            qualitative_lead = (
                "The latest price-cost signal is at its historical midpoint."
            )

    lines = [
        "# Weekly plain-language market summary",
        "",
        qualitative_lead,
        "",
    ]
    if model_assisted:
        lines.extend(
            [
                "*The opening is AI-generated; metrics and dates below are built from validated source data.*",
                "",
            ]
        )
    lines.extend(
        [
            (
                f"For the week starting **{metrics['signal_week'].isoformat()}**, "
                f"each kilogram of pig meat bought **{_format_amount(metrics['latest_signal'])} kg** "
                f"of grain. The historical median is **{_format_amount(metrics['signal_median'])} kg** "
                f"across **{metrics['signal_weeks']} weeks** with a valid signal."
            ),
            "",
            (
                f"The latest pig price is **EUR {_format_amount(metrics['latest_pig_price'])} "
                f"per 100 kg** for the week starting **{metrics['latest_week'].isoformat()}**."
            ),
            "",
            "**Forecasts**",
            "",
        ]
    )
    for horizon in sorted(metrics["forecasts"]):
        forecast = metrics["forecasts"][horizon]
        horizon_label = "week" if horizon == 1 else "weeks"
        lines.append(
            f"- At **{horizon} {horizon_label}** "
            f"(week starting **{forecast['week'].isoformat()}**), "
            f"the forecast is **EUR {_format_amount(forecast['point'])} per 100 kg**, "
            f"with a model range of **EUR {_format_amount(forecast['low'])} to "
            f"{_format_amount(forecast['high'])}**."
        )
    lines.extend(
        [
            "",
            "The forecast range describes uncertainty in past errors; it is not a guarantee.",
            "",
            "Weather is omitted from this summary because the separate weather change is not merged.",
            "",
        ]
    )
    return "\n".join(lines)


def write_summary(text, output_path=OUTPUT_PATH):
    try:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise SummaryError(f"Could not write {output_path}: {exc}") from exc


def main():
    try:
        metrics = load_metrics()
        config = get_model_config()
        lead = generate_qualitative_lead(metrics, config) if config else None
        write_summary(render_summary(metrics, lead))
    except SummaryError as exc:
        print(f"Summary failed: {exc}", file=sys.stderr)
        return 1
    print(f"Weekly summary written to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
