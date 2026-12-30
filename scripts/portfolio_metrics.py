"""Recompute the archived portfolio indicators and check the publication manifest.

Run only after the two separate frozen-data replays. The Week 7 research
results are read from the committed, verified R output tables. If a freshly
recreated R output directory is given, verify those tables numerically too.
Never claim that a frozen portfolio report contains current quotations.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
H = [1, 4, 8, 12]


def rounded(value, places=2):
    return round(float(value), places)


def metrics(root=ROOT):
    root = Path(root)
    clean, docs = root / "data/clean", root / "docs"
    read = lambda name: pd.read_csv(clean / name)
    signal = read("signal.csv")
    if len(signal) != 578 or signal.week_start.iloc[-1] != "2026-12-07" or signal.week_start.iloc[0] != "2015-11-16":
        raise ValueError("This publication requires the archived December 16 Belgian vintage")
    latest = signal.dropna(subset=["signal"]).iloc[-1]
    stats = read("forecast_accuracy.csv")
    intervals = read("forecast_interval_diagnostics.csv")
    points = read("forecast.csv").set_index("weeks_ahead")
    older = []
    for h in H:
        subset = stats[(stats.period == "last_52_weeks") & (stats.weeks_ahead == h)].set_index("model")
        interval = intervals[(intervals.weeks_ahead == h) & (intervals.calibration == "expanding_80")].set_index("period")
        older.append({
            "horizon": h, "production_mae_52w": rounded(subset.loc["production", "mae_eur_100kg"]),
            "naive_mae_52w": rounded(subset.loc["last_value", "mae_eur_100kg"]),
            "skill_52w_pct": rounded(subset.loc["production", "mae_skill_pct"], 1),
            "coverage_52w_pct": rounded(interval.loc["last_52_weeks", "coverage_pct"], 1),
            "coverage_156w_pct": rounded(interval.loc["last_156_weeks", "coverage_pct"], 1),
            "mean_width_52w": rounded(interval.loc["last_52_weeks", "mean_width_eur_100kg"]),
            "forecast": rounded(points.loc[h, "forecast"]),
            "low": rounded(points.loc[h, "low"]), "high": rounded(points.loc[h, "high"]),
            "target_week": points.loc[h, "week_start"]
        })
    r = pd.read_csv(docs / "week7_accuracy.csv")
    selected = []
    order = ["naive","seasonal_naive","production","arima_110","arima_011","sarima_110_100_52"]
    for h in H:
        validation = r[(r.phase == "validation") & (r.weeks_ahead == h) & r.complete].copy()
        validation["order"] = validation.model.map({k:i for i,k in enumerate(order)})
        name = validation.sort_values(["mae_eur_100kg","order"]).model.iloc[0]
        test = r[(r.phase == "test") & (r.weeks_ahead == h)].set_index("model")
        selected.append({"horizon":h, "model":name, "test_mae": rounded(test.loc[name,"mae_eur_100kg"]),
                         "naive_test_mae":rounded(test.loc["naive","mae_eur_100kg"]),
                         "test_skill_pct":rounded(test.loc[name,"mae_skill_pct"])})
    stationarity = pd.read_csv(docs / "week7_stationarity.csv")
    break_test = pd.read_csv(docs / "week7_break_test.csv").iloc[0]
    farm = read("farm_profitability.csv").iloc[0]
    eu = read("eu_market_statistics.csv").set_index("market_code")
    if not eu.reference_week.eq("2026-12-14").all() or int(eu.calendar_weeks.iloc[0]) != 120:
        raise ValueError("This publication requires the separate December 24 EU vintage")
    return {
        "belgian": {"archive_date":"2026-12-16", "first_week":signal.week_start.iloc[0],
                    "last_week":signal.week_start.iloc[-1], "weeks":len(signal),
                    "matched_weeks":int(signal.signal.notna().sum()), "missing_grain_weeks":int(signal.signal.isna().sum()),
                    "latest_pig_eur_100kg":rounded(latest.pig_eur_100kg), "latest_grain_eur_t":rounded(latest.grain_eur_t),
                    "latest_ratio":rounded(latest.signal), "median_ratio":rounded(signal.signal.median())},
        "operational_audit":older,
        "research": {"development_n":int(stationarity.n.max()), "development_end":stationarity.development_end.iloc[0],
                     "forecasts":int(r.n_expected.sum()), "successful_forecasts":int(r.n_success.sum()),
                     "validation_origins":13, "test_origins":13,
                     "stationarity":[{"transformation":row.transformation,"test":row.test,"lag":int(row.lag),
                                       "statistic":rounded(row.statistic,4),"critical_5pct":rounded(row.critical_5pct,4),
                                       "reject_5pct":bool(row.reject_5pct)} for row in stationarity.itertuples()],
                     "candidate_break":break_test.candidate_break_week,
                     "break_statistic":rounded(break_test.statistic,4),
                     "break_critical_5pct":rounded(break_test.critical_5pct,4),
                     "break_reject_5pct":bool(break_test.reject_5pct),"selected":selected},
        "illustrative_finishing":{"week":farm.market_week_start,"revenue":rounded(farm.revenue_eur_per_placement),
                                  "variable_cost":rounded(farm.variable_cost_eur_per_placement),
                                  "contribution":rounded(farm.contribution_eur_per_placement),
                                  "overhead":rounded(farm.allocated_overhead_eur_per_placement),
                                  "margin_after_overhead":rounded(farm.margin_after_assumed_overhead_eur_per_placement),
                                  "contribution_break_even":rounded(farm.contribution_break_even_eur_100kg),
                                  "full_cost_break_even":rounded(farm.modeled_full_cost_break_even_eur_100kg)},
        "europe": {"archive_date":"2026-12-24","reference_week":eu.reference_week.iloc[0],
                   "calendar_weeks":int(eu.calendar_weeks.iloc[0]),"member_states":int(len(eu)-1),
                   "reporting_member_states":int(eu.drop(index="EU").price_eur_100kg.notna().sum()),
                   "be_price":rounded(eu.loc["BE","price_eur_100kg"]),"eu_price":rounded(eu.loc["EU","price_eur_100kg"]),
                   "be_eu_spread":rounded(eu.loc["BE","spread_to_eu_eur_100kg"]),
                   "be_eu_spread_pct":rounded(eu.loc["BE","spread_to_eu_pct"]),
                   "germany":rounded(eu.loc["DE","price_eur_100kg"]),
                   "france":rounded(eu.loc["FR","price_eur_100kg"]),"spain":rounded(eu.loc["ES","price_eur_100kg"])}
    }


def compare_r(archived, recreated):
    """Match the actual independent R output by keys, not rounded report text."""
    for name in ("accuracy","stationarity","break_test"):
        old = pd.read_csv(Path(archived)/f"week7_{name}.csv")
        new = pd.read_csv(Path(recreated)/f"ts_{name}.csv")
        pd.testing.assert_frame_equal(old,new,check_exact=False,rtol=1e-7,atol=1e-8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--initialize", action="store_true", help="Create manifest once from the archived data; never overwrite")
    parser.add_argument("--r-output", type=Path, help="Compare freshly recreated R outputs against committed Week 7 tables")
    args = parser.parse_args()
    observed = metrics(args.root)
    path = args.root / "docs/portfolio_metrics.json"
    if args.initialize:
        if path.exists():
            raise FileExistsError(path)
        path.write_text(json.dumps(observed,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    elif json.loads(path.read_text(encoding="utf-8")) != observed:
        raise ValueError("Portfolio manifest differs from archived research outputs; review frozen data and figures")
    if args.r_output:
        compare_r(args.root/"docs",args.r_output)
    print("Archived portfolio metric verification PASS: Belgian, Week 2 audit, Week 5 assumptions, EU panel and Week 7 research.")


if __name__ == "__main__":
    main()
