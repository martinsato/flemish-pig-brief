# Flemish Pig Price & Weather Brief

**Applied agricultural economics · statistical data analysis · reproducible market intelligence**

An automated, evidence-led market brief for Flemish pig farmers and advisers. Public Belgian pig and grain quotations are transformed into a purchasing-power indicator, benchmarked forecasts and transparent uncertainty estimates. The market statistics are national Belgian observations, not a farm survey. A separate regional weather outlook supports planning.

[Read the research paper (PDF)](docs/flemish_pig_market_research.pdf) · [Research manuscript](docs/research_paper.md) · [Reproduce the analysis](docs/REPRODUCIBILITY.md) · [Data dictionary](docs/DATA_DICTIONARY.md)

## Research at a glance

![Belgian carcass quotation and grain purchasing-power history](docs/research_figures/market_history.png)

| Result | Verified archived value |
|---|---:|
| Belgian weekly carcass observations, Nov 2015–Dec 2026 | 578 |
| Weeks with matched feed wheat and barley | 533 |
| Belgian Class E quotation, 7 Dec 2026 | €135.99/100 kg |
| Grain purchasing power, 7 Dec 2026 | 6.70 kg grain/kg carcass |
| Historical median purchasing power (matched weeks) | 8.05 kg/kg |
| Later EU panel, Belgium vs published EU, 14 Dec 2026 | €136.31 vs €139.26/100 kg |

**These are dated research examples, not current prices.** The Belgian history uses a 16 December 2026 archive; the separate European panel uses a 24 December archive. The grain ratio is not profit or the price of compound feed. Missing observations are never invented.

## Statistical contribution

The operational forecasting audit uses chronological expanding-window evaluation against simple benchmarks. An independent R analysis compares six prespecified models on distinct validation and later test origins, with 624 successful forecasts. Models are selected by validation MAE, not by their eventual test results.

![Held-out forecast MAE of the validation-selected model against last value](docs/research_figures/heldout_mae.png)

| Horizon | Validation-selected model | Held-out MAE (€ per 100 kg) | Last-value MAE |
|---|---|---:|---:|
| 1 week | ARIMA(1,1,0) | 3.03 | 2.83 |
| 4 weeks | SARIMA(1,1,0)(1,0,0)[52] | 9.23 | 9.72 |
| 8 weeks | Existing production | 14.17 | 15.86 |
| 12 weeks | Existing production | 14.07 | 15.73 |

The one-week ARIMA does not outperform the benchmark. In the separate operational audit the nominal 80% empirical price ranges cover only 65.4% and 69.2% of the latest 52 four- and eight-week targets. Undercoverage is reported rather than concealed. The held-out sample is small (13 origins per horizon), and these differences are descriptive, not evidence of statistically significant superiority.

## Analytical components

| Component | Method and evidence |
|---|---|
| Data engineering | Validated Commission price ingestion, date alignment, provenance and deterministic replay |
| Agricultural economics | Relative feed-grain purchasing power, assumption-based finishing economics and break-even sensitivity ([example](docs/week5_example.md)) |
| Forecast reliability | Benchmark MAE, RMSE, bias, expanding error ranges and independent base-R verification ([example](docs/week2_example.md)) |
| European markets | Published Class E EU aggregate, country differences, reporting coverage and log-change correlations ([example](docs/week6_example.md)) |
| Advanced statistical analysis | ADF, KPSS, possible structural break, STL, ACF/PACF, ARIMA/SARIMA, residual checks and held-out comparisons ([example](docs/week7_example.md)) |
| Communication | Thematic R Shiny dashboard, downloadable reports, separately validated 14-day weather outlook |
| Reproducibility | Python/R checks, archived inputs and hashes, chronological tests, automated Actions refresh |

## Run the archived example

Requires Python 3.12 and R for independent verification. From a fresh checkout:

```bash
python -m pip install -r requirements.txt
python run_pipeline.py --snapshot-date 2026-12-16
python 10_eu_markets.py --snapshot data/raw/eu_class_e_2026-12-24.csv --metadata data/raw/eu_class_e_2026-12-24_provenance.json
python scripts/portfolio_metrics.py
python -m unittest discover -s tests
```

For the independent R audit, advanced modeling, hash verification, report generation and Windows instructions, use the [complete reproducibility guide](docs/REPRODUCIBILITY.md). For live data, use the [Weekly market brief workflow](https://github.com/martinsato/flemish-pig-brief/actions/workflows/weekly-brief.yml) or the live commands in the guide. The archived paper deliberately stays fixed when new data arrive.

### Existing R Shiny dashboard

```r
install.packages(c("shiny", "bslib", "plotly"))
shiny::runApp(".")
```

Run from the repository root. An archived snapshot has no current weather; the dashboard hides unavailable or expired weather. Public Shinylive deployment is optional and requires a successful configuration and deployment. The existing app is unchanged.

## Research and technical documentation

- [Research paper PDF](docs/flemish_pig_market_research.pdf) and [editable manuscript](docs/research_paper.md)
- [Data and output dictionary](docs/DATA_DICTIONARY.md)
- [Complete reproducibility guide](docs/REPRODUCIBILITY.md)
- [Verified numerical manifest](docs/portfolio_metrics.json), [research R session](docs/week7_session.txt) and [development/technical notes](TECHNICAL_NOTES.md)
- [Automated checks and research artifacts](https://github.com/martinsato/flemish-pig-brief/actions)

**Sources:** European Commission [Meat Market Observatory](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/meat/pigmeat-statistics_en), [Crops Market Observatory](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/crops/cereals-statistics_en) and [Open-Meteo](https://open-meteo.com/en/docs) (weather only).

**Status:** Eight-phase portfolio research implementation; ongoing market and weather refreshes depend on upstream source availability. This is a reproducible applied research demonstration, not a peer-reviewed paper, measured farm profitability or a guaranteed forecast.
