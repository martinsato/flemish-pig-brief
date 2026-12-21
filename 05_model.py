import numpy as np
import pandas as pd

from forecast_model import load_class_e, build_features, regression_forecast

y = load_class_e()
X = build_features(y)
TEST_WEEKS = 156

# ---------- 3. Backtest: model against "last value" ----------
rows = []
errors = {}
for h in [1, 4, 8, 12]:
    model_err, naive_err = [], []
    for target in range(len(y) - TEST_WEEKS, len(y)):
        now = target - h
        forecast = regression_forecast(y, X, now, h)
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