import numpy as np
import pandas as pd

from forecast_model import load_class_e, build_features, regression_forecast, forecast

# ---------- 1. Shared data and model ----------
y = load_class_e()
X = build_features(y)
TEST_WEEKS = 156   # last 3 years, used to check the ranges
FIRST_ERROR = 168  # first week we forecast (early 2019)


# ---------- 2. Forecast with an expanding-history range ----------
rows = []
backtest_rows = []
last = len(y) - 1
test_targets = range(len(y) - TEST_WEEKS, len(y))
for h in [1, 4, 8, 12]:
    err = pd.Series({t: abs(y.iloc[t] - forecast(y, X, t - h, h))
                     for t in range(FIRST_ERROR, len(y))})

    calibration = {
        "expanding_80": {"window": None, "quantile": 0.80},
        "trailing_52w_80": {"window": 52, "quantile": 0.80},
        "trailing_156w_80": {"window": 156, "quantile": 0.80},
        "expanding_90_sensitivity": {"window": None, "quantile": 0.90},
    }
    results = {
        name: {"inside": [], "half_width": []}
        for name in calibration
    }
    for t in test_targets:
        # An error at target t is known at forecast time t-h, not before.
        known = err.loc[:t - h]
        if known.empty:
            raise ValueError(f"No historical errors available for horizon {h} at target {t}")
        for name, settings in calibration.items():
            past_errors = known
            if settings["window"] is not None:
                past_errors = known.iloc[-settings["window"]:]
            half_width = past_errors.quantile(settings["quantile"])
            results[name]["inside"].append(err.loc[t] <= half_width)
            results[name]["half_width"].append(half_width)

    model_errors = pd.Series({
        t: abs(y.iloc[t] - regression_forecast(y, X, t - h, h))
        for t in test_targets
    })
    naive_errors = pd.Series({
        t: abs(y.iloc[t] - y.iloc[t - h])
        for t in test_targets
    })
    latest_year = slice(-52, None)

    backtest_row = {
        "weeks_ahead": h,
        "mae_last_value_3y": naive_errors.mean(),
        "mae_regression_3y": model_errors.mean(),
        "gain_3y_%": 100 * (1 - model_errors.mean() / naive_errors.mean()),
        "mae_last_value_last_year": naive_errors.iloc[latest_year].mean(),
        "mae_regression_last_year": model_errors.iloc[latest_year].mean(),
        "gain_last_year_%": 100 * (
            1 - model_errors.iloc[latest_year].mean()
            / naive_errors.iloc[latest_year].mean()
        ),
    }
    for name, result in results.items():
        inside = np.asarray(result["inside"])
        half_width = np.asarray(result["half_width"])
        backtest_row[f"{name}_inside_3y_%"] = 100 * inside.mean()
        backtest_row[f"{name}_inside_last_year_%"] = 100 * inside[latest_year].mean()
        backtest_row[f"{name}_half_width_3y_eur"] = half_width.mean()
        backtest_row[f"{name}_half_width_last_year_eur"] = half_width[latest_year].mean()
    backtest_rows.append(backtest_row)

    width = err.quantile(0.80)
    point = forecast(y, X, last, h)
    rows.append({
        "week_start": (y.index[-1] + pd.Timedelta(weeks=h)).date(),
        "weeks_ahead": h,
        "forecast": point,
        "low": point - width,
        "high": point + width,
        "inside_3y_%": backtest_row["expanding_80_inside_3y_%"],
        "inside_last_year_%": backtest_row["expanding_80_inside_last_year_%"],
    })

out = pd.DataFrame(rows).round(2)
backtest = pd.DataFrame(backtest_rows).round(2)
out.to_csv("data/clean/forecast.csv", index=False)
backtest.to_csv("data/clean/forecast_backtest.csv", index=False)
print("First error week:", y.index[FIRST_ERROR].date())
print("Latest price:", y.index[-1].date(), y.iloc[-1])
print(out.to_string(index=False))
print("\nHistorical accuracy and range calibration by horizon:")
print(backtest.to_string(index=False))
