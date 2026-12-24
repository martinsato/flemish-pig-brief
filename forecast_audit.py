"""Week 2: rolling-origin forecast evaluation and conditional market stress tests.

This is an audit of the existing production forecasts, not a model selector.
All candidates use the same target dates; no forecast uses a future price or
an error whose target is after its forecast origin.
"""
import numpy as np
import pandas as pd

from forecast_model import build_features, forecast, regression_forecast

HORIZONS = (1, 4, 8, 12)
TEST_WEEKS = 156
FIRST_ERROR = 168  # Same first realized target as 06_forecast.py (zero-based).
MODELS = ("last_value", "seasonal_naive", "drift", "ar1_difference",
          "direct_regression", "production")
CALIBRATIONS = {
    "expanding_80": (None, 0.80),
    "trailing_52w_80": (52, 0.80),
    "trailing_156w_80": (156, 0.80),
    "expanding_90": (None, 0.90),
}
PERIODS = {"last_156_weeks": 156, "last_52_weeks": 52}


def candidate_predictions(y, X, origin, horizon):
    """Fixed benchmark specifications, refitted only to available data."""
    if origin < 64 or horizon not in HORIZONS:
        raise ValueError("Insufficient benchmark history or unsupported horizon")
    value = float(y.iloc[origin])
    known = y.iloc[:origin + 1].to_numpy(dtype=float)
    # Classical random walk with drift, using the whole available history.
    drift = value + horizon * (value - known[0]) / origin
    # Conditional least squares AR(1) on price differences (with intercept).
    # Fit only actual changes up to the origin and recursively predict h changes.
    delta = np.diff(known)
    lag = delta[:-1]
    if np.ptp(lag) == 0:
        intercept, slope = float(delta[1:].mean()), 0.0
    else:
        intercept, slope = np.linalg.lstsq(
            np.column_stack((np.ones(len(lag)), lag)), delta[1:], rcond=None
        )[0]
    change = float(delta[-1])
    ar_price = value
    for _ in range(horizon):
        change = intercept + slope * change
        ar_price += change
    regression = float(regression_forecast(y, X, origin, horizon))
    return {
        "last_value": value,
        "seasonal_naive": float(y.iloc[origin + horizon - 52]),
        "drift": float(drift),
        "ar1_difference": float(ar_price),
        "direct_regression": regression,
        "production": value if horizon == 1 else regression,
    }


def interval_widths(errors, origin):
    """Errors are indexed by *target position*, not by forecast origin."""
    known = errors.loc[errors.index <= origin]
    if known.empty:
        raise ValueError("No matured errors at this forecast origin")
    return {
        name: float((known if window is None else known.iloc[-window:]).quantile(level))
        for name, (window, level) in CALIBRATIONS.items()
    }, len(known)


def rolling_audit(y):
    if len(y) - TEST_WEEKS - max(HORIZONS) < FIRST_ERROR:
        raise ValueError("Insufficient pre-test history for a 156-week audit")
    X = build_features(y)
    rows = []
    for h in HORIZONS:
        # Simulate the existing production rule from the original calibration start.
        errors = pd.Series({
            t: abs(y.iloc[t] - forecast(y, X, t - h, h))
            for t in range(FIRST_ERROR, len(y))
        })
        for target in range(len(y) - TEST_WEEKS, len(y)):
            origin = target - h
            points = candidate_predictions(y, X, origin, h)
            widths, count = interval_widths(errors, origin)
            rows.append({
                "weeks_ahead": h,
                "origin_week": y.index[origin].date().isoformat(),
                "target_week": y.index[target].date().isoformat(),
                "actual_eur_100kg": float(y.iloc[target]),
                **points,
                "known_error_count": count,
                **{f"width_{name}": width for name, width in widths.items()},
            })
    audit = pd.DataFrame(rows)
    if not np.isfinite(audit.select_dtypes(include="number").to_numpy()).all():
        raise ValueError("Non-finite audit output")
    return audit


def interval_score(actual, low, high, level):
    """Proper interval score: width plus penalties for lower/upper misses."""
    alpha = 1 - level
    return (high - low
            + (2 / alpha) * np.maximum(low - actual, 0)
            + (2 / alpha) * np.maximum(actual - high, 0))


def audit_metrics(audit):
    accuracy = []
    intervals = []
    for h in HORIZONS:
        horizon = audit.loc[audit.weeks_ahead.eq(h)].sort_values("target_week")
        for period, n_weeks in PERIODS.items():
            sample = horizon.tail(n_weeks)
            if len(sample) != n_weeks or sample.target_week.duplicated().any():
                raise ValueError("Unexpected evaluation sample")
            actual = sample.actual_eur_100kg.to_numpy()
            baseline_mae = np.abs(sample.last_value.to_numpy() - actual).mean()
            for model in MODELS:
                error = sample[model].to_numpy() - actual
                mae = np.abs(error).mean()
                accuracy.append({
                    "weeks_ahead": h, "period": period, "model": model,
                    "n": len(sample), "first_target": sample.target_week.iloc[0],
                    "last_target": sample.target_week.iloc[-1],
                    "mae_eur_100kg": mae,
                    "rmse_eur_100kg": np.sqrt(np.mean(error ** 2)),
                    "bias_eur_100kg": error.mean(),  # positive = overprediction
                    "mae_skill_pct": 100 * (1 - mae / baseline_mae) if baseline_mae else np.nan,
                })
            point = sample.production.to_numpy()
            for name, (_, level) in CALIBRATIONS.items():
                width = sample[f"width_{name}"].to_numpy()
                low, high = point - width, point + width
                misses_below = actual < low - 1e-9
                misses_above = actual > high + 1e-9
                intervals.append({
                    "weeks_ahead": h, "period": period, "calibration": name,
                    "n": len(sample), "target_pct": 100 * level,
                    "coverage_pct": 100 * np.mean(~(misses_below | misses_above)),
                    "below_pct": 100 * misses_below.mean(),
                    "above_pct": 100 * misses_above.mean(),
                    "mean_width_eur_100kg": np.mean(2 * width),
                    "mean_interval_score": interval_score(actual, low, high, level).mean(),
                })
    return pd.DataFrame(accuracy), pd.DataFrame(intervals)


def market_scenarios(signal):
    """Mechanical sensitivities of the observed same-week grain purchasing ratio."""
    valid = signal.loc[signal.signal.notna()].copy().sort_values("week_start")
    if valid.empty or valid.week_start.duplicated().any():
        raise ValueError("No unique complete price-grain history")
    if not np.isfinite(valid[["pig_eur_100kg", "grain_eur_t", "signal"]]).all().all():
        raise ValueError("Non-finite complete price-grain history")
    if (valid[["pig_eur_100kg", "grain_eur_t", "signal"]] <= 0).any().any():
        raise ValueError("Non-positive complete price-grain history")
    computed = 10 * valid.pig_eur_100kg / valid.grain_eur_t
    if not np.allclose(valid.signal, computed, rtol=0, atol=1e-8):
        raise ValueError("Price-grain signal is inconsistent with its inputs")
    latest = valid.iloc[-1]
    base = 10 * float(latest.pig_eur_100kg) / float(latest.grain_eur_t)
    median = float(valid.signal.median())
    scenarios = [
        ("Observed reference", 0, 0),
        ("Pig price falls 10%", -10, 0),
        ("Grain price rises 10%", 0, 10),
        ("Both adverse conditions", -10, 10),
        ("Both favorable conditions", 10, -10),
    ]
    rows = []
    for name, pig_change, grain_change in scenarios:
        pig = float(latest.pig_eur_100kg) * (1 + pig_change / 100)
        grain = float(latest.grain_eur_t) * (1 + grain_change / 100)
        ratio = 10 * pig / grain
        rows.append({
            "reference_week": pd.Timestamp(latest.week_start).date().isoformat(),
            "scenario": name,
            "pig_change_pct": pig_change, "grain_change_pct": grain_change,
            "pig_eur_100kg": pig, "grain_eur_t": grain,
            "signal_kg_grain_per_kg_pig": ratio,
            "change_vs_observed_pct": 100 * (ratio / base - 1),
            "historical_median_signal": median,
        })
    return pd.DataFrame(rows)
