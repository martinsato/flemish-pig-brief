from datetime import date
from pathlib import Path
import pandas as pd
import requests

URL = "https://api.tech.ec.europa.eu/agrifood/api/cereal/prices"
r = requests.get(
    URL, params={"memberStateCodes": "BE", "years": "2026"}, timeout=60
)
r.raise_for_status()

Path("data/raw").mkdir(parents=True, exist_ok=True)
Path(f"data/raw/cereals_{date.today()}.json").write_bytes(r.content)

df = pd.DataFrame(r.json())
df["week_start"] = pd.to_datetime(df["beginDate"], format="%d/%m/%Y")

# here the decimal is a comma: "€207,90"
df["price_eur"] = pd.to_numeric(
    df["price"].str.replace("€", "", regex=False)
               .str.replace(",", ".", regex=False)
)

cols = ["productName", "marketName", "stageName"]
print(df.groupby(cols)["week_start"].agg(["min", "max", "count"]).to_string())

feed = df[(df["marketName"] == "Brussel - Bruxelles")
          & df["productName"].isin(["Feed wheat", "Feed barley"])]
feed = feed.drop_duplicates(["productName", "week_start", "price_eur"])
assert not feed.duplicated(["productName", "week_start"]).any(), "Conflicting prices"

wide = feed.pivot(index="week_start", columns="productName", values="price_eur")
Path("data/clean").mkdir(parents=True, exist_ok=True)
wide.to_csv("data/clean/feed_prices.csv")