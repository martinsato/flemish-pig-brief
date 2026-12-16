import pandas as pd

pigs = pd.read_csv("data/clean/pig_prices.csv", parse_dates=["week_start"])
y = pigs[pigs["pigClass"] == "E"].set_index("week_start")["price_eur"]
y = y[y.index >= "2015-11-16"].asfreq("7D")
assert y.notna().all(), "Missing weeks"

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