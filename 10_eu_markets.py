"""Generate Europe-wide descriptive price comparisons from the Commission workbook."""
import argparse
from datetime import date
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np

from eu_markets import calculate, load_live, load_snapshot, PEERS, NAMES, UNIT, SOURCE
from market_data import atomic_write

ROOT = Path(__file__).resolve().parent


def fmt(value, suffix="", signed=False):
    if not np.isfinite(value):
        return "—"
    return f"{value:+.2f}{suffix}" if signed else f"{value:.2f}{suffix}"


def report(meta, panel, ref, stats, corr):
    be = stats.set_index("market_code").loc["BE"]
    eu = stats.set_index("market_code").loc["EU"]
    available = stats.query("market_code != 'EU'").price_eur_100kg.dropna()
    rank = int((available < be.price_eur_100kg).sum()) + 1
    lines = [
        "# European pig market comparison",
        "",
        "**Descriptive agricultural price analysis — not a competitiveness ranking or forecast.**",
        "",
        f"Commission workbook published **{meta['publication_date']}**, retrieved {meta['retrieved_on']}.",
        f"Reported calendar: {panel.index[0].date()} to {panel.index[-1].date()} ({len(panel)} weeks).",
        f"Common reference: **{ref.date()}** (latest week with both Belgium and the official EU aggregate).",
        f"Class E prices in {UNIT}; national quotations, not farm-specific receipts.",
        "",
        "## Belgium relative to Europe",
        "",
        f"- Belgium: €{be.price_eur_100kg:.2f}/100 kg; published EU series: €{eu.price_eur_100kg:.2f}/100 kg.",
        f"- Belgium minus EU: {fmt(be.spread_to_eu_eur_100kg, ' EUR/100 kg', True)} "
        f"({fmt(be.spread_to_eu_pct, '%', True)} relative to EU).",
        f"- Belgium ranks {rank} from lowest price among {len(available)} of 27 member states reporting that week (ties share the lower rank).",
        f"- {27-len(available)} member-state quotations are unavailable for this reference week. Missing values are not zero and are not carried forward.",
        "",
        "## Selected market comparison",
        "",
        "| Market | Price (EUR/100 kg) | 4-week change | 52-week change | Spread vs EU (EUR/100 kg) | SD of weekly log changes, last 52 weeks |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    keyed = stats.set_index("market_code")
    for code in PEERS:
        row = keyed.loc[code]
        vol = fmt(row.weekly_log_change_sd_52w_pct, "%")
        lines.append(f"| {row.market} | {fmt(row.price_eur_100kg)} | {fmt(row.change_4w_pct, '%', True)} | "
                     f"{fmt(row.change_52w_pct, '%', True)} | {fmt(row.spread_to_eu_eur_100kg, '', True)} | "
                     f"{vol} (n={row.weekly_log_change_n_52w}) |")
    lines += ["", "## Co-movement with Belgium", "",
              "Pairwise Pearson correlations of exact consecutive weekly log-price changes over the available panel up to the reference date. "
              "At least 26 paired changes and nonzero variation are required. Dates with either change missing are excluded.",
              "", "| Market | Matched weekly changes | Correlation |", "|---|---:|---:|"]
    for code in PEERS[1:]:
        item = corr.set_index("market_code").loc[code]
        lines.append(f"| {item.market} | {item.matched_weekly_log_changes} | {fmt(item.pearson_log_change_correlation)} |")
    lines += [
        "", "![European price trends and relative prices](eu_market_comparison.png)", "",
        "## Method and interpretation", "",
        "- The source Class E sheet provides national and published EU aggregate quotations. The EU series is taken directly from the Commission; it is not our arithmetic average of the countries.",
        "- All 27 member states are retained in the downloadable tables; EL is the Commission's code for Greece. Selected markets are shown for readability, not as a ranked list of producers.",
        "- The latest matched BE/EU week anchors every current quote. No older price is substituted for a missing quotation; the country table includes its last observed week and calendar coverage.",
        "- Four- and 52-week changes are simple percentage changes versus the exact earlier calendar week; if either quote is unavailable the result is missing.",
        "- Weekly variability is the sample standard deviation of 100 × log(P[t]/P[t−1]) over the last 52 calendar change dates, requiring at least 39 observed changes; it is not annualized.",
        "- Pearson correlation uses matched weekly log changes over the report window. These associations do not establish price transmission, causality or statistical significance; shared shocks, serial dependence and overlapping EU composition matter.",
        "- The published workbook is a rolling window, not a complete long-run historical panel. It can contain revisions. This report does not reconstruct missing/confidential quotations or treat national price spreads as measures of costs, profitability, or competitiveness.",
        "- A peer is compared only on the same quoted Class E unit. Differences in marketing contracts, production structure, quality and reporting coverage can affect comparisons.",
        "",
        f"Source: [European Commission Meat Market Observatory workbook]({SOURCE}).",
        "",
    ]
    return "\n".join(lines)


def chart(panel, ref, stats, corr, spread, path):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), layout="constrained")
    fig.suptitle(f"European pig market comparison | Class E | week of {ref.date()}",
                 fontsize=17, weight="bold")
    colors = {"BE": "#176b4d", "EU": "#344d66", "DE": "#b76b34", "NL": "#9877ae",
              "FR": "#7199ba", "ES": "#ce9b46"}
    ax = axes[0, 0]
    for code in ("BE", "EU", "DE", "NL", "FR", "ES"):
        ax.plot(panel.index, panel[code], color=colors[code], lw=2.3 if code in ("BE", "EU") else 1.1,
                label=code, ls="--" if code == "EU" else "-")
    ax.set(title="Observed national and EU quotations", ylabel="EUR/100 kg carcass")
    ax.legend(ncol=3, frameon=False, loc="best")
    ax.grid(alpha=.18)
    ax = axes[0, 1]
    sel = stats.set_index("market_code").loc[list(PEERS)].sort_values("price_eur_100kg", na_position="last")
    y = np.arange(len(sel))
    for k, (code, item) in enumerate(sel.iterrows()):
        value = item.price_eur_100kg
        if np.isfinite(value):
            ax.barh(k, value, color=colors.get(code, "#91a5a0"))
            ax.text(value + 1, k, f"{value:.2f}", va="center", fontsize=9)
        else:
            ax.text(1, k, "Not reported", va="center", fontsize=9, color="#666")
    ax.set_yticks(y, sel.index)
    ax.set_xlim(0, max(10, sel.price_eur_100kg.max()) * 1.2)
    ax.set(title="Same-week comparison", xlabel="EUR/100 kg carcass")
    ax = axes[1, 0]
    ax.plot(spread.week_start, spread.be_minus_eu_eur_100kg, color="#176b4d", linewidth=1.6)
    ax.axhline(0, color="grey", ls="--", linewidth=1)
    ax.set(title="Belgium minus the published EU price", ylabel="EUR/100 kg carcass")
    ax.grid(alpha=.18)
    ax = axes[1, 1]
    sel = corr.set_index("market_code").loc[list(PEERS[1:])]
    for k, (code, item) in enumerate(sel.iterrows()):
        value = item.pearson_log_change_correlation
        if np.isfinite(value):
            ax.barh(k, value, color="#176b4d" if value >= 0 else "#bd653a")
            # Keep labels in a fixed right-hand column, independent of bar width.
            ax.text(1.02, k, f"{value:+.2f}  (n={item.matched_weekly_log_changes})",
                    va="center", fontsize=9)
        else:
            ax.text(1.02, k, f"n={item.matched_weekly_log_changes}; unavailable", va="center", fontsize=9)
    ax.axvline(0, color="grey", linewidth=1)
    ax.set_yticks(range(len(sel)), sel.index)
    ax.set_xlim(-1, 1.52)
    ax.set_xticks([-1, -.5, 0, .5, 1])
    ax.set(title="Matched weekly log-change correlation with BE", xlabel="Pearson r")
    for ax in (axes[0, 0], axes[1, 0]):
        locator = mdates.AutoDateLocator(minticks=4, maxticks=6)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, dpi=120)
    plt.close(fig)


def run(panel, meta, raw, out):
    ref, stats, corr, spread, history = calculate(panel)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    atomic_write(out / "eu_class_e_prices.csv", raw)
    atomic_write(out / "eu_class_e_provenance.json", (json.dumps(meta, indent=2) + "\n").encode())
    for name, table in (("eu_market_statistics.csv", stats), ("eu_market_correlations.csv", corr),
                        ("eu_belgium_spread.csv", spread)):
        atomic_write(out / name, table.to_csv(index=False, float_format="%.8f", date_format="%Y-%m-%d").encode())
    atomic_write(out / "eu_market_comparison.md", report(meta, panel, ref, stats, corr).encode())
    chart(history, ref, stats, corr, spread, out / "eu_market_comparison.png")
    print(f"European comparison complete: {ref.date()}, {len(panel)} calendar weeks, 27 member states + published EU")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, help="Archived normalized panel CSV")
    parser.add_argument("--metadata", type=Path, help="Matching archived provenance JSON")
    parser.add_argument("--out", type=Path, default=ROOT / "data/clean")
    args = parser.parse_args()
    if bool(args.snapshot) != bool(args.metadata):
        parser.error("--snapshot and --metadata must be used together")
    if args.snapshot:
        panel, meta, raw = load_snapshot(args.snapshot, args.metadata)
    else:
        today = date.today()
        raw_dir = ROOT / "data/raw"
        panel, meta, raw = load_live(raw_dir / f"pigs_{today}.xlsx",
                                     raw_dir / f"pigs_{today}_provenance.json",
                                     ROOT / "data/clean/pig_prices.csv", today)
    run(panel, meta, raw, args.out)
