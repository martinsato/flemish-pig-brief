import pandas as pd

from forecast_model import load_class_e

y = load_class_e()

TEST_WEEKS = 156  # last 3 years
rows = []
for h in [1, 4, 8, 12]:
    last_value = y.shift(h)     # price known h weeks earlier
    last_year = y.shift(52)     # same week one year earlier
    test = y.index[-TEST_WEEKS:]
    rows.append({
        "weeks ahead": h,
        "MAE last value": (y - last_value)[test].abs().mean(),
        "MAE last year": (y - last_year)[test].abs().mean(),
    })

print(pd.DataFrame(rows).round(2).to_string(index=False))