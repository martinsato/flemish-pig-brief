import argparse
from datetime import date

from market_data import load_rows, parse_prices, validate_history, write_csv

PRODUCTS = ["Feed wheat", "Feed barley"]
MARKET = "Brussel - Bruxelles"
STAGE = "Departure from farm or from production area - on truck or other transport means"


def clean_feed(df, as_of=None):
    # Explicitly fix the market stage to the one used by the archived series.
    feed = df[(df["marketName"] == MARKET) & df["productName"].isin(PRODUCTS)]
    if not feed["stageName"].eq(STAGE).all():
        raise ValueError("Feed prices: unexpected market stage for the selected grain series")
    if not feed["unit"].eq("TONNES").all():
        raise ValueError("Feed prices: unexpected price unit")
    feed = parse_prices(feed)
    feed = feed.drop_duplicates(["productName", "week_start", "price_eur"])
    if feed.duplicated(["productName", "week_start"]).any():
        raise ValueError("Feed prices: conflicting prices for a week")
    for product in PRODUCTS:
        validate_history(feed.loc[feed["productName"] == product, "week_start"],
                         product, as_of=as_of, max_age_days=56, minimum_coverage=0.80)
    wide = feed.pivot(index="week_start", columns="productName", values="price_eur")
    return wide[["Feed barley", "Feed wheat"]]


def main(raw_file=None):
    df = load_rows("cereals", {"beginDate", "price", "productName", "marketName",
                              "stageName", "unit"}, raw_file)
    wide = clean_feed(df, None if raw_file else date.today())
    print(wide.agg(["count", "min", "max"]))
    write_csv(wide, "data/clean/feed_prices.csv", index=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download or replay Belgian feed prices")
    parser.add_argument("--raw-file", help="Replay archived JSON instead of downloading the Commission workbook")
    main(parser.parse_args().raw_file)
