import numpy as np
import pandas as pd

# ---------- 1. Same data and model as 05_model.py ----------
pigs = pd.read_csv("data/clean/pig_prices.csv", parse_dates=["week_start"])
y = pigs[pigs["pigClass"] == "E"].set_index("week_start")["price_eur"]
y = y[y.index >= "2015-11-16"].asfreq("7D")
assert y.notna().all(), "Missing weeks"

TEST_WEEKS = 156   # last 3 years, used to check the ranges
FIRST_ERROR = 168  # first week we forecast (early 2019)
angle = 2 * np.pi * y.index.dayofyear / 365.25
X = pd.DataFrame({
    "const": 1.0,
    "change_1w": y.diff(1),
    "change_4w": y.diff(4),
    "vs_year_avg": y - y.rolling(52).mean(),
    "season_sin": np.sin(angle),
    "season_cos": np.cos(angle),
}, index=y.index)


def forecast(now, h):
    """Forecast h weeks ahead, using only what is known in week 'now'."""
    if h < 4:
        return y.iloc[now]      # last value wins one week ahead
    change = y.shift(-h) - y
    past = slice(52, now - h + 1)
    coef, *_ = np.linalg.lstsq(
        X.iloc[past].to_numpy(), change.iloc[past].to_numpy(), rcond=None
    )
    return y.iloc[now] + X.iloc[now].to_numpy() @ coef


# ---------- 2. Forecast with a range from all past errors ----------
rows = []
last = len(y) - 1
for h in [1, 4, 8, 12]:
    err = pd.Series({t: abs(y.iloc[t] - forecast(t - h, h))
                     for t in range(FIRST_ERROR, len(y))})

    # check: each week, build the range only from errors known at that time
    inside = []
    for t in range(len(y) - TEST_WEEKS, len(y)):
        known = err.loc[:t - h]
        inside.append(err.loc[t] <= known.quantile(0.80))
    inside = np.array(inside)

    width = err.quantile(0.80)
    point = forecast(last, h)
    rows.append({
        "week_start": (y.index[-1] + pd.Timedelta(weeks=h)).date(),
        "weeks_ahead": h,
        "forecast": point,
        "low": point - width,
        "high": point + width,
        "inside_3y_%": 100 * inside.mean(),
        "inside_last_year_%": 100 * inside[-52:].mean(),
    })

out = pd.DataFrame(rows).round(2)
out.to_csv("data/clean/forecast.csv", index=False)
print("First error week:", y.index[FIRST_ERROR].date())
print("Latest price:", y.index[-1].date(), y.iloc[-1])
print(out.to_string(index=False))