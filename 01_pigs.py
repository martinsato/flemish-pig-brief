import argparse
from datetime import date

import matplotlib.pyplot as plt

from market_data import load_rows, parse_prices, validate_history, write_csv


def clean_pigs(df, as_of=None):
    df = parse_prices(df).sort_values(["pigClass", "week_start"])
    if df["pigClass"].isna().any() or df["unit"].isna().any():
        raise ValueError("Pig prices: missing class or unit")
    clean = df.drop_duplicates(["pigClass", "week_start", "price_eur", "unit"])
    if clean.duplicated(["pigClass", "week_start"]).any():
        raise ValueError("Pig prices: conflicting prices or units for a week")
    e = clean[clean["pigClass"] == "E"]
    if not e["unit"].eq("100 KG").all():
        raise ValueError("Class E: unexpected price unit")
    validate_history(e["week_start"], "Class E", as_of=as_of, complete=True)
    return clean[["week_start", "pigClass", "price_eur", "unit"]]


def main(raw_file=None):
    df = load_rows("pigs", {"beginDate", "price", "pigClass", "unit"}, raw_file)
    clean = clean_pigs(df, None if raw_file else date.today())
    print(clean.groupby("pigClass")["week_start"].agg(["min", "max", "count"]))
    e = clean[clean["pigClass"] == "E"]
    ax = e.plot(x="week_start", y="price_eur", legend=False,
                title="Belgian pig price, class E (EUR per 100 kg)")
    ax.figure.savefig("pig_price.png", dpi=150)
    plt.close(ax.figure)
    write_csv(clean, "data/clean/pig_prices.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download or replay Belgian pig prices")
    parser.add_argument("--raw-file", help="Replay archived JSON instead of downloading the Commission workbook")
    main(parser.parse_args().raw_file)
