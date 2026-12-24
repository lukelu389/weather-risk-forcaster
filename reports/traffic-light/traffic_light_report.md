# Basel-style traffic-light backtest

How would a bank's market-risk team read these VaR models? This report counts 99% VaR exceptions in every rolling window of 250 scored observations and applies the zones in [Basel MAR32, Table 1](https://www.bis.org/basel_framework/chapter/MAR/32.htm).

![Worst-window result by model and asset](worst_window.svg)

## Findings

- **Worst window:** 14 of 27 model/asset pairs never leave green, 9 reach amber and 4 reach red. Every red result is Henry Hub gas.
- **Last window:** 27 of 27 pairs are green. A single year-end snapshot would have hidden every red episode.
- **Weather:** in gas, adding weather raises the worst-window count of both sequence models (GRU 10 to 13, state-space 8 to 19) and lowers the regression's (3 to 2).
- **Green is not the same as accurate:** the zones only penalise too many exceptions. Gas GARCH has 1 exception in 477 observations against 4.77 expected. It passes, yet it overstates risk, which could tie up capital.

## All results

| Asset | Model | Exceptions / scored | Worst window | Multiplier | First reached | Last window | Windows in red |
|---|---|---:|---:|---:|---|---:|---:|
| Henry Hub gas | Historical simulation | 10 / 477 | 10 (red) | 2.00 | 2025-02-21 | 2 (green) | 11% |
| Henry Hub gas | GARCH | 1 / 477 | 1 (green) | 1.50 | 2025-01-16 | 0 (green) | 0% |
| Henry Hub gas | GJR-GARCH | 1 / 477 | 1 (green) | 1.50 | 2025-01-16 | 0 (green) | 0% |
| Henry Hub gas | Seasonal regression | 3 / 477 | 3 (green) | 1.50 | 2025-01-16 | 0 (green) | 0% |
| Henry Hub gas | Seasonal regression + weather | 2 / 477 | 2 (green) | 1.50 | 2025-01-16 | 0 (green) | 0% |
| Henry Hub gas | GRU | 10 / 477 | 10 (red) | 2.00 | 2025-02-21 | 2 (green) | 11% |
| Henry Hub gas | GRU + weather | 13 / 477 | 13 (red) | 2.00 | 2025-02-21 | 2 (green) | 29% |
| Henry Hub gas | State-space | 8 / 477 | 8 (amber) | 1.88 | 2025-02-21 | 2 (green) | 0% |
| Henry Hub gas | State-space + weather | 19 / 477 | 19 (red) | 2.00 | 2025-02-21 | 2 (green) | 66% |
| WTI crude | Historical simulation | 2 / 473 | 2 (green) | 1.50 | 2025-06-23 | 2 (green) | 0% |
| WTI crude | GARCH | 5 / 473 | 5 (amber) | 1.70 | 2025-06-23 | 3 (green) | 0% |
| WTI crude | GJR-GARCH | 5 / 473 | 5 (amber) | 1.70 | 2025-06-23 | 3 (green) | 0% |
| WTI crude | Seasonal regression | 5 / 473 | 5 (amber) | 1.70 | 2025-06-24 | 4 (green) | 0% |
| WTI crude | Seasonal regression + weather | 5 / 473 | 5 (amber) | 1.70 | 2025-06-24 | 4 (green) | 0% |
| WTI crude | GRU | 7 / 473 | 7 (amber) | 1.83 | 2025-06-24 | 4 (green) | 0% |
| WTI crude | GRU + weather | 5 / 473 | 5 (amber) | 1.70 | 2025-06-24 | 4 (green) | 0% |
| WTI crude | State-space | 6 / 473 | 6 (amber) | 1.76 | 2025-06-24 | 4 (green) | 0% |
| WTI crude | State-space + weather | 7 / 473 | 6 (amber) | 1.76 | 2025-06-24 | 4 (green) | 0% |
| Canadian equity basket | Historical simulation | 1 / 502 | 1 (green) | 1.50 | 2025-04-04 | 1 (green) | 0% |
| Canadian equity basket | GARCH | 2 / 502 | 2 (green) | 1.50 | 2025-04-07 | 2 (green) | 0% |
| Canadian equity basket | GJR-GARCH | 3 / 502 | 3 (green) | 1.50 | 2025-12-02 | 3 (green) | 0% |
| Canadian equity basket | Seasonal regression | 4 / 502 | 4 (green) | 1.50 | 2025-04-08 | 3 (green) | 0% |
| Canadian equity basket | Seasonal regression + weather | 5 / 502 | 3 (green) | 1.50 | 2025-04-08 | 3 (green) | 0% |
| Canadian equity basket | GRU | 3 / 502 | 3 (green) | 1.50 | 2025-04-08 | 3 (green) | 0% |
| Canadian equity basket | GRU + weather | 5 / 502 | 3 (green) | 1.50 | 2025-04-08 | 3 (green) | 0% |
| Canadian equity basket | State-space | 4 / 502 | 4 (green) | 1.50 | 2025-04-08 | 3 (green) | 0% |
| Canadian equity basket | State-space + weather | 5 / 502 | 4 (green) | 1.50 | 2025-04-08 | 3 (green) | 0% |

## How to read it

The multiplier scales a bank's modelled market-risk capital: 1.50 in green, rising to 2.00 in red, one third higher. It is shown for context. No capital figure is calculated here.

A correct model with independent exceptions stays green in a given window with probability 89.2%, so an occasional amber result is expected. Overlapping windows share most of their data and are not separate tests.

## Differences from a regulatory backtest

- **Timing:** this analysis was added after the final evaluation. It selects no model and leaves the original results unchanged.
- **Scope:** Basel tests bank-wide trading P&L, both actual and hypothetical. These are single benchmarks and one equity basket.
- **Horizon:** Basel uses one-day VaR. Here an observation can span up to four calendar days.
- **Missing outcomes:** Basel counts them as exceptions. Here they are excluded, as in the original evaluation.
- **Input:** exception flags are published, but the prices and forecasts behind them are not. See the [evidence notes](../../evidence/README.md).

Rebuild with `make traffic-light`. It needs only the Python standard library.
