import matplotlib.pyplot as plt
import pandas as pd

pigs = pd.read_csv("data/clean/pig_prices.csv", parse_dates=["week_start"])
feed = pd.read_csv("data/clean/feed_prices.csv", parse_dates=["week_start"])

pig_e = pigs[pigs["pigClass"] == "E"][["week_start", "price_eur"]]
pig_e = pig_e.rename(columns={"price_eur": "pig_eur_100kg"})

# keep every pig week since the grain data starts; gaps stay empty
df = pig_e[pig_e["week_start"] >= feed["week_start"].min()]
df = df.merge(feed, on="week_start", how="left", validate="one_to_one")

# simple 50/50 grain price, only when both grains have a price
df["grain_eur_t"] = df[["Feed wheat", "Feed barley"]].mean(axis=1, skipna=False)

# both prices per kg
df["signal"] = (df["pig_eur_100kg"] / 100) / (df["grain_eur_t"] / 1000)
df.to_csv("data/clean/signal.csv", index=False)

gaps = df[df["signal"].isna()]["week_start"]
print("Weeks:", len(df), "| Missing signal:", len(gaps))
print("Missing by month:", gaps.dt.month.value_counts().sort_index().to_dict())
print(df["signal"].describe().round(2))
print(df.tail(3).to_string())

df.plot(x="week_start", y="signal", legend=False,
        title="Kg of grain bought by 1 kg of pig meat (Belgium)")
plt.savefig("signal.png", dpi=150)

cols = ["week_start", "pig_eur_100kg", "grain_eur_t", "signal"]
print(df.nsmallest(3, "signal")[cols].to_string())
print(df.nlargest(3, "signal")[cols].to_string())