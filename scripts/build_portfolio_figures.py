"""Recreate research-paper figures from verified frozen snapshots."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

from portfolio_metrics import ROOT, metrics

GREEN, NAVY, COPPER, GREY = "#23634c", "#35546b", "#af6837", "#65756f"
OUT = ROOT / "docs/research_figures"


def style(ax):
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="y", alpha=.20)
    ax.set_axisbelow(True)


def main():
    m = metrics()
    import json
    if m != json.loads((ROOT/"docs/portfolio_metrics.json").read_text()):
        raise ValueError("Frozen portfolio metrics differ; do not silently regenerate a different vintage")
    OUT.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({"font.size":10.5, "axes.labelsize":10, "axes.titlesize":12.5,
                         "axes.titleweight":"bold","font.family":"DejaVu Sans"})
    s = pd.read_csv(ROOT/"data/clean/signal.csv",parse_dates=["week_start"])
    fig,ax=plt.subplots(2,1,figsize=(8,4.1),sharex=True,layout="constrained")
    ax[0].plot(s.week_start,s.pig_eur_100kg,color=GREEN,lw=1.5)
    ax[0].scatter(s.week_start.iloc[-1],s.pig_eur_100kg.iloc[-1],color=GREEN,s=23,zorder=3)
    ax[0].set_ylabel("EUR/100 kg carcass")
    ax[0].set_title("Belgian national Class E quotation",loc="left")
    ax[1].plot(s.week_start,s.signal,color=NAVY,lw=1.2)
    ax[1].axhline(s.signal.median(),ls="--",color=COPPER,lw=1.5,label="Historical median: 8.05")
    ax[1].scatter(s.week_start.iloc[-1],s.signal.iloc[-1],color=NAVY,s=23,zorder=3)
    ax[1].set_title("Grain purchasing-power ratio (missing weeks remain gaps)",loc="left")
    ax[1].set_ylabel("kg grain / kg carcass")
    ax[1].legend(frameon=False,loc="upper right",fontsize=9)
    ax[1].xaxis.set_major_locator(mdates.YearLocator(2))
    ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for a in ax: style(a)
    fig.savefig(OUT/"market_history.png",dpi=150)
    plt.close(fig)

    audit=m["operational_audit"]
    h=np.arange(len(audit)); labels=[str(row["horizon"]) for row in audit]
    fig,ax=plt.subplots(figsize=(8,2.7),layout="constrained")
    bars1=ax.bar(h-.18,[row["coverage_156w_pct"] for row in audit],.36,color=NAVY,label="156 target weeks")
    bars2=ax.bar(h+.18,[row["coverage_52w_pct"] for row in audit],.36,color=GREEN,label="Latest 52 weeks")
    ax.axhline(80,color=COPPER,ls="--",lw=1.5,label="80% nominal target")
    ax.bar_label(bars1,fmt="%.1f",padding=2,fontsize=9)
    ax.bar_label(bars2,fmt="%.1f",padding=2,fontsize=9)
    ax.set(ylim=(0,112),xticks=h,xticklabels=labels,xlabel="Forecast horizon (weeks)",
           ylabel="Observed coverage (%)")
    ax.legend(loc="upper center",ncol=3,frameon=False,fontsize=9)
    style(ax)
    fig.savefig(OUT/"interval_coverage.png",dpi=150)
    plt.close(fig)

    results=m["research"]["selected"]
    fig,ax=plt.subplots(figsize=(8,2.7),layout="constrained")
    b1=ax.bar(h-.18,[row["naive_test_mae"] for row in results],.36,color="#aab9b4",label="Last-value benchmark")
    b2=ax.bar(h+.18,[row["test_mae"] for row in results],.36,color=GREEN,label="Validation-selected method")
    for bars in (b1,b2): ax.bar_label(bars,fmt="%.2f",padding=3,fontsize=9)
    ax.set(ylim=(0,20),xticks=h,xticklabels=labels,xlabel="Forecast horizon (weeks)",
           ylabel="Held-out MAE (EUR/100 kg)")
    ax.legend(loc="upper left",frameon=False,fontsize=9)
    style(ax)
    fig.savefig(OUT/"heldout_mae.png",dpi=150)
    plt.close(fig)
    print("Three figures rendered from the verified frozen publication manifest.")


if __name__=="__main__":
    main()
