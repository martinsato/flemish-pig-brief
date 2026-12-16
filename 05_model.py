import numpy as np
import pandas as pd

# ---------- 1. Load the class E pig price ----------
pigs = pd.read_csv("data/clean/pig_prices.csv", parse_dates=["week_start"])
y = pigs[pigs["pigClass"] == "E"].set_index("week_start")["price_eur"]
y = y[y.index >= "2015-11-16"].asfreq("7D")
assert y.notna().all(), "Missing weeks"

TEST_WEEKS = 156  # last 3 years
angle = 2 * np.pi * y.index.dayofyear / 365.25

# ---------- 2. What we know in each week ----------
X = pd.DataFrame({
    "const": 1.0,
    "change_1w": y.diff(1),
    "change_4w": y.diff(4),
    "vs_year_avg": y - y.rolling(52).mean(),
    "season_sin": np.sin(angle),
    "season_cos": np.cos(angle),
}, index=y.index)

# ---------- 3. Backtest: model against "last value" ----------
rows = []
errors = {}
for h in [1, 4, 8, 12]:
    change = y.shift(-h) - y    # what we want to predict
    model_err, naive_err = [], []
    for target in range(len(y) - TEST_WEEKS, len(y)):
        now = target - h
        # only learn from outcomes already known "now"
        past = slice(52, now - h + 1)
        coef, *_ = np.linalg.lstsq(
            X.iloc[past].to_numpy(), change.iloc[past].to_numpy(), rcond=None
        )
        forecast = y.iloc[now] + X.iloc[now].to_numpy() @ coef
        model_err.append(abs(y.iloc[target] - forecast))
        naive_err.append(abs(y.iloc[target] - y.iloc[now]))

    errors[h] = pd.DataFrame({"model": model_err, "naive": naive_err},
                             index=y.index[-TEST_WEEKS:])
    m, n = np.mean(model_err), np.mean(naive_err)
    rows.append({"weeks ahead": h, "MAE last value": n,
                 "MAE model": m, "better by %": 100 * (1 - m / n)})

print(pd.DataFrame(rows).round(2).to_string(index=False))

# ---------- 4. Is the win consistent? ----------
for h in [4, 8, 12]:
    e = errors[h]
    print(f"\n{h} weeks ahead")
    for i in range(3):
        part = e.iloc[i * 52:(i + 1) * 52]
        gain = 100 * (1 - part["model"].mean() / part["naive"].mean())
        print(part.index[0].date(), "to", part.index[-1].date(),
              f"better by {gain:.1f}%")

    # Diebold-Mariano test: errors overlap, so use h lags
    d = (e["naive"] - e["model"]).to_numpy()
    u = d - d.mean()
    var = u @ u / len(d)
    for lag in range(1, h + 1):
        var += 2 * (1 - lag / (h + 1)) * (u[lag:] @ u[:-lag]) / len(d)
    print(f"t-value: {d.mean() / np.sqrt(var / len(d)):.2f}")