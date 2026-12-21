"""One definition of the existing direct horizon-specific regression."""
import numpy as np
import pandas as pd

HISTORY_START = "2015-11-16"


def load_class_e(path="data/clean/pig_prices.csv"):
    pigs = pd.read_csv(path, parse_dates=["week_start"])
    y = pigs[pigs["pigClass"] == "E"].set_index("week_start")["price_eur"]
    y = y[y.index >= HISTORY_START].sort_index().asfreq("7D")
    if y.empty or y.index[0] != pd.Timestamp(HISTORY_START) or y.isna().any():
        raise ValueError("Class E: missing required weekly prices")
    return y


def build_features(y):
    angle = 2 * np.pi * y.index.dayofyear / 365.25
    return pd.DataFrame({
        "const": 1.0,
        "change_1w": y.diff(1),
        "change_4w": y.diff(4),
        "vs_year_avg": y - y.rolling(52).mean(),
        "season_sin": np.sin(angle),
        "season_cos": np.cos(angle),
    }, index=y.index)


def regression_forecast(y, X, now, h):
    # Training labels are available only when their forecasts' target dates
    # are no later than the current forecast origin.
    change = y.shift(-h) - y
    past = slice(52, now - h + 1)
    if now - h < 52:
        raise ValueError("Insufficient training history")
    coef, *_ = np.linalg.lstsq(
        X.iloc[past].to_numpy(), change.iloc[past].to_numpy(), rcond=None
    )
    return y.iloc[now] + X.iloc[now].to_numpy() @ coef


def forecast(y, X, now, h):
    """The existing production rule: last value at 1w, regression from 4w."""
    return y.iloc[now] if h < 4 else regression_forecast(y, X, now, h)
