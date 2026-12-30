# Belgian pig prices, feed-grain purchasing power and forecast reliability

**Flemish Pig Price Brief | Applied agricultural economics and statistical data analysis**

Portfolio research paper · Repository: martinsato/flemish-pig-brief · 24 December 2026

## Abstract

This study develops a reproducible market intelligence system for a Flemish agricultural audience using Belgian national Class E carcass quotations, feed-wheat and feed-barley prices, and a separate European country-price panel. The historical Belgian archive spans 578 weekly observations from November 2015 to December 2026; 533 have a complete matched grain quotation. A purchasing-power ratio measures the quantity of grain represented by the value of one kilogram of carcass, without treating it as farm profitability. A rolling-origin audit evaluates operational forecasts, and an independent R study compares ARIMA-family models and simple benchmarks using distinct validation and later test origins.

In the 7 December 2026 archived observation, the grain ratio was 6.70 versus a historical median of 8.05. Recent operational interval coverage was uneven: the intended 80% ranges covered 65.4% and 69.2% of the latest 52 four- and eight-week targets, respectively. Stationarity diagnostics support first differencing under the tested specifications. In the later research test, the validation-selected one-week ARIMA underperformed the last-value baseline, whereas the four-week SARIMA improved mean absolute error by 5.09%. Neither establishes universal forecast superiority. An illustrative finishing budget and a separately dated EU comparison show how the statistics can inform agricultural interpretation without claiming observed farm profits or causal price transmission.

**Keywords:** agricultural economics; pigmeat; commodity prices; time series; forecasting; R; reproducible research.

## 1. Introduction

Agricultural advisers need to distinguish the price level received for a product from the relative prices of inputs and the uncertainty of future prices. This project addresses three connected questions: how Belgian carcass-price purchasing power changes over time; how well competing forecasting models predict subsequent weekly quotations; and how Belgian prices compare with comparable European national quotations.

The contribution is methodological and practical: validated public-data ingestion, date-matched statistics, explicit forecast evaluation, independently checked computations, and a thematic R Shiny interface. The geographical interpretation is national Belgium, not measurement of individual Flemish farms. The research is a portfolio demonstration, not a peer-reviewed paper, consultancy recommendation or trading system.

<!-- pagebreak -->

## 2. Data and measurement

Public weekly price quotations originate from the European Commission's agricultural market reporting system [1, 2]. The original Belgian and European archives are intentionally kept separate.

| Dataset | Observation period | Units and coverage |
|---|---|---|
| Belgian Class E | 16 Nov 2015 - 7 Dec 2026 | EUR/100 kg carcass; 578 weeks |
| Belgian grain proxy | Same historical calendar | EUR/tonne; 533 matched weeks, 45 unavailable |
| European Class E panel | 2 Sep 2024 - 14 Dec 2026 | EUR/100 kg; 120 calendar weeks; 27 countries plus published EU |

The historical Belgian replay uses the 16 December 2026 archived inputs. The European panel was published on 23 December and retrieved on 24 December 2026. Its latest common Belgium/EU observation is 14 December. These are different vintages; prices are never compared as if the two example reference weeks were identical.

Input validation checks recording dates, duplicate conflicts, series identity, currencies, units and weekly calendars. The grain reference is the simple average of feed wheat and feed barley quoted at Brussels. Both must be observed in the same week; otherwise the purchasing-power ratio remains missing. National carcass prices are not farm-level receipts.

Let P denote EUR/100 kg carcass and G denote the average grain quotation in EUR/tonne. After converting both to EUR/kg, the grain purchasing-power ratio is 10P/G (kg grain per kg carcass). On 7 December, P = 135.99 and G = 202.90, producing 6.70 kg compared with the matched-sample median of 8.05. The ratio is a relative-price indicator, not a complete ration, margin or farm performance measure.

![Observed pig price and matched grain ratio](research_figures/market_history.png)

*Figure 1. Belgian frozen-vintage observations. Missing grain weeks remain gaps in the lower series. Source: validated Commission archive and project calculations.*

<!-- pagebreak -->

## 3. Statistical methodology

### Operational forecasts and uncertainty

The operational rule retains the last observed Class E quotation for the one-week horizon. At 4, 8 and 12 weeks it uses direct horizon-specific regressions of the future price change on recent one- and four-week changes, deviation from a trailing annual mean and seasonal sine/cosine terms. Training labels are used only when their target dates have already occurred at the origin.

The model is reconstructed on expanding historical prefixes. The Week 2 audit evaluates the same 156 target weeks per horizon and a recent 52-week subset. An empirical prediction range uses the expanding 80th percentile of matured absolute forecast errors, added to and subtracted from the point forecast. The score therefore assesses an historical error range, not a guaranteed 80% predictive probability. Alternative calibration windows and a 90% sensitivity remain research comparisons.

### Chronological research design

The separate Week 7 research exercise fits six predeclared methods: last value, 52-week seasonal naive, the existing production rule, ARIMA(1,1,0), ARIMA(0,1,1), and SARIMA(1,1,0)(1,0,0)[52]. ARIMA-family models use conditional sum of squares on log prices; exponentiated forecasts are median-scale points rather than bias-adjusted means [5]. The evaluation follows rolling-origin principles [3].

| Phase | Forecast origin dates | Purpose |
|---|---|---|
| Development | Through 19 Aug 2024 (458 weeks) | ADF, KPSS, STL, ACF/PACF and break diagnostics |
| Validation | 19 Aug 2024 - 21 Jul 2025 | 13 origins, every four weeks; choose by MAE |
| Test | 13 Oct 2025 - 14 Sep 2026 | 13 later origins; assess selected method |
| Refit | Through 7 Dec 2026 | Latest companion point forecast, no reselection |

At each validation and test origin all six methods forecast horizons of 1, 4, 8 and 12 weeks using only the observed prefix. The final validation target is observable at the first test origin. Each horizon selects its method by minimum validation MAE, with deterministic tie handling; the test results are not used to reselect. Failed fits would be reported as missing, not dropped from a favorable score subset. Total predictions: 26 origins x 6 methods x 4 horizons = 624.

The principal metric, mean absolute error (MAE), is the average absolute forecast-minus-actual difference in EUR/100 kg. RMSE weights larger errors more heavily; signed bias distinguishes over- from underprediction. MAE skill = 100 x (1 - model MAE / last-value MAE). Negative skill means underperformance. The two evaluation exercises use different target/origin grids, so their scores should not be pooled.

### Additional analysis

On the initial development prefix, ADF tests the unit-root null and KPSS tests level stationarity; both are applied to log levels and first log differences at lags/bandwidths 4 and 12. The Zivot-Andrews test permits one possible intercept/trend break [4]. Robust STL uses a 52-week seasonal approximation. Full-sample residuals receive adjusted Ljung-Box checks at lag 26, after excluding initialization observations. Farm sensitivity and EU comparisons are descriptive companions, not additional forecast predictors.

<!-- pagebreak -->

## 4. Results: operational point and interval reliability

The archived three-year audit ends on 7 December 2026. In the latest 52 target weeks, the operational rule at 4, 8 and 12 weeks reduced MAE relative to a last-value benchmark. The one-week production rule is itself the last-value benchmark. The magnitude of improvement at longer horizons is modest in this recent subset.

| Horizon | Last value MAE | Production MAE | Skill (%) | 80%-range coverage (52w) |
|---|---:|---:|---:|---:|
| 1 week | 2.72 | 2.72 | 0.0 | 78.8% |
| 4 weeks | 9.55 | 8.72 | 8.7 | 65.4% |
| 8 weeks | 15.39 | 14.65 | 4.8 | 69.2% |
| 12 weeks | 16.97 | 16.08 | 5.2 | 82.7% |

*Table 1. Source: frozen Week 2 audit. MAE in EUR/100 kg; coverage is the observed share of actuals inside the nominal 80% empirical price range.*

![Historical coverage of nominal 80 percent forecast ranges](research_figures/interval_coverage.png)

*Figure 2. Recent 52-week coverage falls below the nominal target at four and eight weeks. The dashed line marks 80%; longer historical coverage does not guarantee future calibration.*

A wider exploratory 90% calibration increased recent coverage to 88.5% at four weeks and 86.5% at eight weeks but widened the ranges. The study retains the original rule and communicates the undercoverage instead of selecting the most flattering interval. In the frozen 7 December example, the 12-week point is EUR 145.04/100 kg with historical-error endpoints 119.49 to 170.59 for 1 March 2027. These are archived projections, not observed future prices or current predictions in a subsequently refreshed run.

The audit is based on a fixed revised-data vintage. It respects chronology inside the archive but cannot reconstruct publication lags and subsequent revisions at every historical origin. Multi-week forecast errors overlap.

<!-- pagebreak -->

## 5. Results: advanced R time-series research

### Stationarity and potential break

ADF fails to reject the unit-root null for log levels at both tested lags; level KPSS rejects stationarity. For first log differences, ADF rejects the unit-root null and KPSS does not reject level stationarity. At the four-lag/bandwidth specification, the decisions are:

| Transformation | ADF statistic (5% = -2.8700) | KPSS statistic (5% = 0.4630) |
|---|---:|---:|
| Log levels | -1.8050 | 3.9773 |
| First log differences | -9.0394 | 0.0519 |

The twelve-lag/bandwidth specification gives the same qualitative decisions. Together they support first differencing under the tested assumptions, not proof of an exact data-generating process. The Zivot-Andrews candidate date is 14 February 2022: statistic -4.0689 versus 5% critical value -5.0800. The unit-root null is not rejected; the date cannot be asserted as a confirmed break or attributed causally to an event.

### Held-out forecasting performance

All 624 forecasts completed. The models chosen on validation and their later test scores were:

| Horizon | Validation-selected model | Test MAE | Last-value MAE | Skill (%) |
|---|---|---:|---:|---:|
| 1 week | ARIMA(1,1,0) | 3.03 | 2.83 | -7.14 |
| 4 weeks | SARIMA(1,1,0)(1,0,0)[52] | 9.23 | 9.72 | 5.09 |
| 8 weeks | Existing production | 14.17 | 15.86 | 10.62 |
| 12 weeks | Existing production | 14.07 | 15.73 | 10.52 |

![Later test MAE relative to the last-value rule](research_figures/heldout_mae.png)

*Figure 3. Held-out research evaluation, 13 origins per horizon. Lower MAE is better. Validation-selected ARIMA does not improve the one-week result. These are descriptive differences rather than statistical superiority claims.*

Ljung-Box diagnostics on the refitted log innovations give p-values 0.1116 (ARIMA 110), 0.00009524 (ARIMA 011) and 0.07526 (SARIMA candidate) at lag 26. The ARIMA 011 residual result is evidence of remaining autocorrelation under this diagnostic; non-rejection for the others is not proof of white noise. The production forecasts and published intervals remain unchanged.

<!-- pagebreak -->

## 6. Agricultural and European market interpretation

### Illustrative purchased-piglet finishing budget

The reference is the matched Belgian week of 7 December 2026. Analyst-selected defaults assume 25 kg placement, 120 kg sale live weight, 78% carcass yield, 2.8 feed conversion, 2.5% mortality, EUR 55 piglet cost, EUR 80/tonne feed uplift, EUR 20 other variable cost and EUR 15 overhead per placement. No farm survey or private farm accounting information underlies these values. The simulation charges full feed and other costs to every placement, including losses.

| Modeled quantity | EUR per pig placed (unless noted) |
|---|---:|
| Expected sale revenue | 124.10 |
| Total variable cost | 150.25 |
| Contribution over variable cost | -26.15 |
| Assumed allocated overhead | 15.00 |
| Margin after assumed overhead | -41.15 |
| Contribution break-even carcass price (EUR/100 kg) | 164.64 |
| Break-even including modeled overhead (EUR/100 kg) | 181.08 |

The model estimates 91.26 marketed carcass kilograms per placement. Break-even divides modeled costs by that quantity and multiplies by 100. The alternative pig-price, grain-price and feed-conversion shocks and a seeded scenario simulation illustrate mechanical sensitivity to assumptions. Independent triangular draws are assumed, not estimated from market variation; resulting percentiles are conditional scenarios, not actual probabilities of loss. Real rations, mortality timing and contract costs would require farm-specific data.

### Comparative European market statistics

The separate 24 December archive contains 120 weekly periods; the reference week is 14 December 2026. Among the 27 member states, 17 provide a quote that week; ten are unavailable.

| Market | EUR/100 kg carcass |
|---|---:|
| Belgium | 136.31 |
| Spain | 138.24 |
| EU (published aggregate) | 139.26 |
| Germany | 141.57 |
| France | 156.00 |
| Denmark, Netherlands, Poland | Not reported at reference week |

The Belgian figure is EUR 2.95 below the published EU figure (-2.12%). The EU series is taken directly from the official workbook rather than calculated as an unweighted mean. Correlation between Belgian and German consecutive weekly log changes is 0.65 over 119 matched changes; it is an association, not evidence that one market drives another. Cross-sectional price differences alone do not measure costs, productivity or competitiveness. Country-level missing observations are not backfilled.

<!-- pagebreak -->

## 7. Discussion, implications and limitations

### What the evidence supports

The historical relative-price ratio is useful as a simple market signal, but a feed-grain average is not the price of purchased compound feed. The Week 2 audit highlights why point accuracy and range coverage should be reported together: a model can improve mean error while its historical interval undercovers recent observations. The Week 7 test illustrates why one should not automatically substitute a complex ARIMA-family method for a simple benchmark. Validation-selected one-week ARIMA underperformed last value; the selected four-week seasonal model improved against last value; the longer-horizon choices remained the existing production method.

These findings are conditional on archived examples. The Week 7 test has 13 origins per horizon and longer views overlap. No formal claim of statistically significant superiority is made. Neither ADF/KPSS nor the break test identifies a causal economic mechanism. The European panel is a rolling window with reporting gaps, and a price gap is not a competitiveness index. In future, genuinely archived real-time vintages, longer matched country histories, farm-level accounting data and carefully identified multivariate econometric designs could support stronger analyses.

### From research to an application

The project uses Python for download, validation, calculation and publication; R for independent reconstruction and advanced time-series diagnostics; and R Shiny for interactive market exploration. The regional 14-day weather view uses Open-Meteo forecasts [6] for illustrative planning locations. It is separate from the statistical price models and does not imply a weather-price effect. Expired or missing forecasts are hidden. Automated tests cover reproducible snapshots, calculation validation, browser behavior and independently checked weather input. The public export is opt-in; passing tests do not mean a public deployment is configured or available.

### Reproducibility and transparency

The raw historical inputs and a later EU normalized snapshot are versioned separately, with checksums. The replay verifies fixed output hashes, and independent R/Python checks compare calculations beyond aggregate summaries. The Week 7 report, actual score tables, diagnostic figures and R session details are preserved in the repository. Refreshed results are published as dated workflow artifacts rather than silently replacing the archival research paper.

### 8. Conclusion

This project demonstrates how agricultural economics and statistical data analysis can be combined in a transparent market-monitoring workflow. Appropriate unit conversions, aligned observation dates, benchmark comparisons and honest uncertainty communication are as important as model complexity. The archive offers a reproducible demonstration for a Flemish audience, while explicitly separating national quotations, illustrative farm economics, descriptive European comparisons, and forecasts. Its principal value is a documented and auditable analytical process, not a claim to predict every market movement.

<!-- pagebreak -->

## References and reproducible research record

[1] European Commission, DG Agriculture and Rural Development. [Meat Market Observatory: pigmeat statistics](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/meat/pigmeat-statistics_en). Official weekly pig and national Class E price reporting. Belgian archive: 16 December 2026; separate European workbook published 23 December and retrieved 24 December 2026.

[2] European Commission, DG Agriculture and Rural Development. [Crops Market Observatory: cereals statistics](https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/crops/cereals-statistics_en). Feed-wheat and feed-barley quotations; frozen Belgian grain input archived 16 December 2026.

[3] Hyndman, R. J., and Athanasopoulos, G. (2021). [Forecasting: Principles and Practice, 3rd ed.](https://otexts.com/fpp3/). OTexts. Rolling-origin time-series cross-validation and forecast accuracy.

[4] Pfaff, B. et al. [urca: Unit Root and Cointegration Tests for Time Series Data, version 1.3-4](https://cran.r-project.org/package=urca). Documentation for ADF, KPSS and Zivot-Andrews tests, including their assumptions and critical values.

[5] R Core Team. [R stats: ARIMA Modelling of Time Series](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/arima.html). Model specifications, seasonal terms and conditional-sum-of-squares fitting. Research execution recorded R 4.6.2 and urca 1.3-4.

[6] Open-Meteo. [Weather Forecast API documentation](https://open-meteo.com/en/docs). Regional weather forecasts only; not a predictor in the price analysis. Data attribution: Open-Meteo, CC BY 4.0, subject to API usage terms.

### Research outputs

| Record | Repository location |
|---|---|
| Frozen-vintage data, code and checks | [GitHub repository](https://github.com/martinsato/flemish-pig-brief) |
| Point forecast and interval audit | [Week 2 archived report](https://github.com/martinsato/flemish-pig-brief/blob/main/docs/week2_example.md) |
| Assumption-based finishing analysis | [Week 5 archived report](https://github.com/martinsato/flemish-pig-brief/blob/main/docs/week5_example.md) |
| European comparison | [Week 6 archived report](https://github.com/martinsato/flemish-pig-brief/blob/main/docs/week6_example.md) |
| Time series results and session details | [Week 7 archived report](https://github.com/martinsato/flemish-pig-brief/blob/main/docs/week7_example.md) |
| Verified computation in CI | [R and Python research workflow](https://github.com/martinsato/flemish-pig-brief/actions/runs/51638782897) |
| Full replay and publication | [Reproducibility guide](https://github.com/martinsato/flemish-pig-brief/blob/main/docs/REPRODUCIBILITY.md) |

Suggested citation: *Flemish Pig Price Brief* (2026). Belgian pig prices, feed-grain purchasing power and forecast reliability. Reproducible portfolio research study, martinsato/flemish-pig-brief.

This report is a dated, portfolio-level research synthesis. It is not a current market brief; newer observations should be analyzed with the refreshed pipeline and their own data provenance.
