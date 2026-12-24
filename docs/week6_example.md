# European pig market comparison

**Descriptive agricultural price analysis — not a competitiveness ranking or forecast.**

Commission workbook published **2026-12-23**, retrieved 2026-12-24.
Reported calendar: 2024-09-02 to 2026-12-14 (120 weeks).
Common reference: **2026-12-14** (latest week with both Belgium and the official EU aggregate).
Class E prices in EUR/100 kg carcass; national quotations, not farm-specific receipts.

## Belgium relative to Europe

- Belgium: €136.31/100 kg; published EU series: €139.26/100 kg.
- Belgium minus EU: -2.95 EUR/100 kg (-2.12% relative to EU).
- Belgium ranks 2 from lowest price among 17 of 27 member states reporting that week (ties share the lower rank).
- 10 member-state quotations are unavailable for this reference week. Missing values are not zero and are not carried forward.

## Selected market comparison

| Market | Price (EUR/100 kg) | 4-week change | 52-week change | Spread vs EU (EUR/100 kg) | SD of weekly log changes, last 52 weeks |
|---|---:|---:|---:|---:|---:|
| Belgium | 136.31 | +2.43% | -9.10% | -2.95 | 2.74% (n=52) |
| Germany | 141.57 | -0.12% | -16.78% | +2.31 | 2.26% (n=52) |
| Netherlands | — | — | — | — | 2.76% (n=51) |
| France | 156.00 | +0.00% | -5.45% | +16.74 | 1.81% (n=50) |
| Denmark | — | — | — | — | 3.65% (n=51) |
| Spain | 138.24 | -4.33% | +2.85% | -1.02 | 2.08% (n=52) |
| Poland | — | — | — | — | 3.22% (n=51) |
| EU (published) | 139.26 | -0.65% | -12.07% | +0.00 | 1.55% (n=52) |

## Co-movement with Belgium

Pairwise Pearson correlations of exact consecutive weekly log-price changes over the available panel up to the reference date. At least 26 paired changes and nonzero variation are required. Dates with either change missing are excluded.

| Market | Matched weekly changes | Correlation |
|---|---:|---:|
| Germany | 119 | 0.65 |
| Netherlands | 118 | 0.61 |
| France | 117 | 0.32 |
| Denmark | 118 | 0.20 |
| Spain | 119 | 0.32 |
| Poland | 118 | 0.62 |
| EU (published) | 119 | 0.79 |

![European price trends and relative prices](eu_market_comparison.png)

## Method and interpretation

- The source Class E sheet provides national and published EU aggregate quotations. The EU series is taken directly from the Commission; it is not our arithmetic average of the countries.
- All 27 member states are retained in the downloadable tables; EL is the Commission's code for Greece. Selected markets are shown for readability, not as a ranked list of producers.
- The latest matched BE/EU week anchors every current quote. No older price is substituted for a missing quotation; the country table includes its last observed week and calendar coverage.
- Four- and 52-week changes are simple percentage changes versus the exact earlier calendar week; if either quote is unavailable the result is missing.
- Weekly variability is the sample standard deviation of 100 × log(P[t]/P[t−1]) over the last 52 calendar change dates, requiring at least 39 observed changes; it is not annualized.
- Pearson correlation uses matched weekly log changes over the report window. These associations do not establish price transmission, causality or statistical significance; shared shocks, serial dependence and overlapping EU composition matter.
- The published workbook is a rolling window, not a complete long-run historical panel. It can contain revisions. This report does not reconstruct missing/confidential quotations or treat national price spreads as measures of costs, profitability, or competitiveness.
- A peer is compared only on the same quoted Class E unit. Differences in marketing contracts, production structure, quality and reporting coverage can affect comparisons.

Source: [European Commission Meat Market Observatory workbook](https://agriculture.ec.europa.eu/document/download/8ecf65ae-208f-4630-8958-05bf13f09575_en?filename=pig-weekly-prices-eu_en.xlsx).
