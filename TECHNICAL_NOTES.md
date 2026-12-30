# Flemish Pig Price Brief — technical development notes

[Return to the portfolio overview](README.md) · [Reproduction guide](docs/REPRODUCIBILITY.md)

This preserves the detailed development and archived example notes from Weeks 1–7. See the portfolio overview for the finished research study.

A weekly, automated one-page brief for Flemish pig farmers and advisers. It turns public data on pig prices and feed grain into a clear market signal and an honest price forecast.

**Status:** archived development notes; eight-phase portfolio implementation complete, ongoing data refresh subject to source availability.

- [x] Data download and cleaning
- [x] Price-cost signal
- [x] Forecast, backtest and forecast ranges
- [x] Independent check of the forecast in R
- [x] Plain-language weekly summary with source-checked figures and optional LLM wording
- [x] Interactive R Shiny dashboard
- [x] Automated tests and offline replay
- [x] Weekly GitHub Actions refresh workflow (runs on the default branch when enabled)
- [x] Week 2 rolling-origin forecast reliability audit, base-R cross-check and illustrative market sensitivity scenarios
- [x] Week 5 illustrative farm profitability and sensitivity analysis
- [x] Week 6 comparative European market statistics and independent R cross-check
- [x] Week 7 advanced R time series research and independent out-of-sample score verification

## The problem

Pig prices alone do not describe the relationship between output prices and feed-grain quotations. This project answers three questions each week:

1. Is the pig price high or low compared with the cost of feed grain?
2. Where could the pig price go over the next 4 to 12 weeks?
3. How certain is that forecast?

## Main findings (data up to the week of 7 December 2026)

- **The archived grain purchasing-power ratio is below its historical median.** One kilo of pig meat buys about 6.7 kg of grain, compared with a median of 8.05 kg since November 2015.
- **The grain proxy increased as the ratio fell.** In the week of 30 November, grain rose from €191.90 to €202.90 per tonne, while the pig price hardly moved.
- **The purchasing-power ratio was already low in late 2021.** The signal was already 3.67 in November 2021. It reached its lowest value, 3.44, in the week of 28 February 2022.
- **The forecast leans towards a modest rise, with a wide range.** The model gives €145 per 100 kg for early March 2027, with a range of €119 to €171. A fall is also possible.

![Price-cost signal](signal.png)

## Data

Source for the archived results below: European Commission, Agri-food Data Portal (weekly prices for Belgium, frozen December 2026 snapshot). Live updates use the Commission observatory workbooks described below.

| Series | Period used | Unit |
|---|---|---|
| Pig price, class E | From November 2015 (available from December 1990) | EUR per 100 kg |
| Feed wheat, Brussels | From November 2015 | EUR per tonne |
| Feed barley, Brussels | From November 2015 | EUR per tonne |

**Cleaning decisions**

- 70 repeated pig price rows around New Year were removed. Each pair had the same price but a different week number.
- Three class E weeks in March 1996 are missing. They were not filled in and fall outside the period used.
- The script stops if the same week ever has two different prices.
- 45 of 578 weeks have no price-cost signal, because a grain price is missing. 41 of them fall in June, July or August. They are left empty.
- Feed maize was left out because it has too many missing weeks.

## Method

### Price-cost signal

```
signal = pig price per kg / grain price per kg
```

It shows how many kilos of grain one kilo of pig meat can buy. The grain price is a simple 50/50 average of feed wheat and feed barley.

### Forecast

A linear regression predicts the change in the pig price from:

- the price change over the last week and the last four weeks
- the gap between the price and its one-year average
- the time of year

The model is refitted for every forecast, using only information that was known at that moment. One week ahead, the brief uses the last known price, because the model did not beat it.

### Forecast ranges

The forecast bands use the 80th percentile of past absolute forecast errors since February 2019. Historical coverage is checked with walk-forward forecasts: each range uses only errors available when that forecast would have been made. This is a backtest target, not a guarantee of future coverage.

## Results

The model was tested on the last 156 weeks against a simple rule: "the price stays as it is today". MAE is the average error in EUR per 100 kg.

| Weeks ahead | 3-year MAE: last value | 3-year MAE: regression | 3-year gain | Latest-year MAE: last value | Latest-year MAE: regression | Latest-year gain |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 2.15 | 2.22 | -3.3% | 2.72 | 2.74 | -0.5% |
| 4 | 7.49 | 6.84 | 8.7% | 9.55 | 8.72 | 8.7% |
| 8 | 12.72 | 10.46 | 17.7% | 15.39 | 14.65 | 4.8% |
| 12 | 15.56 | 12.03 | 22.7% | 16.97 | 16.08 | 5.2% |

The regression does not beat the baseline at one week, so the live one-week forecast remains the last known price. At 8 and 12 weeks the regression still wins in the latest year, but by much less than earlier.

A second rule, "the same price as one year ago", did much worse (MAE 24.17).

**Is the improvement consistent?**

| Weeks ahead | Dec 2023 – Dec 2024 | Dec 2024 – Dec 2025 | Dec 2025 – Dec 2026 | Diebold-Mariano t |
|---|---|---|---|---|
| 4 | -5% | 16% | 9% | 1.23 |
| 8 | 30% | 24% | 5% | 1.97 |
| 12 | 35% | 31% | 5% | 2.02 |

At 8 and 12 weeks the model won in all three years, but by only about 5% in the latest one. The evidence is promising, not conclusive.

**How often did each 80%-target range contain the real price?** (last 3 years / latest year)

| Weeks ahead | Expanding history | Trailing 52 weeks | Trailing 156 weeks |
|---|---:|---:|---:|
| 1 | 82% / 79% | 76% / 79% | 78% / 71% |
| 4 | 83% / 65% | 77% / 65% | 79% / 63% |
| 8 | 85% / 69% | 71% / 60% | 75% / 50% |
| 12 | 92% / 83% | 74% / 65% | 77% / 58% |

Shorter calibration windows did not improve coverage, so the live ranges remain based on expanding history. As a sensitivity check, using the 90th percentile for the 4- and 8-week ranges raised latest-year coverage to 88% and 87% (96% for each over all three years). Their latest-year average half-widths grew from EUR 13.23 to EUR 17.52 and from EUR 18.66 to EUR 25.82 per 100 kg, respectively. That is a substantial increase and overcovers the 80% target in this backtest, so it is not adopted as the default. The limited, overlapping test history cannot establish future coverage.

The detailed horizon-by-horizon accuracy, coverage and interval-width comparison is saved to [forecast_backtest.csv](data/clean/forecast_backtest.csv).

## Week 2: Forecast reliability and economic risk

[Read the reproducible Week 2 example](docs/week2_example.md) (frozen 16 December 2026 snapshot). The current companion report is generated alongside the weekly summary, not manually updated in the README.

![Latest-year forecast reliability, archived example](docs/forecast_reliability.png)

- **Equal-target comparisons:** last price, seasonal naive, classical random walk with drift, AR(1) on price differences (conditional least squares), direct regression and the existing published rule. Every origin is refit using only observed histories; all methods share the last 156 target weeks and the latest 52-week subset.
- **Accuracy and bias:** MAE, RMSE, signed forecast-minus-realized error and MAE skill relative to last price.
- **Range calibration:** expanding 80%, trailing 52/156-week 80%, and expanding 90% sensitivity. For each, report coverage, below/above misses, total width and interval score. The latter penalizes width and misses and should be compared **at the same nominal level**.
- **Market stress scenarios:** illustrative ±10% shocks to pig and grain prices, anchored to the latest *same-week* complete observation. These are mechanical purchasing-power sensitivities, not grain forecasts, probabilities or profitability estimates.
- **Independent verification:** each weekly GitHub Actions run executes a base-R reconstruction of the rolling-origin forecasts, calibration widths, error metrics and latest published forecast before uploading an artifact. This goes beyond checking aggregate README numbers or running dashboard-loader tests.

The standard production forecast and 80% interval definition are unchanged. Challenger rankings are descriptive, not automatic model selection. These retrospective results use revised data and do not reconstruct release lags or point-in-time historical vintages. Since predictions at long horizons overlap, individual target errors should not be treated as independent.

New outputs are generated in `data/clean/`:

| File | Purpose |
|---|---|
| `forecast_reliability.md` and `forecast_reliability.png` | Readable companion report and figure |
| `forecast_audit_rows.csv` | 624 equal-target rows with origin, target, actual, predictions and matured-error calibration widths |
| `forecast_accuracy.csv` | MAE, RMSE, bias and baseline-relative skill |
| `forecast_interval_diagnostics.csv` | Coverage, directional misses, width and proper interval score |
| `market_risk_scenarios.csv` | Same-week grain purchasing-power stress test |
| `forecast_r_validation.csv` | R verification checks, comparison counts and maximum absolute differences |

Run the full Python pipeline, then run `Rscript R/check_forecast_audit.R` from the repository root to reproduce the cross-language check (base R only). GitHub Actions runs both and fails rather than releasing an unverified artifact. CI also modifies a temporary audit row to verify the independent check detects an incorrect forecast.

## Independent check in R

The separately knitted, archived R Markdown report adds descriptive summaries and plots of the pig and grain prices, missing weeks, the price-grain signal, and horizon-level backtest accuracy and coverage. It also checks the forecast independently: it rebuilds the regression, compares it with ARIMA and ETS models on the same 156 weeks, and repeats the Diebold-Mariano test with a small-sample correction.

[**Read the R report**](data/clean/validation.md) ([source code](data/clean/validation.Rmd))

## Limitations

- The signal shows price pressure, not a farmer's profit. It leaves out soy, energy, labour and other costs.
- The 50/50 grain mix is an assumption, not a real feed recipe.
- The 12-week test periods overlap, so three years contain only about 13 separate periods.
- In the latest year, the 4-week and 8-week ranges missed too often. Read them with caution.
- The model cannot foresee shocks such as animal disease, trade bans or war.
- Prices are for Belgium as a whole, not for Flanders alone.

## How to run

```bash
python -m pip install -r requirements.txt
python run_pipeline.py
```

The runner uses the current Python interpreter, runs each script with the repository root as its working directory, and streams its output. It stops at the first failure and reports the script name and exit code. Results change as new weekly prices are published. Python 3.12 and pinned direct dependency versions are used by CI.

Live refreshes use the European Commission's published Excel workbooks rather than the Agri-food Data Portal JSON API, which has repeatedly timed out:
 
- [Meat Market Observatory — pigmeat statistics](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/meat/pigmeat-statistics_en): the weekly pig-price workbook, Belgian Class E and S (EUR/100 kg carcass) and piglets (EUR/head).
- [Crops Market Observatory — cereals statistics](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/crops/cereals-statistics_en): the weekly cereals-price workbook, public Belgian feed wheat and barley, Brussels, departure from production area (EUR/tonne).
 
The Commission reports have rolling historical coverage; the checked-in 16 December 2026 JSON snapshots remain the frozen historical seed. The new workbook replaces only observations it actually publishes for the selected series, including revisions, and leaves older and unrelated records unchanged. Each refresh requires overlapping history for every selected series and checks dates, currency, units, duplicate prices and freshness. A report that is older than the seed, malformed, missing known observations within its coverage, or unavailable fails the workflow instead of silently publishing stale data. Refresh the frozen seed in a separate, validated maintenance change before the rolling workbook no longer overlaps it; revisions outside the workbook coverage are not captured. The original workbooks, normalized JSON, and per-source provenance JSON (URLs, SHA-256 hashes, date coverage, revisions and new observations) are archived together. If the Commission moves its file links or changes the workbook structure, the corresponding endpoint/parser in `market_reports.py` must be reviewed.
 
The Class E series must contain every weekly observation from November 2015. The wheat and barley series must each cover at least 80% of their historical weekly calendar; missing weeks are not imputed. The live pipeline warns when the latest data is more than 14 days old and stops when the latest data is older than 28 days for pig prices or 56 days for either grain series. Different reporting calendars are respected: the latest pig price may be newer than the latest complete price-grain signal.

To reproduce the archived December 2026 results without downloading the workbooks:

```bash
python run_pipeline.py --snapshot-date 2026-12-16
```

This replays the two checked-in raw JSON snapshots and intentionally skips the live freshness check. It rebuilds the clean outputs and charts in place, so use a separate checkout if you need to preserve newer results. CI compares the six regenerated CSV/summary files against the frozen SHA-256 manifest in `tests/replay_expected.sha256`. New data does not require changing this historical reference.

### Weekly automation

The [Weekly market brief workflow](.github/workflows/weekly-brief.yml) is scheduled daily at 09:17 UTC (10:17 CET / 11:17 CEST), as of Week 4. Market prices retain their own weekly quotation date. It can also be started manually from the repository's **Actions** tab once the workflow is on the default branch and Actions is enabled. GitHub may delay scheduled runs. Public repositories with no activity for 60 days can have schedules disabled; re-enable the workflow in Actions if necessary.

Each run installs the pinned Python dependencies, runs the Python unit tests, downloads and validates the data, produces the forecast and weekly summary, and uploads a dated run artifact with the original XLSX files, provenance and raw JSON, cleaned tables, forecast backtest, the Week 2 companion report, tabular diagnostics, independent R check and charts. Artifacts are configured to expire after 90 days. If a stage fails, no new brief is published. The workflow has read-only repository permissions: it does not commit generated files back to `main`.

A separate [test workflow](.github/workflows/tests.yml) runs Python tests, reproduces the archived outputs and runs the base-R dashboard loader tests on pull requests and pushes to `main`. The R job also independently reconstructs the forecast and audit from the frozen snapshot and deliberately checks rejection of a modified forecast row. The separate R Markdown report and Shiny package environment still have their own manual package setup.

| Script | What it does |
|---|---|
| `market_data.py` | Shared ingestion, validation and atomic output helpers |
| `market_reports.py` | Commission workbook downloads, parsing, historical merge and provenance |
| `01_pigs.py` | Downloads and cleans pig prices |
| `02_feed.py` | Downloads and cleans feed grain prices |
| `03_signal.py` | Calculates and plots the price-cost signal |
| `forecast_model.py` | Shared Class E data loader, features and horizon-specific forecast |
| `04_baseline.py` | Measures the two simple forecasting rules |
| `05_model.py` | Backtests the model against the last value |
| `06_forecast.py` | Makes the forecast and writes horizon-specific backtest metrics |
| `forecast_audit.py` | Origin-safe benchmark forecasts, calibration metrics and market stress sensitivities |
| `07_reliability.py` | Builds the Week 2 companion reliability report and diagnostic tables/chart |
| `R/check_forecast_audit.R` | Independently reconstructs and checks Python's forecast audit in base R |
| `08_summary.py` | Writes `data/clean/weekly_summary.md` from the cleaned signal and forecast data |
| `09_profitability.py` | Writes the Week 5 illustrative farm budget, break-even, sensitivities and scenario simulation |

The summary needs `signal.csv` and `forecast.csv`. It works without an LLM and uses a deterministic plain-language lead by default. To enable optional wording from an OpenAI-compatible chat-completions service, set `SUMMARY_API_URL` to the full chat-completions endpoint (HTTPS except for loopback) and `SUMMARY_MODEL` to the model name. Set `SUMMARY_API_KEY` in the environment when the service requires one; do not put credentials in the repository. The model receives only categorical signal/forecast descriptions, and its text is rejected if it contains numbers or date tokens. When enabled, the generated lead is labelled; every figure and date in the saved summary is formatted from validated rows in `signal.csv` and `forecast.csv`. If an enabled service fails or returns invalid text, the script exits with an error and does not write a replacement summary.

Run the project tests:

```bash
python -m unittest discover -s tests
```

To rebuild the R report, open `data/clean/validation.Rmd` in RStudio and click **Knit**. It needs the packages `forecast`, `ggplot2`, `knitr` and `rmarkdown`.

Raw workbooks, normalized JSON and provenance are saved with their date in `data/raw/`. Clean tables, including `forecast.csv`, `forecast_backtest.csv` and `weekly_summary.md`, are saved in `data/clean/`.

## Week 3 — interactive market intelligence dashboard

The Shiny app introduced a responsive, custom agricultural theme in Week 3. Week 4 adds the regional weather view and automated publication:

- **Overview:** independently dated Class E, wheat, barley and complete price-grain cards, recent trends, forecast ranges and historically benchmarked purchasing power.
- **Price explorer:** filter by series and quotation week, examine recent movement, export the selected observations without mixing price units.
- **Forecast & reliability:** 1/4/8/12-week point forecasts with historical-error bars, model comparison, latest 52/156 target-week controls, MAE/RMSE/bias/skill, and interval coverage, directional misses, width and scores. The published forecast rule is unchanged.
- **Risk lab:** simulate independent pig and grain price shocks from -30% to +30%, reset or apply adverse/favorable presets, see the result and download the scenario. It uses the latest complete same-week reference, not a combination of different reporting dates.
- **Weather outlook:** validated 14-day daily forecasts for Roeselare, Ghent and Turnhout, temperature and precipitation charts, wind gusts, illustrative planning flags and CSV export.
- **Data & downloads:** observation dates, missingness, source links, in-memory CSV/report exports, and explicit local snapshot reload.

Launch from the repository root in R:

```r
install.packages(c("shiny", "bslib", "plotly"))
shiny::runApp(".")
```

The repository includes an internally consistent, reproducible **archived example** from the frozen 16 December 2026 inputs (latest pig and complete grain observation: 7 December 2026), including Week 2 diagnostic CSVs and report. This allows immediate local startup without downloading prices. For current data, first run the full Python pipeline and base-R checker:

```bash
python -m pip install -r requirements.txt
python run_pipeline.py
Rscript R/check_forecast_audit.R
```

Alternatively, unpack the latest successful `market-brief-...` GitHub Actions artifact at the repository root (replace the generated `data/clean/` files together). Choose **Data & downloads → Reload local snapshot**. The app checks same-snapshot pig, feed, signal and forecast consistency; a mismatched base refresh is rejected and an already loaded session retains the old valid data. Missing, stale or inconsistent Week 2 metrics are explicitly unavailable, rather than combined with newer prices. The application does not fetch Commission reports directly. Week 4 adds the scheduled weather retrieval and an opt-in automatic GitHub Pages deployment, described below. An archived local market snapshot does not contain a current weather forecast.

Browser CI starts the actual Shiny application in headless Chromium and tests the desktop/mobile layout, all six views, price series and filters, horizon/period selectors, scenario presets, reset, reload and downloads. It uploads screenshots and server logs in a `shiny-ui-preview-...` artifact. Base-R tests additionally reject mismatched snapshots and stale diagnostics, and validate scenario calculations.

**Interpretation:** Belgian national market observations, not Flanders-only farm receipts. The 50/50 grain purchasing-power measure is illustrative, not a complete cost or margin model. Historical forecast-error ranges are not guaranteed outcomes, and market shocks are sensitivity analysis, not forecasts or probabilities. This branch builds and tests the local application; Week 4 includes an opt-in public deployment configuration.


## Week 4 — weather intelligence and automated public dashboard

The existing market and independent R audit pipeline remains the source of truth. **Weekly market brief** is now scheduled daily at 09:17 UTC (10:17 CET / 11:17 CEST) because weather is time-sensitive; price quotations retain their actual weekly dates. Run it manually any time under Actions. The whole verified market bundle is uploaded before the optional public deployment. A weather outage fails the combined refresh and retains the verified market artifact; a failed refresh or build does not replace the previously deployed site.

### Weather data and interpretation

`python weather.py` retrieves three representative locations (Roeselare, Ghent and Turnhout) from the [Open-Meteo Forecast API](https://open-meteo.com/en/docs), using Europe/Brussels local dates and metric daily minimum/maximum air temperature, precipitation total and maximum wind gust. All 42 rows must have the expected location grid, units, day sequence and finite plausible values before the CSV is atomically replaced. R checks the file independently. The app removes elapsed dates and hides all values after 36 hours or if validation fails. It never uses synthetic or old forecasts as current weather. Local usage:

```bash
python run_pipeline.py
Rscript R/check_forecast_audit.R
python weather.py
```

Open-Meteo data are [CC BY 4.0](https://open-meteo.com/en/license); data are normalized to CSV and planning flags added. The free API is for this non-commercial portfolio demonstration; commercial API use requires the appropriate plan or other licensed acquisition. The app's illustrative thresholds (28°C daily high, 0°C daily low, 15 mm daily precipitation, 60 km/h gusts) are **not official warnings, animal-health or operating thresholds**. See [RMI Belgium](https://www.meteo.be/en/) for official warnings. Weather is not used as a predictor of pig prices. Forecast uncertainty grows with lead time. No farm-level inference is made from the three locations.

### One-time public deployment (GitHub Pages, no credentials required)

To enable optional public deployment (if not already enabled):

1. Under repository **Settings → Pages**, choose **GitHub Actions** as the source.
2. Under **Settings → Secrets and variables → Actions → Variables**, add repository variable `PUBLISH_DASHBOARD` with value `true`. Only the main branch can publish; the gate prevents an unconfigured repository from trying to deploy daily.
3. Under **Actions → Weekly market brief → Run workflow**, select branch `main`. Check the refresh, build-site and deploy-site jobs. The deploy job provides the actual published URL (normally `https://martinsato.github.io/flemish-pig-brief/`); do not advertise it until the deployment succeeds. GitHub Pages uses the `github-pages` environment; restrict that environment to the default branch if prompted.
4. Future successful daily runs automatically replace the public site with a new market/weather snapshot; no manual artifact transfer is needed. Open or refresh the browser to load the new release. Each snapshot displays its own observation and retrieval dates. Browser downloads may take a little time on first load since Shinylive loads WebAssembly R and its packages.

The public application uses [Shinylive](https://posit-dev.github.io/r-shinylive/) (the same R Shiny UI and logic, running in the browser, no hosted R server or external account). The build uses an explicit public-file allowlist; raw workbooks, test fixtures, API keys, and unrelated files are not included. It verifies market consistency and current weather before export. The PR workflow uses synthetic weather solely for reproducible browser testing, separate from a real API integration check. Browser screenshots from synthetic tests are labelled as such; they are not current forecasts. GitHub Pages settings and the deployment gate must be enabled once after merge; a passing PR build is not itself a public deployment.

## Week 5 — farm economics and margin risk

The earlier price-to-grain signal measures relative purchasing power, not farm profitability. This separate companion analysis illustrates the economics of a purchased-piglet finishing enterprise. It uses the latest **matched** Belgian Class E carcass and feed-grain quotations, rather than combining prices from different weeks. The farm budget is entirely hypothetical until actual farm records replace the editable assumptions in [config/finishing_assumptions.json](config/finishing_assumptions.json).

For the frozen 7 December 2026 market reference, Class E was €135.99/100 kg and the 50/50 wheat/barley proxy was €202.90/t. With the example inputs, the model yields:

| Example result | Value |
|---|---:|
| Expected sale revenue / pig placed | €124.10 |
| Variable cost / pig placed | €150.25 |
| Contribution / pig placed | −€26.15 |
| Margin after assumed overhead / pig placed | −€41.15 |
| Contribution break-even carcass price | €164.64/100 kg |
| Break-even including assumed overhead | €181.08/100 kg |

**These results are conditional on illustrative farm costs, yields, feed conversion and mortality; they are not observations of Flemish farm profits.** The grain proxy plus an assumed uplift is not a complete-feed market quotation. Costs are charged for every pig placed, even those that die (a conservative simplification); revenue is adjusted for expected survival. The modeled margin after overhead is not accounting net profit. All prices are simultaneous static budget inputs rather than a forecast for the duration of a finishing cycle.

- [Archived example report](docs/week5_example.md) (methods, assumptions, stress tests and simulation).
- [Source model](farm_profitability.py) (unit-checked budget and scenario computations).
- [Editable inputs](config/finishing_assumptions.json) (illustrative, not benchmark estimates).

![Illustrative Week 5 sensitivity and scenario distribution](docs/farm_profitability.png)

The seven deterministic scenarios vary pig price, grain price and feed conversion. A 5 × 5 sensitivity grid isolates price shocks. The seeded Monte Carlo experiment draws independent triangular multipliers using configurable bounds and modes; the resulting fraction below break-even and percentiles are conditional on these analyst-chosen distributions, not empirical or forecast probabilities. Mortality, piglet cost and other overhead are fixed in the simulation but editable in the configuration.

Run only the economic analysis using the latest cleaned signal:

```bash
python 09_profitability.py
```

For offline reproduction, run `python run_pipeline.py --snapshot-date 2026-12-16` first. The regular automated refresh also executes this stage and packages the assumptions and these outputs alongside the earlier market brief:

| File in `data/clean/` | Purpose |
|---|---|
| `farm_profitability.csv` | Baseline budget, contribution and two break-even prices |
| `farm_stress_scenarios.csv` | Seven shocks with full budgets |
| `farm_sensitivity.csv` | 25 price-pair scenarios |
| `farm_risk_simulation.csv` | Seed, draw counts, mean, percentiles and fraction below zero |
| `farm_profitability.md` | Readable methods, market reference date, inputs and results |
| `farm_profitability.png` | Margin sensitivity heatmap and conditional simulation distribution |

To experiment without modifying the project defaults, copy the JSON to a separate file, adjust the inputs, and run `python 09_profitability.py --assumptions my_farm.json --out my_scenarios`. No farm records are required in GitHub; keep confidential farm inputs outside the public repository. All generated tables identify the reference week and latest pig week. The CI replay checks five economic table/report hashes and the archived report against the frozen inputs; the existing six forecast/source/summary hashes remain unchanged. Week 5 does not change the R Shiny dashboard, its public data allowlist or its deployment settings.

## Week 6 — comparative European agricultural price statistics

This companion analysis extends the Belgian brief to comparable Class E carcass quotations across all 27 EU member states and the published EU aggregate. It uses the official [European Commission Meat Market Observatory](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/meat/pigmeat-statistics_en) **Class E Prices** worksheet in the same workbook already downloaded by the Belgian pipeline. The EU series is the published Commission quotation, not an unweighted country average. All prices are EUR/100 kg carcass, not farm-specific receipts.

The archived example was published 23 December and retrieved 24 December 2026. It covers 120 calendar weeks (2 September 2024–14 December 2026), a separate and newer data vintage than the original 16 December Belgian-only replay. On the common week of 14 December:

| Indicator | Result |
|---|---:|
| Belgium Class E | €136.31/100 kg |
| Published EU Class E | €139.26/100 kg |
| Belgium minus EU | −€2.95/100 kg (−2.12%) |
| Countries with same-week observations | 17 of 27 |
| Belgium 52-week change | −9.10% |
| Germany–Belgium weekly log-change correlation | 0.65 (119 paired changes) |

Ten member-state quotations are not reported for that reference week, including the Netherlands, Denmark and Poland; the report shows them as unavailable rather than comparing stale values. The Belgian quote ranks second lowest among the **17 observed countries only**; price differences do not establish productivity, production costs or competitiveness.

- [Archived example report](docs/week6_example.md)
- [Descriptive statistics implementation](eu_markets.py)
- [Independent base-R verifier](R/check_eu_markets.R)
- [Frozen normalized Commission panel](data/raw/eu_class_e_2026-12-24.csv) and [provenance](data/raw/eu_class_e_2026-12-24_provenance.json) (original workbook SHA-256, retrieval date, publication date, panel SHA-256 and source units).

![European price trends, same-week quotations, Belgian–EU spread and pairwise weekly changes](docs/eu_market_comparison.png)

### Statistical methodology

1. Validate worksheet units, unique country headers, Monday dates and ISO weeks, finite positive numeric quotes and publication dates. Confidential/missing cells remain missing; no invented or carried-forward prices.
2. Select the most recent date with both Belgian and official EU quotes. Every cross-sectional comparison uses that date; include last observed dates and coverage per market.
3. Calculate changes at exact 4- and 52-week lags, and sample standard deviations of consecutive weekly log-price changes in the last 52 calendar change dates (minimum 39 observed changes).
4. Calculate pairwise Pearson correlations of weekly log changes with Belgium over the report window (minimum 26 paired changes and nonzero variation). These are descriptive associations, not tests of price transmission or causality. Serial dependence, common shocks and overlapping EU composition matter.
5. Check prices, missingness, coverage, lagged changes, standard deviations, paired counts, correlations and spread series independently in base R. CI also verifies that the check rejects a deliberately altered statistic.

The workbook is a rolling historical window; archived vintages may contain later revisions. Do not mix the example's December 24 vintage with the prior frozen December 16 Belgian results as though they were retrieved on the same day. Further econometric modeling (stationarity, cointegration and structural breaks) needs an appropriate longer panel and out-of-sample validation.

### Reproduce the archived analysis

```bash
python 10_eu_markets.py --snapshot data/raw/eu_class_e_2026-12-24.csv --metadata data/raw/eu_class_e_2026-12-24_provenance.json
Rscript R/check_eu_markets.R
```

For a live refresh, `python run_pipeline.py` calls Week 6 after the existing Belgian pipeline stages. The new stage reuses the already archived same-run pig workbook, checks its provenance and reconciles every available Belgian quotation with the cleaned Belgian Class E data. No additional HTTP request is required. If the schema, source age or reconciliation fails, it does not publish new comparison outputs. The historical Belgian-only `--snapshot-date 2026-12-16` replay skips Week 6; replay the independent EU archive with the command above.

| Generated output in `data/clean/` | Description |
|---|---|
| `eu_class_e_prices.csv` | Validated weekly 27-country panel plus official EU series |
| `eu_class_e_provenance.json` | Source, units, dates and checksums |
| `eu_market_statistics.csv` | Reference-week prices, exact lag changes, spread, sample variability and data coverage |
| `eu_market_correlations.csv` | Pairwise weekly log-change correlation and matched counts |
| `eu_belgium_spread.csv` | Weekly Belgian and EU prices and their absolute/relative differences |
| `eu_market_comparison.md`, `eu_market_comparison.png` | Readable companion report and figure |
| `eu_r_validation.csv` | Independent R verification result |

The regular refresh packages these outputs in its downloadable artifact. The frozen EU replay has its own checksum manifest, independent of the existing Belgian forecast and profitability manifests. No Shiny files or deployment settings change in Week 6.

## Week 7 — advanced time series analysis in R

This statistical research companion uses the validated Belgian weekly Class E carcass-price series from 16 November 2015 onward. It complements (does not replace) the Week 2 production forecast, existing forecast intervals, or Shiny interface. The purpose is to learn and apply formal time-series methodology to agricultural market data; no claim of causal market effects or universal forecasting superiority is made.

### Research design and methods

- **Development sample:** log prices and first log differences, robust STL decomposition with an approximate 52-week annual period, ACF and PACF through lag 60, ADF and KPSS tests with an intercept and fixed lag/bandwidth sensitivity (4 and 12), and the Zivot–Andrews one-break unit-root test allowing an intercept and trend break (four lagged differences). ADF tests the unit-root null; KPSS tests the level-stationarity null. Do not equate non-rejection with proof. The candidate break date is not a causal explanation.
- **Validation:** 13 expanding-window forecast origins, spaced four weeks apart, with identical 1-, 4-, 8- and 12-week horizons per model. The six predeclared candidates are last value, seasonal naive (52 weeks), the existing production benchmark, ARIMA(1,1,0), ARIMA(0,1,1), and SARIMA(1,1,0)(1,0,0)[52].
- **Test:** a separate later set of 13 origins with all validation target values observable at the first test origin. Models are re-estimated on each available prefix. The model with the lowest **validation MAE** per horizon is selected (ties broken by predeclared model order); its later test errors are reported without reselecting using those outcomes. Compare MAE, RMSE, signed bias and percentage MAE skill relative to last value. Incomplete model scores are unavailable, not computed from a favorable subset. Forecast origins/targets overlap across horizons, so sample sizes are limited and a lower error does not establish statistically significant superiority.
- **Forecast scale:** ARIMA-family models are fit by conditional sum of squares (CSS) on log prices using R's `stats::arima`; exponentiated forecasts are median-scale points, not bias-adjusted means. The models are compared using out-of-sample EUR error, not AIC across transformations or estimators. The seasonal period approximates a year; ISO years may contain 53 weeks.
- **Post-evaluation diagnostics:** full-sample refit, model coefficients, log innovations after a common 53-week initialization burn-in, and adjusted Ljung–Box tests at lag 26. The latest forecasts refit the validation-selected candidates without changing earlier scores. The existing operational point forecast and uncertainty intervals remain unchanged.
- **Independent verification:** Python checks the full dated forecast grid, observed actuals, exact training prefixes, agreement of three benchmarks with the existing Week 2 audit, metric calculation, validation-only model selection, development decomposition and test decisions. R unit tests cover date/units validation, validation-only selection, tie handling, and prefix isolation.

Methods references: [CRAN urca](https://cran.r-project.org/package=urca), [R stats ARIMA documentation](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/arima.html), [ADF](https://search.r-project.org/CRAN/refmans/urca/html/ur.df.html), [KPSS](https://search.r-project.org/CRAN/refmans/urca/html/ur.kpss.html), and [Zivot–Andrews](https://search.r-project.org/CRAN/refmans/urca/html/ur.za.html). R and the package version are recorded in the report and session information. The code requires `urca` 1.3-4; a package update requires explicit re-validation.

### Verified archived results (prices through 7 December 2026)

The frozen sample contains **578 weeks**. The first 458 observations (through 19 August 2024) are used for development diagnostics; selection and testing use later expanding-window origins.

- ADF at 4 and 12 lags did not reject a unit root in log prices; level KPSS rejected stationarity at both bandwidths. ADF rejected the unit-root null for first log differences, and KPSS did not reject level stationarity. Together the results support first differencing under the tested specifications, not proof of an exact data-generating process.
- The one-break Zivot–Andrews test located a potential date of 14 February 2022 (statistic −4.0689 versus 5% critical value −5.0800). It did **not** reject the unit-root null: the candidate cannot be reported as a confirmed break or attributed causally to an event.
- All 624 dated forecasts succeeded. Validation MAE selected the following methods. The reported test scores are later held-out observations; negative skill indicates underperformance compared with last value.

| Horizon | Validation-selected model | Held-out MAE (EUR/100 kg) | Last-value MAE | Skill vs last value |
|---:|---|---:|---:|---:|
| 1 week | ARIMA(1,1,0) | 3.03 | 2.83 | −7.14% |
| 4 weeks | SARIMA(1,1,0)(1,0,0)[52] | 9.23 | 9.72 | +5.09% |
| 8 weeks | Existing production | 14.17 | 15.86 | +10.62% |
| 12 weeks | Existing production | 14.07 | 15.73 | +10.52% |

The more complex models do not improve every horizon. With only 13 origins per phase, these differences are descriptive, not statistically significant performance claims. The existing operational forecasting rule stays unchanged.

![Held-out forecast MAE by horizon; green denotes validation-selected models](docs/ts_forecasts.png)

[Full verified archived report](docs/week7_example.md) | [Complete model scores](docs/week7_accuracy.csv) | [GitHub Actions R research evidence](https://github.com/martinsato/flemish-pig-brief/actions/runs/51637939041) (all CSVs and charts in the downloadable artifact; reproduce using the commands below).

### Reproduce the frozen Belgian example

```bash
python run_pipeline.py --snapshot-date 2026-12-16
Rscript scripts/install_time_series_packages.R
Rscript tests/test_time_series.R
Rscript scripts/time_series_analysis.R
python scripts/check_ts_analysis.py
```

The Python pipeline still produces the original six forecast/data hashes and five profitability hashes; the independent Week 6 EU replay remains separate. For live analysis use `python run_pipeline.py` instead of the archived replay, then the R research and verification commands. The automated weekly refresh runs these stages after the existing independent R checks (the refresh timeout is increased to 25 minutes for computing the research models). The Week 7 PR workflow runs the R study on the frozen Belgian data and uploads all outputs as an Actions artifact.

| Output in `data/clean/` | Purpose |
|---|---|
| `ts_stationarity.csv`, `ts_break_test.csv` | Development-sample ADF, KPSS and one-break unit-root results |
| `ts_decomposition.csv`, `ts_acf_pacf.csv` | STL components and dependence diagnostics |
| `ts_backtest.csv`, `ts_accuracy.csv` | All chronological validation/test predictions, statuses and scores |
| `ts_selected.csv`, `ts_latest.csv` | Validation-selected model per horizon and latest research point forecasts |
| `ts_coefficients.csv`, `ts_innovations.csv`, `ts_residual_diagnostics.csv` | Full-sample ARIMA-family fits and residual checks |
| `ts_analysis.md`, `ts_development.png`, `ts_forecasts.png` | Readable research report and diagnostic comparison charts |
| `ts_session.txt`, `ts_validation.csv` | R environment and independent verification evidence |

All fits and outcomes are data-vintage-specific. Real-time historical revisions are not reconstructed: the expanding-window evaluation uses the **frozen vintage** and avoids model look-ahead, but is not a true archived-vintages backtest. The price series is national, and the companion analysis does not measure farm-level prices, produce trading advice, or establish economic causal relationships. No new predictors are fetched and no Shiny app or public dashboard allowlist changes are made.
