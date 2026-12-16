from datetime import date
from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd
import requests

URL = "https://api.tech.ec.europa.eu/agrifood/api/pigmeat/prices"
r = requests.get(
    URL, params={"memberStateCodes": "BE", "years": "2026"}, timeout=60
)
r.raise_for_status()

# 1. keep the raw file unchanged
Path("data/raw").mkdir(parents=True, exist_ok=True)
Path(f"data/raw/pigs_{date.today()}.json").write_bytes(r.content)

# 2. clean
df = pd.DataFrame(r.json())
df["week_start"] = pd.to_datetime(df["beginDate"], format="%d/%m/%Y")
df["price_eur"] = pd.to_numeric(df["price"].str.replace("€", "", regex=False))
df = df.sort_values(["pigClass", "week_start"])

# 3. check
print(df.groupby("pigClass")["week_start"].agg(["min", "max", "count"]))
print("Duplicates:", df.duplicated(["pigClass", "week_start"]).sum())

# 4. plot class E
e = df[df["pigClass"] == "E"]
e.plot(x="week_start", y="price_eur", legend=False,
       title="Belgian pig price, class E (EUR per 100 kg)")
plt.savefig("pig_price.png", dpi=150)


key = ["pigClass", "week_start"]
dups = df[df.duplicated(key, keep=False)]
print(dups[key + ["weekNumber", "price_eur"]].tail(10))

spread = dups.groupby(key)["price_eur"].agg(lambda p: p.max() - p.min())
print("Repeated weeks:", spread.groupby("pigClass").size().to_dict())
print("With different prices:", int((spread > 0).sum()))

for name, g in df.groupby("pigClass"):
    weeks = pd.date_range(g["week_start"].min(), g["week_start"].max(), freq="7D")
    missing = weeks.difference(pd.DatetimeIndex(g["week_start"]))
    print(name, "expected:", len(weeks), "missing:", len(missing), list(missing.date)[:5])


# the same week can appear twice around New Year: keep one row
clean = df.drop_duplicates(["pigClass", "week_start", "price_eur"])
clean = clean[["week_start", "pigClass", "price_eur", "unit"]]

# stop if something is wrong
assert not clean.duplicated(["pigClass", "week_start"]).any(), "Conflicting prices"
assert clean["price_eur"].gt(0).all(), "Missing or zero price"

Path("data/clean").mkdir(parents=True, exist_ok=True)
clean.to_csv("data/clean/pig_prices.csv", index=False)
print(clean.groupby("pigClass").size())

