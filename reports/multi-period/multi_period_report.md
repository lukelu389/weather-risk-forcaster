# Multi-period weather study

**Weather did not improve gas risk forecasts in 2009–2017.** The one primary test compared a volatility model with and without weather on 2,201 days the project had never fitted or scored. Adding weather made the joint VaR/ES score slightly worse, not better: +0.034 (95% interval −0.003 to +0.076, p = 0.088). The difference is not statistically significant, so this is not proof that weather harms forecasts or has no effect.

The [protocol](../../docs/multi-period-protocol.md) and code were committed before the study was run. Scores are FZ0 losses, where lower is better, so a positive difference means weather did worse.

## Main results

1. **No secondary comparison helps either.** None of the 56 secondary comparisons is significant after Holm adjustment. They cover oil and equities, three confidence levels, winter, summer, two market regimes, gas storage and same-day weather.
2. **Knowing the day's weather did not help this model.** Giving it the weather that actually occurred, which no forecaster could have, also shows no gain.
3. **For gas, weather lowered risk and missed more losses.** Average 97.5% ES fell from 8.94% to 8.74%, while exceptions rose from 72 to 75 against 55 expected.
4. **GARCH with filtered historical simulation is the most dependable model here.** It is the only one that passes the exact 99% coverage test and stays out of Basel's red zone for all three assets. Its gas exceptions still cluster in time, and this ranking was not the planned test.

## Weather comparisons at 97.5%

| Asset | Period | Added to the control | Days | Difference | 95% interval | p-value | Holm p-value |
|---|---|---|---:|---:|---:|---:|---:|
| Henry Hub gas | 2009–2017 | Control + weather | 2,201 | +0.034 | −0.003 to +0.076 | 0.088 | primary |
| Henry Hub gas | 2009–2017 | Control + same-day weather | 2,201 | +0.039 | −0.011 to +0.094 | 0.148 | 1.00 |
| Henry Hub gas | Mar 2014–2017 | Control + weather + storage | 975 | +0.032 | −0.034 to +0.121 | 0.432 | 1.00 |
| WTI crude | 2008–2017 | Control + weather | 2,345 | +0.025 | −0.005 to +0.061 | 0.131 | 1.00 |
| WTI crude | 2008–2017 | Control + same-day weather | 2,345 | +0.008 | −0.024 to +0.040 | 0.606 | 1.00 |
| Canadian equity basket | 2008–2017 | Control + weather | 2,501 | +0.030 | +0.001 to +0.057 | 0.037 | 1.00 |
| Canadian equity basket | 2008–2017 | Control + same-day weather | 2,501 | +0.024 | +0.001 to +0.044 | 0.029 | 1.00 |

The storage model is compared with the weather model refitted on the same rows. The primary Diebold–Mariano statistic is 1.67, which agrees with the bootstrap.

## Seasons and regimes

Weather minus control, with unadjusted p-values in brackets. Gas testing starts in 2009.

| Asset | Period | 95% | 97.5% | 99% |
|---|---|---:|---:|---:|
| Henry Hub gas | Winter | +0.036 (0.21) | +0.076 (0.09) | +0.065 (0.22) |
| Henry Hub gas | Summer | +0.003 (0.78) | +0.005 (0.73) | +0.014 (0.58) |
| Henry Hub gas | 2009 | +0.009 (0.73) | +0.004 (0.89) | +0.039 (0.68) |
| Henry Hub gas | 2014–2016 | +0.021 (0.38) | +0.047 (0.23) | +0.062 (0.18) |
| WTI crude | Winter | −0.001 (0.94) | −0.004 (0.68) | −0.010 (0.60) |
| WTI crude | Summer | +0.010 (0.51) | +0.045 (0.09) | +0.085 (0.12) |
| WTI crude | 2008–2009 | +0.002 (0.93) | +0.014 (0.64) | −0.044 (0.31) |
| WTI crude | 2014–2016 | +0.000 (0.95) | +0.008 (0.56) | +0.021 (0.36) |
| Canadian equity basket | Winter | +0.013 (0.37) | +0.023 (0.32) | +0.029 (0.38) |
| Canadian equity basket | Summer | +0.019 (0.13) | +0.034 (0.07) | +0.020 (0.55) |
| Canadian equity basket | 2008–2009 | +0.037 (0.19) | +0.082 (0.07) | +0.053 (0.48) |
| Canadian equity basket | 2014–2016 | +0.022 (0.03) | +0.029 (0.07) | +0.028 (0.22) |

A few unadjusted p-values fall below 0.05, all with weather doing worse. None survives adjustment.

## Backtest at 99%, unused period

| Asset | Model | Exceptions / expected | Exact p-value | Independence p-value | Worst 250-day window |
|---|---|---:|---:|---:|---:|
| Henry Hub gas | Historical, 250 days | 29 / 22.0 | 0.133 | 0.000 | 11, red |
| Henry Hub gas | EWMA | 47 / 22.0 | 0.000 | 0.088 | 10, red |
| Henry Hub gas | GARCH | 37 / 22.0 | 0.004 | 0.140 | 8, amber |
| Henry Hub gas | GARCH, Student-t | 32 / 22.0 | 0.041 | 0.077 | 7, amber |
| Henry Hub gas | GARCH, FHS | 28 / 22.0 | 0.197 | 0.046 | 7, amber |
| Henry Hub gas | Control | 33 / 22.0 | 0.024 | 0.471 | 11, red |
| Henry Hub gas | Control + weather | 40 / 22.0 | 0.001 | 0.004 | 11, red |
| Henry Hub gas | Control + same-day weather | 39 / 22.0 | 0.001 | 0.173 | 13, red |
| WTI crude | Historical, 250 days | 33 / 23.4 | 0.060 | 0.351 | 12, red |
| WTI crude | EWMA | 40 / 23.4 | 0.002 | 0.246 | 9, amber |
| WTI crude | GARCH | 31 / 23.4 | 0.119 | 0.383 | 8, amber |
| WTI crude | GARCH, Student-t | 23 / 23.4 | 1.000 | 0.518 | 7, amber |
| WTI crude | GARCH, FHS | 21 / 23.4 | 0.755 | 0.558 | 7, amber |
| WTI crude | Control | 24 / 23.4 | 0.836 | 0.489 | 7, amber |
| WTI crude | Control + weather | 30 / 23.4 | 0.176 | 0.391 | 8, amber |
| WTI crude | Control + same-day weather | 25 / 23.4 | 0.679 | 0.471 | 7, amber |
| Canadian equity basket | Historical, 250 days | 38 / 25.0 | 0.015 | 0.021 | 13, red |
| Canadian equity basket | EWMA | 54 / 25.0 | 0.000 | 0.869 | 11, red |
| Canadian equity basket | GARCH | 48 / 25.0 | 0.000 | 0.170 | 17, red |
| Canadian equity basket | GARCH, Student-t | 37 / 25.0 | 0.020 | 0.291 | 14, red |
| Canadian equity basket | GARCH, FHS | 23 / 25.0 | 0.763 | 0.513 | 9, amber |
| Canadian equity basket | Control | 33 / 25.0 | 0.108 | 0.078 | 13, red |
| Canadian equity basket | Control + weather | 37 / 25.0 | 0.020 | 0.122 | 12, red |
| Canadian equity basket | Control + same-day weather | 41 / 25.0 | 0.003 | 0.032 | 15, red |

Zones follow Basel's exception counts of 0–4 green, 5–9 amber and 10 or more red. This is not a regulatory backtest.

## Model Confidence Set

Models marked "out" are rejected from the 90% set on 97.5% FZ0. A high value does not mean a model is right, only that this sample cannot separate it from the best.

| Model | Henry Hub gas, test | WTI crude, test | Canadian equity basket, test | Henry Hub gas, 2018–2025 | WTI crude, 2018–2025 | Canadian equity basket, 2018–2025 |
|---|---:|---:|---:|---:|---:|---:|
| Historical, 250 days | 0.15 | 0.11 | 0.00 (out) | 0.03 (out) | 0.08 (out) | 0.13 |
| EWMA | 0.78 | 0.74 | 0.82 | 0.14 | 0.45 | 0.36 |
| GARCH | 0.78 | 0.91 | 0.53 | 0.31 | 0.45 | 0.52 |
| GARCH, Student-t | 0.86 | 1.00 | 0.92 | 0.43 | 1.00 | 0.62 |
| GARCH, FHS | 1.00 | 0.75 | 1.00 | 1.00 | 0.45 | 1.00 |
| Control | 0.67 | 0.91 | 0.48 | 0.31 | 0.45 | 0.17 |
| Control + weather | 0.25 | 0.50 | 0.03 (out) | 0.30 | 0.43 | 0.13 |

## 2018–2025, descriptive only

The pilot used these years, so they carry no test. Weather minus control at 97.5%:

| Asset | Period | Days | Difference | 95% interval | p-value |
|---|---|---:|---:|---:|---:|
| Henry Hub gas | 2018–2025 | 1,918 | +0.005 | −0.057 to +0.055 | 0.88 |
| Henry Hub gas | Winter | 771 | −0.057 | −0.197 to +0.043 | 0.35 |
| Henry Hub gas | Summer | 1,147 | +0.046 | +0.001 to +0.096 | 0.06 |
| Henry Hub gas | 2020 | 243 | +0.102 | −0.024 to +0.279 | 0.18 |
| WTI crude | 2018–2025 | 1,916 | +0.011 | −0.023 to +0.047 | 0.53 |
| WTI crude | Winter | 769 | −0.008 | −0.054 to +0.041 | 0.74 |
| WTI crude | Summer | 1,147 | +0.024 | −0.021 to +0.076 | 0.32 |
| WTI crude | 2020 | 243 | +0.034 | −0.128 to +0.229 | 0.70 |
| Canadian equity basket | 2018–2025 | 2,003 | −0.002 | −0.027 to +0.020 | 0.89 |
| Canadian equity basket | Winter | 825 | −0.011 | −0.060 to +0.021 | 0.58 |
| Canadian equity basket | Summer | 1,178 | +0.005 | −0.020 to +0.033 | 0.69 |
| Canadian equity basket | 2020 | 251 | −0.065 | −0.219 to +0.049 | 0.34 |

## Does the price delay matter?

The pilot made gas and oil prices wait seven days before use. This study assumes the next day. Rerunning the test period with the seven-day wait does not change the answer at 97.5%:

| Asset | Added to the control | Difference | 95% interval | p-value |
|---|---|---:|---:|---:|
| Henry Hub gas | Control + weather | +0.005 | −0.052 to +0.059 | 0.85 |
| Henry Hub gas | Control + same-day weather | +0.006 | −0.081 to +0.083 | 0.89 |
| WTI crude | Control + weather | +0.030 | −0.013 to +0.080 | 0.20 |
| WTI crude | Control + same-day weather | +0.010 | −0.031 to +0.051 | 0.64 |

## Corrections

One change followed the first protocol commit: a data-type error that stopped the code from writing its tables. It was found on synthetic data and fixed before the real run. No model, input or window changed after results were seen.

## Limits

- Prices and weather are revised history with assumed release times.
- Three US cities with equal weights are a simple proxy for gas demand. This is not population-weighted weather and not a weather forecast.
- Prices are spot prices, not tradable futures.
- The result covers one log-linear volatility model. Another model could use weather better.
- The test years are now used up. A new model needs new data.
