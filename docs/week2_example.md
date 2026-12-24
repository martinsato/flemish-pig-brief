> Reproducible example from the frozen 2026-12-16 input snapshot (latest observation: 2026-12-07). The scheduled workflow generates a fresh companion report from the current official Commission workbooks.

# Forecast reliability and market risk

**Latest Class E observation:** 2026-12-07 — EUR 135.99/100 kg, Belgium.
**Latest complete pig/feed week:** 2026-12-07 — 6.70 kg grain per kg pig meat (historical median 8.05).

This companion brief evaluates the published forecast rule: last price at one week, direct regression at 4, 8 and 12 weeks. Challengers are diagnostic only.

## 1. How reliable are the point forecasts?

Mean absolute error (MAE, EUR/100 kg); smaller is better. The same 156 target weeks are used for each horizon and model; the latest 52 are a subset.

| Horizon (weeks) | Published MAE (156w) | Last price MAE (52w) | Published MAE (52w) | Skill vs last price (52w) | Published bias (52w) | Lowest recent MAE (descriptive) | Its MAE |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2.15 | 2.72 | 2.72 | +0.0% | +0.31 | AR(1) on price changes | 2.67 |
| 4 | 6.84 | 9.55 | 8.72 | +8.7% | +1.24 | Direct regression | 8.72 |
| 8 | 10.46 | 15.39 | 14.65 | +4.8% | +2.91 | Direct regression | 14.65 |
| 12 | 12.03 | 16.97 | 16.08 | +5.2% | +4.66 | Direct regression | 16.08 |

Positive skill means smaller MAE than last price; negative skill means worse. Positive bias means prices were overpredicted.

### Alternative models: latest 52 weeks

| Weeks | Last price | Same week last year | Random walk + drift | AR(1) on price changes | Direct regression |
| --- | --- | --- | --- | --- | --- |
| 1 | 2.72 | 33.76 | 2.73 | 2.67 | 2.74 |
| 4 | 9.55 | 33.76 | 9.66 | 8.99 | 8.72 |
| 8 | 15.39 | 33.76 | 15.66 | 15.35 | 14.65 |
| 12 | 16.97 | 33.76 | 17.34 | 17.65 | 16.08 |

The lowest recent MAE is a retrospective comparison, not a recommendation to switch. The production rule was selected using historical evidence, so these results are not an untouched prospective validation.

## 2. Are the model ranges wide enough?

The default range uses the expanding 80th percentile of matured absolute errors. Coverage is the observed fraction of targets inside it; the interval score penalizes both wide bands and misses (lower is better for the same nominal level).

| Weeks | 80% range, 156w | 80% range, 52w | Miss below (52w) | Miss above (52w) | Mean width, EUR (52w) | Interval score (52w) | 90% sensitivity coverage (52w) | 90% mean width, EUR (52w) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 82.1% | 78.8% | 9.6% | 11.5% | 9.46 | 15.75 | 88.5% | 14.39 |
| 4 | 82.7% | 65.4% | 21.2% | 13.5% | 26.47 | 39.79 | 88.5% | 35.05 |
| 8 | 85.3% | 69.2% | 21.2% | 9.6% | 37.31 | 57.44 | 86.5% | 51.63 |
| 12 | 92.3% | 82.7% | 15.4% | 1.9% | 51.10 | 60.85 | 96.2% | 68.39 |

- **1 week:** recent default coverage was 78.8% versus the 80% target. The exploratory 90% range covered 88.5%, but averaged EUR 4.92/100 kg wider.
- **4 weeks:** recent default coverage was 65.4% versus the 80% target. The exploratory 90% range covered 88.5%, but averaged EUR 8.58/100 kg wider.
- **8 weeks:** recent default coverage was 69.2% versus the 80% target. The exploratory 90% range covered 86.5%, but averaged EUR 14.32/100 kg wider.

The 90% sensitivity and shorter calibration windows are exploratory; the production intervals are unchanged. Historical coverage is not a probability guarantee; forecast errors overlap, particularly at longer horizons.

![Forecast accuracy and calibration](forecast_reliability.png)

## 3. What could a price shock mean for the grain purchasing ratio?

These scenarios start from the same complete observation week (2026-12-07): pig price EUR 135.99/100 kg, 50/50 grain mix EUR 202.90/tonne.

| Illustrative scenario | Pig change | Grain change | Pig EUR/100 kg | Grain EUR/t | Kg grain/kg pig | Change vs observed |
| --- | --- | --- | --- | --- | --- | --- |
| Observed reference | +0% | +0% | 135.99 | 202.90 | 6.70 | +0.0% |
| Pig price falls 10% | -10% | +0% | 122.39 | 202.90 | 6.03 | -10.0% |
| Grain price rises 10% | +0% | +10% | 135.99 | 223.19 | 6.09 | -9.1% |
| Both adverse conditions | -10% | +10% | 122.39 | 223.19 | 5.48 | -18.2% |
| Both favorable conditions | +10% | -10% | 149.59 | 182.61 | 8.19 | +22.2% |

A simultaneous 10% drop in pig price and 10% increase in grain price would lower grain purchasing power to 5.48 kg per kg pig (-18.2%). These are fixed illustrative shocks, not forecasts, estimated probabilities, actual farm margins or a feed formulation.

## Method and limitations

- Evaluation targets: 2023-12-18 to 2026-12-07; recent subset: 2025-12-15 to 2026-12-07.
- For horizon h, forecast origin = target week minus h weeks; training labels and interval-calibration errors have targets no later than their respective origin.
- Seasonal naive uses the target's price 52 weeks earlier; classical drift uses the historical average change; AR(1) fits an intercept and lagged change by conditional least squares and recursively projects changes. No challenger is tuned or promoted.
- This is a retrospective, revised-data rolling-origin evaluation, not a real-time data-vintage test. Reporting delays and prior revisions are not reconstructed.
- Base-R independent verification in GitHub Actions compares each audit row with an independently rebuilt forecast and interval width, and also checks the latest published forecast. See the accompanying R validation CSV in the completed artifact.
- The grain purchasing ratio omits other feed inputs, energy, labor, yields and other expenses; prices are national Belgian market observations, not Flanders-only farm receipts. Missing grain weeks are not filled.

Machine-readable outputs: forecast_audit_rows.csv, forecast_accuracy.csv, forecast_interval_diagnostics.csv, market_risk_scenarios.csv. The standard weekly summary and production forecast are unchanged.
