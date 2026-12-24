# Multi-period study: protocol

**Fixed before any forecast, score or return in the test period was computed.** The commit that adds this file and the code precedes the commit that adds results. Before writing it, only file structure, row counts and missing-value counts of the 2000–2025 data were inspected. Gas, oil and equity history is public knowledge, so this is a disclosed analysis plan, not a blind trial.

## Why a second study

The pilot scored one two-year period that is now used up, had about five expected exceptions per asset at 99%, and measured weather in Toronto and Calgary. This study uses years the project has never fitted or scored, a longer sample, US gas-demand cities and one primary hypothesis.

## Primary hypothesis

> For Henry Hub gas, adding weather to a matched volatility model lowers the average joint VaR/ES loss (FZ0) at 97.5%, over 2009–2017.

- **Test:** weather minus control, two-sided 20-row moving-block bootstrap, 19,999 draws, seed 1729.
- **Decision:** weather is supported only if the mean difference is negative and p < 0.05. A nonsignificant result is not evidence that weather has no effect.
- **Check:** a Diebold–Mariano statistic with Newey–West variance (20 lags) is reported beside it and does not change the decision.

Everything else below is secondary.

## Data

- The project's saved 2000–2025 snapshot, pinned by SHA-256 in `config/multi_period.json`. It is revised history.
- **Known defects:** Henry Hub has few quotes before late 2007, so gas testing starts in 2009. Two zero equity prices (SU.TO 2001, ENB.TO 2003) are treated as missing. No value is filled.
- **Targets:** as in the pilot. Log returns in percent for gas and the equal-weight ENB, SU, FTS and EMA basket. USD changes for WTI, whose price went negative in 2020.
- **Price timing:** a return is usable from 18:00 Toronto time on the day after it ends, for every asset. The pilot made gas and oil prices wait seven days, the public database delay; a desk sees them sooner. The seven-day rule is rerun as a sensitivity.
- **Forecast time:** as in the pilot, 18:00 Toronto time on the calendar day before the return interval begins.

## Periods

| Period | Assets | Status |
|---|---|---|
| 2009–2017 | Gas | Test, never used before |
| 2008–2017 | WTI, equities | Test, never used before |
| 2018–2025 | All | Reported separately; used in the pilot, so descriptive only |

Regimes reported within these: 2008–2009, 2014–2016 and 2020. Winter is November to March.

## Models

All use the latest 1,000 grid rows, need at least 252 usable returns, and refit parameters at the first forecast of each month.

| Model | Definition |
|---|---|
| Historical, 250 days | Empirical quantiles of the last 250 returns |
| EWMA | RiskMetrics variance, decay 0.94, normal tail |
| GARCH | GARCH(1,1), normal tail |
| GARCH, Student-t | Same variance, fitted Student-t tail |
| GARCH, FHS | Same variance, empirical tail of standardized residuals |
| **Control** | Log-linear variance on the log mean squared return over the last 5, 22 and 66 returns, plus annual sine and cosine; empirical residual tail |
| **Control + weather** | Control plus four weather inputs |
| Control + weather + storage | Gas, March 2014 to 2017, compared with control + weather refitted on the same rows |
| Control + same-day weather | Uses the weather that actually occurred on the return date |

The log-linear models minimise Gaussian quasi-likelihood with a ridge penalty of 1 on standardized slopes. Inputs are clipped to their training range. Models that are compared are fitted on identical rows, those where every input of both is present.

**Weather inputs:** equal-weight Chicago, New York and Houston heating and cooling degree days (base 18°C), each as a 7-day mean and as a 7-day mean deviation from normal. Normal for a date is the average within seven calendar days of it across all earlier years, with at least five years required. Weather is usable two days after it occurs.

**Storage input:** the latest weekly change minus the average change in the same week of the previous three years, usable eight days after the week ends. Storage data start in 2010, so a three-year normal and one year of training put the first forecast in March 2014.

**Same-day weather** is deliberately impossible in practice. It bounds what a perfect one-day weather forecast could add to this model.

## Secondary analyses

1. The primary comparison for WTI and equities, and at 95% and 99%.
2. The primary comparison by winter, summer and regime.
3. Storage and same-day weather against their matched models.
4. Exception counts, exact coverage, independence and conditional coverage for every model.
5. A 90% Model Confidence Set per asset on FZ0 at 97.5% (T-max, 20-row blocks, 5,000 draws).
6. Basel traffic-light zones at 99%.
7. The seven-day price delay sensitivity for gas and WTI.

Holm adjustment covers all secondary weather, storage and same-day comparisons in the unused test period as one family. Regime comparisons use only periods with at least 100 scored rows.

## Rules

- All models are scored on the same dates within an asset and period. Missing returns stay as gaps.
- A failed fit stops the run. No model, input or window is changed after results are seen; any correction is listed in the report.
- No trading, capital or causal claim follows from any outcome.
