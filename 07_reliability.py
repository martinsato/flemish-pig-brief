"""Generate an auditable Week 2 companion report and chart."""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from forecast_audit import (HORIZONS, MODELS, audit_metrics, market_scenarios,
                            rolling_audit)
from forecast_model import load_class_e
from market_data import atomic_write, write_csv

OUT = Path("data/clean")
LABELS = {
    "last_value": "Last price", "seasonal_naive": "Same week last year",
    "drift": "Random walk + drift", "ar1_difference": "AR(1) on price changes",
    "direct_regression": "Direct regression", "production": "Published rule",
}


def table(headers, rows):
    return ["| " + " | ".join(headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
            *["| " + " | ".join(str(x) for x in row) + " |" for row in rows]]


def render_report(y, accuracy, intervals, scenarios):
    long = accuracy[accuracy.period.eq("last_156_weeks")]
    recent = accuracy[accuracy.period.eq("last_52_weeks")]
    long_ranges = intervals[intervals.period.eq("last_156_weeks")]
    recent_ranges = intervals[intervals.period.eq("last_52_weeks")]
    base = scenarios.iloc[0]
    report = [
        "# Forecast reliability and market risk",
        "",
        f"**Latest Class E observation:** {y.index[-1].date()} — EUR {y.iloc[-1]:.2f}/100 kg, Belgium.",
        f"**Latest complete pig/feed week:** {base.reference_week} — "
        f"{base.signal_kg_grain_per_kg_pig:.2f} kg grain per kg pig meat "
        f"(historical median {base.historical_median_signal:.2f}).",
        "",
        "This companion brief evaluates the published forecast rule: last price at one week, "
        "direct regression at 4, 8 and 12 weeks. Challengers are diagnostic only.",
        "",
        "## 1. How reliable are the point forecasts?",
        "",
        "Mean absolute error (MAE, EUR/100 kg); smaller is better. "
        "The same 156 target weeks are used for each horizon and model; the latest 52 are a subset.",
        "",
    ]
    rows = []
    for h in HORIZONS:
        a = long[long.weeks_ahead.eq(h)].set_index("model")
        b = recent[recent.weeks_ahead.eq(h)].set_index("model")
        # Exclude the duplicate production rule from selecting the descriptive best model.
        best = b.drop(index="production").mae_eur_100kg.idxmin()
        rows.append([h, f"{a.loc['production','mae_eur_100kg']:.2f}",
                     f"{b.loc['last_value','mae_eur_100kg']:.2f}",
                     f"{b.loc['production','mae_eur_100kg']:.2f}",
                     f"{b.loc['production','mae_skill_pct']:+.1f}%",
                     f"{b.loc['production','bias_eur_100kg']:+.2f}",
                     LABELS[best], f"{b.loc[best,'mae_eur_100kg']:.2f}"])
    report += table(["Horizon (weeks)", "Published MAE (156w)", "Last price MAE (52w)",
                     "Published MAE (52w)", "Skill vs last price (52w)",
                     "Published bias (52w)", "Lowest recent MAE (descriptive)", "Its MAE"], rows)
    report += [
        "",
        "Positive skill means smaller MAE than last price; negative skill means worse. "
        "Positive bias means prices were overpredicted.",
        "",
        "### Alternative models: latest 52 weeks",
        "",
    ]
    rows = []
    for h in HORIZONS:
        b = recent[recent.weeks_ahead.eq(h)].set_index("model")
        rows.append([h, *[f"{b.loc[m,'mae_eur_100kg']:.2f}" for m in MODELS[:-1]]])
    report += table(["Weeks", *[LABELS[m] for m in MODELS[:-1]]], rows)
    report += [
        "",
        "The lowest recent MAE is a retrospective comparison, not a recommendation to switch. "
        "The production rule was selected using historical evidence, so these results are not "
        "an untouched prospective validation.",
        "",
        "## 2. Are the model ranges wide enough?",
        "",
        "The default range uses the expanding 80th percentile of matured absolute errors. "
        "Coverage is the observed fraction of targets inside it; the interval score penalizes "
        "both wide bands and misses (lower is better for the same nominal level).",
        "",
    ]
    rows = []
    cautions = []
    for h in HORIZONS:
        l = long_ranges[(long_ranges.weeks_ahead == h) & (long_ranges.calibration == "expanding_80")].iloc[0]
        r = recent_ranges[(recent_ranges.weeks_ahead == h) & (recent_ranges.calibration == "expanding_80")].iloc[0]
        s = recent_ranges[(recent_ranges.weeks_ahead == h) & (recent_ranges.calibration == "expanding_90")].iloc[0]
        rows.append([h, f"{l.coverage_pct:.1f}%", f"{r.coverage_pct:.1f}%",
                     f"{r.below_pct:.1f}%", f"{r.above_pct:.1f}%",
                     f"{r.mean_width_eur_100kg:.2f}", f"{r.mean_interval_score:.2f}",
                     f"{s.coverage_pct:.1f}%", f"{s.mean_width_eur_100kg:.2f}"])
        if r.coverage_pct < 80:
            cautions.append(f"- **{h} {'week' if h == 1 else 'weeks'}:** recent default coverage was {r.coverage_pct:.1f}% "
                            f"versus the 80% target. The exploratory 90% range covered "
                            f"{s.coverage_pct:.1f}%, but averaged "
                            f"EUR {s.mean_width_eur_100kg-r.mean_width_eur_100kg:.2f}/100 kg wider.")
    report += table(["Weeks", "80% range, 156w", "80% range, 52w", "Miss below (52w)",
                     "Miss above (52w)", "Mean width, EUR (52w)", "Interval score (52w)",
                     "90% sensitivity coverage (52w)", "90% mean width, EUR (52w)"], rows)
    report += ["", *(cautions or ["- No default horizon was below 80% in the latest 52 targets."]),
               "", "The 90% sensitivity and shorter calibration windows are exploratory; "
               "the production intervals are unchanged. Historical coverage is not a probability "
               "guarantee; forecast errors overlap, particularly at longer horizons.",
               "", "![Forecast accuracy and calibration](forecast_reliability.png)",
               "", "## 3. What could a price shock mean for the grain purchasing ratio?", "",
               f"These scenarios start from the same complete observation week "
               f"({base.reference_week}): pig price EUR {base.pig_eur_100kg:.2f}/100 kg, "
               f"50/50 grain mix EUR {base.grain_eur_t:.2f}/tonne.", ""]
    report += table(["Illustrative scenario", "Pig change", "Grain change",
                     "Pig EUR/100 kg", "Grain EUR/t", "Kg grain/kg pig", "Change vs observed"],
                    [[r.scenario, f"{r.pig_change_pct:+d}%", f"{r.grain_change_pct:+d}%",
                      f"{r.pig_eur_100kg:.2f}", f"{r.grain_eur_t:.2f}",
                      f"{r.signal_kg_grain_per_kg_pig:.2f}", f"{r.change_vs_observed_pct:+.1f}%"]
                     for r in scenarios.itertuples()])
    adverse = scenarios.iloc[3]
    report += [
        "",
        f"A simultaneous 10% drop in pig price and 10% increase in grain price would "
        f"lower grain purchasing power to {adverse.signal_kg_grain_per_kg_pig:.2f} kg per kg pig "
        f"({adverse.change_vs_observed_pct:+.1f}%). These are fixed illustrative shocks, "
        "not forecasts, estimated probabilities, actual farm margins or a feed formulation.",
        "",
        "## Method and limitations",
        "",
        f"- Evaluation targets: {long.first_target.iloc[0]} to {long.last_target.iloc[0]}; "
        f"recent subset: {recent.first_target.iloc[0]} to {recent.last_target.iloc[0]}.",
        "- For horizon h, forecast origin = target week minus h weeks; training labels and "
        "interval-calibration errors have targets no later than their respective origin.",
        "- Seasonal naive uses the target's price 52 weeks earlier; classical drift uses the "
        "historical average change; AR(1) fits an intercept and lagged change by conditional "
        "least squares and recursively projects changes. No challenger is tuned or promoted.",
        "- This is a retrospective, revised-data rolling-origin evaluation, not a real-time "
        "data-vintage test. Reporting delays and prior revisions are not reconstructed.",
        "- Base-R independent verification in GitHub Actions compares each audit row with "
        "an independently rebuilt forecast and interval width, and also checks the latest "
        "published forecast. See the accompanying R validation CSV in the completed artifact.",
        "- The grain purchasing ratio omits other feed inputs, energy, labor, yields and "
        "other expenses; prices are national Belgian market observations, not Flanders-only "
        "farm receipts. Missing grain weeks are not filled.",
        "",
        "Machine-readable outputs: forecast_audit_rows.csv, forecast_accuracy.csv, "
        "forecast_interval_diagnostics.csv, market_risk_scenarios.csv. "
        "The standard weekly summary and production forecast are unchanged.",
    ]
    return "\n".join(report) + "\n"


def draw_chart(accuracy, intervals, output):
    recent = accuracy[accuracy.period.eq("last_52_weeks")]
    ranges = intervals[intervals.period.eq("last_52_weeks")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.7), layout="constrained")
    colors = {"production": "#136f78", "last_value": "#6b7280",
              "seasonal_naive": "#a06a34", "drift": "#7762a6", "ar1_difference": "#b34c37"}
    ax = axes[0]
    for model in colors:
        a = recent[recent.model.eq(model)].sort_values("weeks_ahead")
        ax.plot(a.weeks_ahead, a.mae_eur_100kg, marker="o", label=LABELS[model],
                color=colors[model], linewidth=2 if model == "production" else 1.2,
                linestyle="-" if model == "production" else "--", markersize=4)
    ax.set(title="Point forecast errors", xlabel="Weeks ahead", ylabel="MAE (EUR / 100 kg)",
           xticks=HORIZONS, ylim=(0, None))
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    ax = axes[1]
    for name, color, label in [
        ("expanding_80", "#136f78", "Published 80% range"),
        ("expanding_90", "#b34c37", "Exploratory 90% range"),
    ]:
        r = ranges[ranges.calibration.eq(name)].sort_values("weeks_ahead")
        ax.plot(r.weeks_ahead, r.coverage_pct, marker="o", color=color, label=label, linewidth=2)
    ax.axhline(80, color="#136f78", alpha=.50, linestyle="--", linewidth=1)
    ax.axhline(90, color="#b34c37", alpha=.50, linestyle="--", linewidth=1)
    ax.set(title="Observed interval coverage", xlabel="Weeks ahead", ylabel="Targets inside range (%)",
           xticks=HORIZONS, ylim=(0, 105))
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.2)
    fig.suptitle("Forecast reliability | latest 52 target weeks", fontsize=14, fontweight="bold")
    fig.savefig(output, dpi=150)
    plt.close(fig)


def main():
    y = load_class_e()
    audit = rolling_audit(y)
    accuracy, intervals = audit_metrics(audit)
    scenarios = market_scenarios(pd.read_csv(OUT / "signal.csv", parse_dates=["week_start"]))
    for frame, name in [(audit, "forecast_audit_rows.csv"), (accuracy, "forecast_accuracy.csv"),
                        (intervals, "forecast_interval_diagnostics.csv"),
                        (scenarios, "market_risk_scenarios.csv")]:
        write_csv(frame, OUT / name)
    draw_chart(accuracy, intervals, OUT / "forecast_reliability.png")
    atomic_write(OUT / "forecast_reliability.md", render_report(y, accuracy, intervals, scenarios).encode())
    print(f"Forecast reliability audit written ({len(audit)} rolling-origin predictions).")


if __name__ == "__main__":
    main()
