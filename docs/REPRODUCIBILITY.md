# Reproduce the research

[Portfolio overview](../README.md) · [Data dictionary](DATA_DICTIONARY.md) · [Paper](research_paper.md)

## 1. Inputs and environment

Clone the project into a working directory, then run all commands at its root. The archived analysis uses Python 3.12, pinned dependencies in `requirements.txt`, and R with `urca` 1.3-4 for the advanced study. The archived R version and platform are recorded in [week7_session.txt](week7_session.txt). For a clean local environment:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell, use this instead:
# .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On Windows, if `python` is unavailable or points to a different version, create the environment with `py -3.12 -m venv .venv`. Use a terminal where `Rscript --version` works, or add your installed R's bin directory to PATH. The archive replay requires no live Commission/weather requests once dependencies have been installed. Do not mix it with a concurrent live refresh.

## 2. Replay the two distinct archived vintages

The Belgian series uses the 16 December 2026 JSON snapshots and ends 7 December 2026. The EU comparison is a separate 24 December normalized archive whose reference week is 14 December 2026.

```bash
python -m unittest discover -s tests
python run_pipeline.py --snapshot-date 2026-12-16
sha256sum --check tests/replay_expected.sha256
sha256sum --check tests/farm_replay_expected.sha256
Rscript R/check_forecast_audit.R
python 10_eu_markets.py --snapshot data/raw/eu_class_e_2026-12-24.csv --metadata data/raw/eu_class_e_2026-12-24_provenance.json
sha256sum --check tests/eu_replay_expected.sha256
Rscript R/check_eu_markets.R
```

The Belgian replay intentionally skips the EU stage; the independent snapshot command activates it. The SHA-256 files verify regenerated CSVs, not just rounded examples. If `sha256sum` is unavailable on Windows, the equivalent verification in Python can be run at the repository root:

```python
from pathlib import Path
import hashlib

for manifest in Path("tests").glob("*replay_expected.sha256"):
    for line in manifest.read_text().splitlines():
        if not line.strip():
            continue
        expected, filename = line.split(maxsplit=1)
        file = Path(filename.lstrip("*"))
        got = hashlib.sha256(file.read_bytes()).hexdigest()
        assert got == expected, f"Hash mismatch: {file}"
        print(f"OK: {file}")
```

Save those lines to a temporary Python file outside the repository and run it while your current directory is the repository root. On success, the regenerated Week 5 and 6 Markdown reports also match [the finishing example](week5_example.md) and [European example](week6_example.md). Independent R reconstruction compares underlying forecasts/calibration and EU calculations, rejecting altered data.

## 3. Reproduce the advanced time series research

```bash
Rscript scripts/install_time_series_packages.R
Rscript tests/test_time_series.R
Rscript scripts/time_series_analysis.R
python scripts/check_ts_analysis.py
python scripts/portfolio_metrics.py --r-output data/clean
```

The analysis generates `data/clean/ts_*` outputs: development tests, decomposition, chronological backtests, selected models, accuracy, residual diagnostics, latest research-only point forecasts, graphics and execution session. The last command checks the archived metric manifest and independently recreated R score tables against the committed Week 7 tables (tight floating-point tolerance). The Week 7 paper evidence is based on 13 validation and 13 later test origins, six candidate methods, four horizons and 624 forecast rows. The live production model is not silently replaced by the research-selected model.

## 4. Rebuild the frozen paper and figures

Only do this after both archives and the prior verification steps pass.

```bash
python scripts/portfolio_metrics.py
python scripts/build_portfolio_figures.py
python -m pip install -r requirements-report.txt
python scripts/build_research_paper.py
```

This rebuilds the three figures from validated archived data and renders [the manuscript](research_paper.md) into `docs/flemish_pig_market_research.pdf`. Exact PNG/PDF bytes may differ across platforms/fonts, but the metric manifest and generated analytical data are checked separately. Do not use `--initialize` on an existing archive, and do not update this archived publication with live data.

## 5. Run the existing application (optional)

In R from the project root:

```r
install.packages(c("shiny", "bslib", "plotly"))
shiny::runApp(".")
```

Use the archived data for a historical exploration. The regional weather tab is correctly unavailable until a validated, fresh forecast exists. No weather observation is imputed or fetched as part of the archive replay.

## 6. Refresh as a separate exercise

```bash
python run_pipeline.py
Rscript R/check_forecast_audit.R
Rscript R/check_eu_markets.R
Rscript scripts/time_series_analysis.R
python scripts/check_ts_analysis.py
python weather.py
```

Live usage requires external connectivity to Commission workbooks and Open-Meteo, and the preceding dependency installation. The regular [Weekly market brief workflow](https://github.com/martinsato/flemish-pig-brief/actions/workflows/weekly-brief.yml) performs verification and publishes dated artifacts; run it against `main` or wait for its configured daily schedule. Retrieve the latest successful `market-brief-...` artifact to examine a fresh market snapshot, not the static paper. A failed weather fetch leaves the verified market artifact available but prevents a new combined public-site release. See [technical notes](../TECHNICAL_NOTES.md) for the opt-in Pages gate and how to load a validated bundle locally.

## 7. Expected archived results and interpretation

| Check | Expected |
|---|---|
| Belgian weeks / matched grain weeks | 578 / 533 |
| Grain purchasing-power ratio / matched median | 6.70 / 8.05 |
| Latest-52-target 4-week production MAE / coverage | 8.72 EUR/100 kg / 65.4% |
| Latest-52-target 8-week production MAE / coverage | 14.65 EUR/100 kg / 69.2% |
| Week 7 successful forecasts | 624 of 624 |
| Held-out 1-week ARIMA / last-value MAE | 3.03 / 2.83 EUR/100 kg |
| Held-out 4-week SARIMA / last-value MAE | 9.23 / 9.72 EUR/100 kg |
| EU reference / Belgium–EU spread | 14 Dec 2026 / -2.95 EUR/100 kg |

See [portfolio_metrics.json](portfolio_metrics.json) for the numerical publication record. The report uses national quotations and an illustrative budget, not farm account data. Its results describe a frozen, revised vintage; they are not a real-time-vintage forecast experiment, causal identification or guaranteed future performance.
