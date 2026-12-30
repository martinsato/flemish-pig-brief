# Data and analytical output dictionary

[Portfolio overview](../README.md) · [Reproduction guide](REPRODUCIBILITY.md)

## Provenance and vintage

| Dataset | Stored input | Reference |
|---|---|---|
| Belgian pig prices | `data/raw/pigs_2026-12-16.json` | Historical Commission API archive, 16 Dec 2026; Class E week of 7 Dec latest in replay |
| Belgian feed grain | `data/raw/cereals_2026-12-16.json` | Same archive date; Brussels feed wheat and barley, match weekly dates only |
| European country prices | `data/raw/eu_class_e_2026-12-24.csv` and matching provenance JSON | Commission workbook published 23 Dec, retrieved 24 Dec 2026; reference week 14 Dec |
| Live workbook refresh | Dated workbook, normalized JSON, source-specific provenance JSON in `data/raw/` | Commission URLs, retrieval date, coverage and source hashes; not the historical paper vintage |
| Weather | Generated `data/clean/weather_forecast.csv` | Open-Meteo forecast for three representative locations; fresh forecasts only, separate from price model |

All price observations are EUR; `week_start`/reference dates use the Monday of an observation week. Missing numerical cells are unavailable, never zero or backfilled. The frozen European panel covers a shorter market window than the Belgian historical archive and is not appended to that archive for the paper.

## Core market data (`data/clean/`)

| File | Fields and meaning |
|---|---|
| `pig_prices.csv` | `week_start`, `pigClass`, `price_eur`, `unit`; national Class E quotation, EUR/100 kg carcass |
| `feed_prices.csv` | `week_start`, `Feed barley`, `Feed wheat`; EUR/tonne |
| `signal.csv` | `pig_eur_100kg`, individual grain quotes, `grain_eur_t` (50/50 average only when both exist), `signal` = 10 × pig price / grain price, kg grain per kg carcass |
| `forecast.csv` | Target `week_start`, horizon in weeks, `forecast`, `low`, `high` in EUR/100 kg; historical empirical coverage in % |
| `weekly_summary.md` | Source-checked plain-language market communication |

## Forecast evaluation

| File | Fields and meaning |
|---|---|
| `forecast_audit_rows.csv` | Origin/target, horizon, actual and six point estimates (EUR/100 kg); number of matured errors and candidate empirical half-widths |
| `forecast_accuracy.csv` | Horizon, target-period label, model, observation count, MAE/RMSE/signed bias (EUR/100 kg), skill (%) relative to last value |
| `forecast_interval_diagnostics.csv` | Horizon, period, calibration, n, nominal target/observed inside and outside fractions in %, mean full interval width and interval score |
| `forecast_backtest.csv` | Operational regression and last-value MAE, gain (%), range coverage (%) and half-widths in EUR/100 kg |
| `market_risk_scenarios.csv` | Mechanical changes to pig/grain prices and relative purchasing power, not farm profits |

In both evaluations, positive skill = 100 × (1 − model MAE / last-value MAE). A negative value means worse than last value. The operational target grid and the later R research origin grid differ; do not combine their scores.

## Agricultural budget

The scenario assumptions are in [config/finishing_assumptions.json](../config/finishing_assumptions.json) and are not measurements. All monetary values in the output labeled `eur_per_placement` are per purchased pig placed, not per pig sold. Feed proxy is EUR/tonne (grain average plus assumed uplift); marketed carcass kilograms account for assumed yield and mortality.

| File | Details |
|---|---|
| `farm_profitability.csv` | Reference week, price, feed and marketed weight, revenue, feed/piglet/other costs, contribution, overhead, modeled margin and break-even carcass price (EUR/100 kg) |
| `farm_sensitivity.csv` | Pig/grain price shocks (%) and corresponding contribution and modeled margin |
| `farm_stress_scenarios.csv` | Named scenarios with price and conversion shocks and recalculated budget components |
| `farm_risk_simulation.csv` | Conditional simulation draws, seed, mean, percentiles and fraction below zero; not externally validated probabilities |

## European market statistics

| File | Details |
|---|---|
| `eu_class_e_prices.csv` | Weekly national Class E quotes, 27 member state columns and official published `EU`; EUR/100 kg |
| `eu_market_statistics.csv` | Common reference week, last observation, reported/calendar weeks, coverage fraction, 4/52-week changes (%), latest 52-week log-change SD (%), spread to EU (EUR/100 kg and %) |
| `eu_belgium_spread.csv` | Same-week Belgian/EU quote, absolute and percentage difference |
| `eu_market_correlations.csv` | Pairwise matched consecutive weekly log changes, Pearson correlation and sample count; association only |

## Advanced time series outputs

| File pattern | Details |
|---|---|
| `ts_stationarity.csv`, `ts_break_test.csv` | Development prefix, transformation/test/lag, statistic, critical value and rejection decision; candidate break date is not a confirmed break |
| `ts_decomposition.csv`, `ts_acf_pacf.csv` | Development log-price decomposition and serial-dependence diagnostics |
| `ts_backtest.csv`, `ts_validation.csv`, `ts_accuracy.csv`, `ts_selected.csv` | Chronological forecasts and scores, validation selection and later test results; forecast errors in EUR/100 kg |
| `ts_coefficients.csv`, `ts_innovations.csv`, `ts_residual_diagnostics.csv` | Refitted model parameters, log innovations and adjusted Ljung–Box checks |
| `ts_latest.csv` | Research-only refit point forecasts, not production intervals |
| `ts_analysis.md`, `ts_session.txt`, `ts_*.png` | Readable research results, platform/package record, diagnostics and forecast figures |

Most research outputs are generated; key dated tables, reports and figures are preserved in [docs](.). The [portfolio metric manifest](portfolio_metrics.json) connects the frozen results to the paper. See [technical notes](../TECHNICAL_NOTES.md) and source code for exact model equations, validation rules and detailed field definitions.

## Weather

The weather artifact contains location, target date, fetch timestamp, temperature min/max (°C), daily precipitation (mm), maximum wind gust (km/h) and source metadata. It describes representative locations (Roeselare, Ghent and Turnhout), not farm-site conditions. The 42-row grid and expiration are independently validated. Weather is not used as a model covariate and is absent from the archived research.
