# Illustrative pig-finishing economics

**Scenario analysis, NOT measured farm profit or a price forecast.**

Market reference week: **2026-12-07** (latest matched Class E, wheat and barley).
Latest Class E week in the input: 2026-12-07.
Market inputs are Belgian national quotations, not farm-specific receipts or ration prices.
Class E: €135.99/100 kg carcass; 50/50 grain proxy: €202.90/t.

## Baseline budget per pig placed

| Item | Amount |
|---|---:|
| Expected marketed carcass weight (survival-adjusted) | 91.26 kg |
| Feed consumed (full ration charged to each placement) | 266.00 kg |
| Formulated-feed price proxy | €282.90/t |
| Expected sale revenue | €124.10 |
| Feed cost | €75.25 |
| Purchased piglet | €55.00 |
| Other variable costs | €20.00 |
| Total variable costs | €150.25 |
| **Contribution over variable costs** | **€-26.15** |
| Assumed allocated overhead | €15.00 |
| Modeled total cost | €165.25 |
| **Margin after assumed overhead** | **€-41.15** |
| Contribution break-even carcass price | €164.64/100 kg |
| Break-even including assumed overhead | €181.08/100 kg |

## Deterministic stress tests

Percentage shocks apply to Class E, the grain component of feed, and feed conversion relative to the baseline. The feed uplift stays fixed.

| Scenario | Pig price | Grain price | FCR | Contribution / placement | Margin after overhead / placement |
|---|---:|---:|---:|---:|---:|
| base | +0% | +0% | +0% | €-26.15 | €-41.15 |
| pig price down 10pct | -10% | +0% | +0% | €-38.56 | €-53.56 |
| grain price up 10pct | +0% | +10% | +0% | €-31.54 | €-46.54 |
| joint adverse | -10% | +10% | +0% | €-43.95 | €-58.95 |
| joint favorable | +10% | -10% | +0% | €-8.34 | €-23.34 |
| feed conversion worse 10pct | +0% | +0% | +10% | €-33.67 | €-48.67 |
| joint adverse and worse fcr | -10% | +10% | +10% | €-52.02 | €-67.02 |

## Assumption-based Monte Carlo scenario

10,000 independent draws (seed 20261224). Multipliers have triangular minimum/mode/maximum distributions:
- Class E price: (0.8, 1.0, 1.2).
- Grain price: (0.85, 1.0, 1.25).
- Feed conversion: (0.9, 1.0, 1.1).

Assumed shocks are independent, not estimated from historical data. These are scenario percentiles, not confidence or forecast intervals. The fraction below zero is conditional on these chosen inputs; it is NOT an estimated real-world loss probability.

| Metric | Mean | 5th percentile | Median | 95th percentile | Fraction below zero |
|---|---:|---:|---:|---:|---:|
| Contribution | €-27.91 | €-46.73 | €-27.92 | €-8.99 | 99.65% (9,965/10,000) |
| Margin after assumed overhead | €-42.91 | €-61.73 | €-42.92 | €-23.99 | 100.00% (10,000/10,000) |

![Sensitivity of margin and assumption-based simulation](farm_profitability.png)

## Editable illustrative assumptions

The defaults are analyst-selected examples, NOT regional farm survey estimates. Replace these with farm records before applying the model.

| Assumption | Value |
|---|---:|
| placement live kg | 25 |
| sale live kg | 120 |
| carcass yield fraction | 0.78 |
| feed conversion kg per kg gain | 2.8 |
| mortality fraction | 0.025 |
| piglet cost eur per placed pig | 55 |
| feed uplift eur per t | 80 |
| other variable cost eur per placed pig | 20 |
| allocated overhead eur per placed pig | 15 |

## Method and limitations

- Purchased-piglet finishing only: live weight gain is sale minus placement weight; feed kg is gain times feed conversion (kg feed/kg live gain).
- Expected carcass kg per placement is sale live kg × carcass yield × (1 − mortality). Revenue is expected carcass kg × Class E price / 100.
- Feed proxy is the matched wheat/barley average + assumed non-grain/processing uplift. It is not a purchased complete-feed quote or a ration formulation. Feed cost is feed kg × proxy EUR/t / 1,000.
- All placed pigs incur the full modeled feed, piglet and other costs, even if they die. This is a conservative simplification, not a mortality-timing model.
- Contribution = revenue − feed − piglet − other variable costs. Break-even = modeled costs / marketed carcass kg × 100. Margin after assumed overhead is not accounting net profit; depreciation, unpaid labor, financing, taxes, contracts, premiums, and other costs are not separately estimated.
- This is a static budget at one reference week's prices, not a time-phased finishing-cycle forecast. No farm-level data or future commodity price expectations are inferred.
- Public sources: European Commission Meat Market Observatory (pigmeat) and Crops Market Observatory (feed wheat/barley), through the existing validated data pipeline.
