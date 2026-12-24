"""Generate the Week 5 companion report and reproducible economic scenarios."""
import argparse
from dataclasses import asdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import numpy as np
import pandas as pd

from farm_profitability import (budget, load_assumptions, load_reference,
                                sensitivity_table, simulate, simulation_summary, stress_table)

ROOT = Path(__file__).resolve().parent


def report(farm, config, ref, base, stresses, risk):
    def eur(value):
        return f"€{float(value):,.2f}"

    lines = [
        "# Illustrative pig-finishing economics",
        "",
        "**Scenario analysis, NOT measured farm profit or a price forecast.**",
        "",
        f"Market reference week: **{ref.week_start.isoformat()}** (latest matched Class E, wheat and barley).",
        f"Latest Class E week in the input: {ref.latest_pig_week.isoformat()}.",
        "Market inputs are Belgian national quotations, not farm-specific receipts or ration prices.",
        f"Class E: {eur(ref.pig_eur_100kg)}/100 kg carcass; 50/50 grain proxy: {eur(ref.grain_eur_t)}/t.",
        "",
        "## Baseline budget per pig placed",
        "",
        "| Item | Amount |",
        "|---|---:|",
    ]
    items = [
        ("Expected marketed carcass weight (survival-adjusted)", f"{base['marketed_carcass_kg_per_placement']:.2f} kg"),
        ("Feed consumed (full ration charged to each placement)", f"{float(base['feed_kg_per_placement']):.2f} kg"),
        ("Formulated-feed price proxy", eur(base["formulated_feed_proxy_eur_t"]) + "/t"),
        ("Expected sale revenue", eur(base["revenue_eur_per_placement"])),
        ("Feed cost", eur(base["feed_cost_eur_per_placement"])),
        ("Purchased piglet", eur(base["piglet_cost_eur_per_placement"])),
        ("Other variable costs", eur(base["other_variable_cost_eur_per_placement"])),
        ("Total variable costs", eur(base["variable_cost_eur_per_placement"])),
        ("**Contribution over variable costs**", "**" + eur(base["contribution_eur_per_placement"]) + "**"),
        ("Assumed allocated overhead", eur(base["allocated_overhead_eur_per_placement"])),
        ("Modeled total cost", eur(base["modeled_total_cost_eur_per_placement"])),
        ("**Margin after assumed overhead**", "**" + eur(base["margin_after_assumed_overhead_eur_per_placement"]) + "**"),
        ("Contribution break-even carcass price", eur(base["contribution_break_even_eur_100kg"]) + "/100 kg"),
        ("Break-even including assumed overhead", eur(base["modeled_full_cost_break_even_eur_100kg"]) + "/100 kg"),
    ]
    lines.extend(f"| {label} | {value} |" for label, value in items)
    lines.extend([
        "",
        "## Deterministic stress tests",
        "",
        "Percentage shocks apply to Class E, the grain component of feed, and feed conversion relative to the baseline. The feed uplift stays fixed.",
        "",
        "| Scenario | Pig price | Grain price | FCR | Contribution / placement | Margin after overhead / placement |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for row in stresses.itertuples(index=False):
        lines.append(f"| {row.scenario.replace('_', ' ')} | {row.pig_price_change_pct:+d}% | "
                     f"{row.grain_price_change_pct:+d}% | {row.fcr_change_pct:+d}% | "
                     f"{eur(row.contribution_eur_per_placement)} | {eur(row.margin_after_assumed_overhead_eur_per_placement)} |")
    lines.extend([
        "",
        "## Assumption-based Monte Carlo scenario",
        "",
        f"{config.draws:,} independent draws (seed {config.seed}). Multipliers have triangular minimum/mode/maximum distributions:",
        f"- Class E price: {config.pig_price_multiplier}.",
        f"- Grain price: {config.grain_price_multiplier}.",
        f"- Feed conversion: {config.feed_conversion_multiplier}.",
        "",
        "Assumed shocks are independent, not estimated from historical data. These are scenario percentiles, not confidence or forecast intervals. The fraction below zero is conditional on these chosen inputs; it is NOT an estimated real-world loss probability.",
        "",
        "| Metric | Mean | 5th percentile | Median | 95th percentile | Fraction below zero |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for row in risk.itertuples(index=False):
        label = "Contribution" if row.metric.startswith("contribution") else "Margin after assumed overhead"
        lines.append(f"| {label} | {eur(row.mean_eur)} | {eur(row.p05_eur)} | {eur(row.p50_eur)} | "
                     f"{eur(row.p95_eur)} | {row.fraction_below_zero:.2%} ({row.draws_below_zero:,}/{row.draws:,}) |")
    lines.extend([
        "", "![Sensitivity of margin and assumption-based simulation](farm_profitability.png)", "",
        "## Editable illustrative assumptions", "",
        "The defaults are analyst-selected examples, NOT regional farm survey estimates. Replace these with farm records before applying the model.",
        "",
        "| Assumption | Value |", "|---|---:|",
    ])
    lines.extend(f"| {key.replace('_', ' ')} | {value} |" for key, value in asdict(farm).items())
    lines.extend([
        "",
        "## Method and limitations",
        "",
        "- Purchased-piglet finishing only: live weight gain is sale minus placement weight; feed kg is gain times feed conversion (kg feed/kg live gain).",
        "- Expected carcass kg per placement is sale live kg × carcass yield × (1 − mortality). Revenue is expected carcass kg × Class E price / 100.",
        "- Feed proxy is the matched wheat/barley average + assumed non-grain/processing uplift. It is not a purchased complete-feed quote or a ration formulation. Feed cost is feed kg × proxy EUR/t / 1,000.",
        "- All placed pigs incur the full modeled feed, piglet and other costs, even if they die. This is a conservative simplification, not a mortality-timing model.",
        "- Contribution = revenue − feed − piglet − other variable costs. Break-even = modeled costs / marketed carcass kg × 100. Margin after assumed overhead is not accounting net profit; depreciation, unpaid labor, financing, taxes, contracts, premiums, and other costs are not separately estimated.",
        "- This is a static budget at one reference week's prices, not a time-phased finishing-cycle forecast. No farm-level data or future commodity price expectations are inferred.",
        "- Public sources: European Commission Meat Market Observatory (pigmeat) and Crops Market Observatory (feed wheat/barley), through the existing validated data pipeline.",
        "",
    ])
    return "\n".join(lines)


def chart(sensitivity, draws, ref, path):
    key = "margin_after_assumed_overhead_eur_per_placement"
    grid = sensitivity.pivot(index="grain_price_change_pct", columns="pig_price_change_pct", values=key)
    fig, (ax, hist) = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    fig.suptitle(f"Illustrative finishing economics • market week {ref.week_start}", fontsize=15, weight="bold")
    limit = max(abs(grid.to_numpy()).max(), 1)
    image = ax.imshow(grid.to_numpy(), cmap="RdYlGn", norm=TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit),
                      origin="lower", aspect="equal")
    ax.set_xticks(range(len(grid.columns)), [f"{v:+d}%" for v in grid.columns])
    ax.set_yticks(range(len(grid.index)), [f"{v:+d}%" for v in grid.index])
    for i, row in enumerate(grid.to_numpy()):
        for j, value in enumerate(row):
            rgba = image.cmap(image.norm(value))
            lum = .2126 * rgba[0] + .7152 * rgba[1] + .0722 * rgba[2]
            ax.text(j, i, f"{value:.0f}", ha="center", va="center", color="black" if lum > .5 else "white")
    ax.set(xlabel="Pig carcass price shock", ylabel="Grain price shock", title="Margin after assumed overhead (€/pig placed)")
    fig.colorbar(image, ax=ax, shrink=.8, label="€/pig placed")
    hist.hist(draws[key], bins=40, color="#376b57", edgecolor="white", linewidth=.3)
    hist.axvline(0, color="#a52b2b", ls="--", label="Break-even")
    hist.axvline(draws[key].median(), color="#173b30", label="Simulated median")
    hist.set(xlabel="Margin after assumed overhead (€/pig placed)", ylabel="Simulated draws",
             title="Assumption-based simulation (not a probability forecast)")
    hist.legend(frameon=False)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(signal, assumptions, out):
    ref = load_reference(signal)
    farm, config = load_assumptions(assumptions)
    base = budget(farm, ref.pig_eur_100kg, ref.grain_eur_t)
    rows = stress_table(farm, ref)
    grid = sensitivity_table(farm, ref)
    draws = simulate(farm, ref, config)
    risk = simulation_summary(draws)
    risk["seed"] = config.seed
    summary = report(farm, config, ref, base, rows, risk)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, table in (
        ("farm_profitability.csv", pd.DataFrame([{k: float(v) for k, v in base.items()}])),
        ("farm_stress_scenarios.csv", rows), ("farm_sensitivity.csv", grid),
        ("farm_risk_simulation.csv", risk),
    ):
        table.insert(0, "market_week_start", ref.week_start.isoformat())
        table.insert(1, "latest_pig_week_start", ref.latest_pig_week.isoformat())
        table.to_csv(out / name, index=False, float_format="%.8f")
    (out / "farm_profitability.md").write_text(summary, encoding="utf-8")
    chart(grid, draws, ref, out / "farm_profitability.png")
    print(f"Finishing scenarios: {ref.week_start}; contribution €{float(base['contribution_eur_per_placement']):.2f}/placement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signal", type=Path, default=ROOT / "data/clean/signal.csv")
    parser.add_argument("--assumptions", type=Path, default=ROOT / "config/finishing_assumptions.json")
    parser.add_argument("--out", type=Path, default=ROOT / "data/clean")
    args = parser.parse_args()
    run(args.signal, args.assumptions, args.out)
