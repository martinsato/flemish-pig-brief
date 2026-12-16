# Flemish Pig Price & Weather Brief

A weekly, automated one-page brief for Flemish pig farmers and advisers. It turns public data on pig prices and feed grain into a clear market signal and an honest price forecast.

**Status:** in progress (December 2026 – January 2027)

- [x] Data download and cleaning
- [x] Price-cost signal
- [x] Forecast, backtest and forecast ranges
- [x] Independent check of the forecast in R
- [ ] 14-day weather outlook and alerts
- [ ] Plain-language brief written by an LLM, with every number checked
- [ ] One-page Power BI dashboard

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

The ranges are based on all past forecast errors since February 2019. They aim to contain the real price 80% of the time.

## Results

The model was tested on the last 156 weeks against a simple rule: "the price stays as it is today". MAE is the average error in EUR per 100 kg.

| Weeks ahead | MAE last value | MAE model | Improvement |
|---|---|---|---|
| 1 | 2.15 | 2.22 | -3% |
| 4 | 7.49 | 6.84 | 9% |
| 8 | 12.72 | 10.46 | 18% |
| 12 | 15.56 | 12.03 | 23% |

A second rule, "the same price as one year ago", did much worse (MAE 24.17).

**Is the improvement consistent?**

| Weeks ahead | Dec 2023 – Dec 2024 | Dec 2024 – Dec 2025 | Dec 2025 – Dec 2026 | Diebold-Mariano t |
|---|---|---|---|---|
| 4 | -5% | 16% | 9% | 1.23 |
| 8 | 30% | 24% | 5% | 1.97 |
| 12 | 35% | 31% | 5% | 2.02 |

At 8 and 12 weeks the model won in all three years, but by only about 5% in the latest one. The evidence is promising, not conclusive.

**How often did the range contain the real price?** (target: 80%)

| Weeks ahead | Last 3 years | Latest year |
|---|---|---|
| 1 | 82% | 79% |
| 4 | 83% | 65% |
| 8 | 85% | 69% |
| 12 | 92% | 83% |

## Independent check in R

The forecast is also checked in R, separately from the Python pipeline. The report rebuilds the regression, compares it with ARIMA and ETS models on the same 156 weeks, and repeats the Diebold-Mariano test with a small-sample correction.

**[Read the R report](data/clean/validation.md)** ([source code](data/clean/validation.Rmd))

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
```

Run the scripts in this order from the main project folder. Results will change as new weekly prices are published.

| Script | What it does |
|---|---|
| `01_pigs.py` | Downloads and cleans pig prices |
| `02_feed.py` | Downloads and cleans feed grain prices |
| `03_signal.py` | Calculates and plots the price-cost signal |
| `04_baseline.py` | Measures the two simple forecasting rules |
| `05_model.py` | Backtests the model against the last value |
| `06_forecast.py` | Makes the forecast and checks its ranges |

To rebuild the R report, open `data/clean/validation.Rmd` in RStudio and click **Knit**. It needs the packages `forecast`, `ggplot2`, `knitr` and `rmarkdown`.

Raw downloads are saved with their date in `data/raw/`. Clean tables are saved in `data/clean/`.

## Tools

- **Python** (pandas, NumPy, Matplotlib): data pipeline, signal and forecast
- **R** (forecast, ggplot2, R Markdown): independent statistical check

Planned: Open-Meteo for weather, an LLM for the written brief and Power BI for the dashboard.
