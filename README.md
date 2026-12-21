# Flemish Pig Price & Weather Brief

A weekly, automated one-page brief for Flemish pig farmers and advisers. It turns public data on pig prices and feed grain into a clear market signal and an honest price forecast.

**Status:** in progress (December 2026 – January 2027)

- [x] Data download and cleaning
- [x] Price-cost signal
- [x] Forecast, backtest and forecast ranges
- [ ] Independent check of the forecast in R
- [x] 14-day weather outlook and alerts
- [x] Plain-language weekly summary with source-checked figures and optional LLM wording
- [x] Interactive R Shiny dashboard

## The problem

Feed is the biggest cost on a pig farm, so the pig price alone does not show how much pressure a farmer is under. This project answers three questions each week:

1. Is the pig price high or low compared with the cost of feed grain?
2. Where could the pig price go over the next 4 to 12 weeks?
3. How certain is that forecast?

## Main findings (data up to the week of 7 December 2026)

- **Farmers are under some pressure.** One kilo of pig meat buys about 6.7 kg of grain, compared with a median of 8.05 kg since November 2015.
- **Grain caused the latest drop.** In the week of 30 November, grain rose from €191.90 to €202.90 per tonne, while the pig price hardly moved.
- **The squeeze of 2022 started before the war in Ukraine.** The signal was already 3.67 in November 2021. It reached its lowest value, 3.44, in the week of 28 February 2022.
- **The forecast leans towards a modest rise, with a wide range.** The model gives €145 per 100 kg for early March 2027, with a range of €119 to €171. A fall is also possible.

![Price-cost signal](signal.png)

## Data

Source: European Commission, Agri-food Data Portal (weekly prices for Belgium, read through its public API).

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

## Weather outlook and alerts

`07_weather.py` downloads a 14-day daily forecast from the [Open-Meteo forecast API](https://open-meteo.com/en/docs). It uses Ghent (51.05 N, 3.72 E) as a named reference point; this is not a forecast for all of Flanders. The outlook contains daily minimum and maximum temperature, precipitation total, and maximum 10 m wind speed.

The script flags days meeting any of these simple, visible thresholds:

| Measure | Informational threshold |
|---|---|
| Daily minimum temperature | At or below 0 C |
| Daily precipitation total | At or above 20 mm |
| Maximum 10 m wind speed | At or above 60 km/h |

These are screening thresholds, not official severe-weather warnings. Alerts are informational only and are not veterinary or operational advice. Weather is not used by the pig-price model, and the brief does not infer a weather effect on pig prices.

The script prints the compact outlook and writes `data/clean/weather_outlook.csv`; the fetched API response is archived in `data/raw/weather_YYYY-MM-DD.json`. Missing measurements are shown as unavailable and marked in the day's data status; if an alert-relevant measurement is missing, the alert assessment is explicitly incomplete. The script does not use a previous forecast as a fallback. It reports network/API errors and rejects incomplete date coverage or a response whose current-time timestamp differs from fetch time by more than six hours. Forecasts can change and are uncertain, especially toward the end of the 14-day period.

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

## Independent check in R

The R report adds descriptive summaries and plots of the pig and grain prices, missing weeks, the price-grain signal, and horizon-level backtest accuracy and coverage. It also checks the forecast independently: it rebuilds the regression, compares it with ARIMA and ETS models on the same 156 weeks, and repeats the Diebold-Mariano test with a small-sample correction.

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
pip install numpy pandas requests matplotlib
python 01_pigs.py
python 02_feed.py
python 03_signal.py
python 04_baseline.py
python 05_model.py
python 06_forecast.py
python 08_summary.py
python 07_weather.py
```

Run the scripts in this order from the main project folder. Results will change as new weekly prices are published.

| Script | What it does |
|---|---|
| `01_pigs.py` | Downloads and cleans pig prices |
| `02_feed.py` | Downloads and cleans feed grain prices |
| `03_signal.py` | Calculates and plots the price-cost signal |
| `04_baseline.py` | Measures the two simple forecasting rules |
| `05_model.py` | Backtests the model against the last value |
| `06_forecast.py` | Makes the forecast and writes horizon-specific backtest metrics |
| `07_weather.py` | Downloads, validates and reports the 14-day Ghent weather outlook and threshold alerts |
| `08_summary.py` | Writes `data/clean/weekly_summary.md` from the cleaned signal and forecast data |

The summary needs `signal.csv` and `forecast.csv`; it does not depend on the weather script. It works without an LLM and uses a deterministic plain-language lead by default. To enable optional wording from an OpenAI-compatible chat-completions service, set `SUMMARY_API_URL` to the full chat-completions endpoint (HTTPS except for loopback) and `SUMMARY_MODEL` to the model name. Set `SUMMARY_API_KEY` in the environment when the service requires one; do not put credentials in the repository. The model receives only categorical signal/forecast descriptions, and its text is rejected if it contains numbers or date tokens. When enabled, the generated lead is labelled; every figure and date in the saved summary is formatted from validated rows in `signal.csv` and `forecast.csv`. If an enabled service fails or returns invalid text, the script exits with an error and does not write a replacement summary.

The summary does not read or report weather data; it uses only the price-cost signal and forecast.

Run the weather parser and alert tests without calling the live API:

```bash
python -m unittest discover -s tests
```

To rebuild the R report, open `data/clean/validation.Rmd` in RStudio and click **Knit**. It needs the packages `forecast`, `ggplot2`, `knitr` and `rmarkdown`.

Raw downloads are saved with their date in `data/raw/`. Clean tables, including `forecast.csv`, `forecast_backtest.csv` and `weekly_summary.md`, are saved in `data/clean/`.

## Interactive Shiny dashboard

From the repository root, install the dashboard's R packages once and launch it:

```r
install.packages(c("shiny", "bslib", "plotly"))
shiny::runApp(".")
```

The sidebar lets you choose a single price series, filter historical dates, and select forecast horizons. The dashboard shows an interactive price chart, the price-grain signal against its full-history median, forecast points with their historical-error ranges, and the weather outlook and threshold flags when available. Pig and feed prices use separate units, so the app plots one series at a time rather than implying they share a scale.

The app reads the cleaned CSV outputs from `data/clean/`. Run the data pipeline above to rebuild the required pig-price, feed-price, signal and forecast files before launching it. `weather_outlook.csv` is optional: when absent, the app explains that no weather outlook is available and gives the command to create one; it does not reuse an older forecast. To fetch a new 14-day Ghent outlook, run `python 07_weather.py` from the repository root, then restart the app.

The price series and forecast are Belgian data, not Flanders-only figures. Pig prices are EUR per 100 kg; feed wheat and barley are EUR per tonne; the price-grain signal is kg of grain per kg of pig meat. Forecast low/high values are 80th-percentile historical-error ranges, not guarantees, and recent backtest coverage is shown as context. Weather is an independent forecast for Ghent, not all of Flanders, and is not used by or presented as a cause of price changes. Threshold flags are informational screening only, not official severe-weather warnings or operational advice.

Run the dashboard data-loader tests with base R (no Shiny packages required):

```bash
Rscript tests/test_dashboard_data.R
```

## Tools

- **Python** (pandas, NumPy, Matplotlib): data pipeline, signal and forecast
- **R** (Shiny, bslib, Plotly): interactive dashboard; forecast, ggplot2 and R Markdown for the independent statistical check
- **Open-Meteo**: public daily weather forecasts for the Ghent reference point

The optional LLM can provide wording for the written brief; the dashboard runs locally with R Shiny.
