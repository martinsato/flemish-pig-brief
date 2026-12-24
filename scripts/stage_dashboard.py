"""Copy only public, validated dashboard runtime inputs into a clean app directory."""
from pathlib import Path
import argparse
import shutil

DATA = ("pig_prices.csv","feed_prices.csv","signal.csv","forecast.csv",
        "forecast_accuracy.csv","forecast_interval_diagnostics.csv","market_risk_scenarios.csv",
        "weekly_summary.md","forecast_reliability.md","weather_forecast.csv")
R_FILES=("dashboard_data.R","dashboard_intelligence.R","dashboard_weather.R")


def stage(source, dest):
    source, dest = Path(source).resolve(), Path(dest).resolve()
    if dest.exists():
        raise FileExistsError(f"Refusing to overwrite existing staging directory: {dest}")
    if dest == source or dest.is_relative_to(source / "data"):
        raise ValueError("Invalid staging directory")
    for path in [source/"app.R",source/"www"/"dashboard.css",
                 *(source/"R"/name for name in R_FILES),
                 *(source/"data"/"clean"/name for name in DATA)]:
        if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
            raise ValueError(f"Missing, empty or unsafe input: {path}")
    for path in ["R","www","data/clean"]:
        (dest/path).mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source/"app.R",dest/"app.R")
    shutil.copyfile(source/"www/dashboard.css",dest/"www/dashboard.css")
    for name in R_FILES: shutil.copyfile(source/"R"/name,dest/"R"/name)
    for name in DATA: shutil.copyfile(source/"data/clean"/name,dest/"data/clean"/name)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("dest")
    p.add_argument("--source",default=".")
    a=p.parse_args()
    stage(a.source,a.dest)
