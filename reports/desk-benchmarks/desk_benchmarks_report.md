# Desk benchmarks and seasonal split

**Exploratory: the 2024–2025 period was already used.** These results guide the next study and confirm nothing. All settings are standard defaults fixed in [the configuration](../../config/desk_benchmarks.json), with no tuning.

## What was added

- **Four models:** EWMA (RiskMetrics, decay 0.94), 250-day historical simulation, GARCH with a Student-t tail, and GARCH with filtered historical simulation (FHS).
- **97.5% risk**, the ES level in the Basel market-risk rules.
- **A winter/summer split** of the weather comparisons. Winter is November to March.

The code first rebuilds the original GARCH and historical forecasts and checks them against the sealed run.

## Findings

1. **Fatter tails do not fix gas.** Gas GARCH already overstates 99% risk, with 1 exception against 4.8 expected. A Student-t tail (median 2.9 degrees of freedom) pushes it to 0 and raises mean 99% ES from 33% to 50%. The variance forecast is the problem, not only the tail shape.
2. **EWMA is a serious benchmark.** At 97.5% it has 12, 12 and 15 exceptions for equities, gas and oil, against about 12 expected each. At 99% it tends to understate risk: 8, 10 and 11 against about 5.
3. **Weather does not help in winter either.** 0 of 27 winter comparisons show a significant gain. The only significant weather effects (2 of 54) are losses: the gas regression gets worse in summer.

## Exceptions by model

Each cell is observed exceptions, with the expected count in the column heading.

### Henry Hub gas

| Model | 95% (expect 23.9) | 97.5% (expect 11.9) | 99% (expect 4.8) | Quantile loss, 97.5% | Mean ES, 97.5% | Worst window, 99% |
|---|---:|---:|---:|---:|---:|---:|
| Historical simulation | 23 | 13 | 10 | 0.540 | 19.57 | 10 (red) |
| GARCH | 12 | 9 | 1 | 0.643 | 28.83 | 1 (green) |
| GJR-GARCH | 12 | 9 | 1 | 0.643 | 28.83 | 1 (green) |
| Seasonal regression | 13 | 9 | 3 | 0.542 | 22.74 | 3 (green) |
| Seasonal regression + weather | 13 | 8 | 2 | 0.572 | 25.02 | 2 (green) |
| GRU | 28 | 15 | 10 | 0.554 | 18.60 | 10 (red) |
| GRU + weather | 28 | 20 | 13 | 0.544 | 17.32 | 13 (red) |
| State-space | 23 | 18 | 8 | 0.586 | 21.08 | 8 (amber) |
| State-space + weather | 26 | 24 | 19 | 0.652 | 21.23 | 19 (red) |
| Historical simulation, 250 days (added) | 26 | 15 | 9 | 0.551 | 20.87 | 9 (amber) |
| EWMA (RiskMetrics, 0.94) (added) | 30 | 12 | 10 | 0.574 | 21.23 | 8 (amber) |
| GARCH, Student-t tail (added) | 16 | 9 | 0 | 0.617 | 35.49 | 0 (green) |
| GARCH, filtered historical simulation (added) | 16 | 10 | 1 | 0.601 | 27.97 | 1 (green) |

### WTI crude

| Model | 95% (expect 23.7) | 97.5% (expect 11.8) | 99% (expect 4.7) | Quantile loss, 97.5% | Mean ES, 97.5% | Worst window, 99% |
|---|---:|---:|---:|---:|---:|---:|
| Historical simulation | 6 | 5 | 2 | 0.110 | 5.68 | 2 (green) |
| GARCH | 17 | 10 | 5 | 0.097 | 3.43 | 5 (amber) |
| GJR-GARCH | 17 | 10 | 5 | 0.097 | 3.43 | 5 (amber) |
| Seasonal regression | 15 | 11 | 5 | 0.101 | 3.53 | 5 (amber) |
| Seasonal regression + weather | 19 | 11 | 5 | 0.100 | 3.48 | 5 (amber) |
| GRU | 20 | 11 | 7 | 0.101 | 3.41 | 7 (amber) |
| GRU + weather | 19 | 12 | 5 | 0.100 | 3.38 | 5 (amber) |
| State-space | 14 | 10 | 6 | 0.104 | 3.70 | 6 (amber) |
| State-space + weather | 13 | 11 | 7 | 0.106 | 3.67 | 6 (amber) |
| Historical simulation, 250 days (added) | 14 | 8 | 4 | 0.097 | 3.85 | 4 (green) |
| EWMA (RiskMetrics, 0.94) (added) | 23 | 15 | 11 | 0.099 | 3.08 | 9 (amber) |
| GARCH, Student-t tail (added) | 17 | 10 | 5 | 0.097 | 3.58 | 5 (amber) |
| GARCH, filtered historical simulation (added) | 16 | 9 | 5 | 0.098 | 3.84 | 5 (amber) |

### Canadian equity basket

| Model | 95% (expect 25.1) | 97.5% (expect 12.6) | 99% (expect 5.0) | Quantile loss, 97.5% | Mean ES, 97.5% | Worst window, 99% |
|---|---:|---:|---:|---:|---:|---:|
| Historical simulation | 11 | 6 | 1 | 0.052 | 2.21 | 1 (green) |
| GARCH | 13 | 6 | 2 | 0.049 | 1.89 | 2 (green) |
| GJR-GARCH | 16 | 10 | 3 | 0.049 | 1.81 | 3 (green) |
| Seasonal regression | 13 | 7 | 4 | 0.052 | 1.94 | 4 (green) |
| Seasonal regression + weather | 12 | 9 | 5 | 0.054 | 1.98 | 3 (green) |
| GRU | 13 | 9 | 3 | 0.049 | 1.78 | 3 (green) |
| GRU + weather | 14 | 9 | 5 | 0.052 | 1.85 | 3 (green) |
| State-space | 13 | 8 | 4 | 0.050 | 1.85 | 4 (green) |
| State-space + weather | 13 | 7 | 5 | 0.052 | 1.91 | 4 (green) |
| Historical simulation, 250 days (added) | 22 | 11 | 5 | 0.050 | 1.90 | 5 (amber) |
| EWMA (RiskMetrics, 0.94) (added) | 22 | 12 | 8 | 0.048 | 1.59 | 5 (amber) |
| GARCH, Student-t tail (added) | 13 | 6 | 2 | 0.050 | 2.08 | 2 (green) |
| GARCH, filtered historical simulation (added) | 13 | 6 | 2 | 0.049 | 2.08 | 2 (green) |

ES and quantile loss use the asset's own units: percent for gas and equities, USD per barrel for oil.

## Weather effect by season

Change in 97.5% quantile loss from adding weather. Negative favors weather.

| Asset | Model pair | Winter | Summer |
|---|---|---:|---:|
| Henry Hub gas | Seasonal regression | +1.7% (-12.5 to +11.0) | +9.0% (+3.9 to +13.7)* |
| Henry Hub gas | GRU | -3.5% (-13.5 to +10.9) | +0.5% (-3.9 to +5.4) |
| Henry Hub gas | State-space | +3.4% (-10.0 to +11.3) | +21.3% (-5.0 to +56.4) |
| WTI crude | Seasonal regression | -2.2% (-4.4 to -0.1) | +0.1% (-4.9 to +4.9) |
| WTI crude | GRU | -5.1% (-14.2 to +7.4) | +1.3% (-4.5 to +7.3) |
| WTI crude | State-space | -3.0% (-13.4 to +7.8) | +4.3% (-2.5 to +11.0) |
| Canadian equity basket | Seasonal regression | +7.3% (-0.1 to +16.4) | +2.4% (-0.9 to +5.4) |
| Canadian equity basket | GRU | +4.0% (-3.8 to +11.6) | +5.0% (-1.5 to +14.1) |
| Canadian equity basket | State-space | +4.8% (-4.2 to +15.0) | +3.5% (-4.0 to +10.7) |

Brackets are 95% block-bootstrap intervals for each comparison alone. * marks a Holm-adjusted p-value below 0.05 in this exploratory family of 54.

## Why GARCH and GJR-GARCH look identical

They are separate models, and the asymmetry works for equities. The code requires the asymmetry term to be zero or positive, meaning only price falls may add extra volatility. In the final period the estimate sits at that zero limit in all 25 monthly gas fits and 22 of 25 oil fits, so GJR-GARCH reduces to GARCH. For equities it is positive in all 25, averaging 0.21. Allowing a negative term, where price rises add volatility, is a natural test for gas in a new study.
