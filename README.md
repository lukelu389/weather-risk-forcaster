# Weather and energy tail risk

[![CI](https://github.com/lukelu389/weather-risk-forcaster/actions/workflows/ci.yml/badge.svg)](https://github.com/lukelu389/weather-risk-forcaster/actions/workflows/ci.yml)

**Does weather data improve risk forecasts for energy markets?** This is a rigorous null result with a disclosed protocol: in this test, weather added no reliable improvement. I compared nine Value at Risk (VaR) and Expected Shortfall (ES) models on natural gas, crude oil and a basket of Canadian energy and utility stocks. Three pairs differ only in whether they see weather, and all nine were fixed before being scored on 2024–2025.

The most useful finding for a risk desk is a different one: **no model tested is adequate for natural gas**, and several would have failed a bank-style backtest.

[Two-page committee memo](output/pdf/committee-memo.pdf) · [Backtest report](reports/traffic-light/traffic_light_report.md) · [Desk benchmarks](reports/desk-benchmarks/desk_benchmarks_report.md) · [Full results](reports/phase5/evaluation_report.md) · [Limitations](docs/model-limitations.md)

## Key findings

![Most 99% VaR exceptions in any 250-observation window, by model and asset](reports/traffic-light/worst_window.svg)

1. **Weather did not reliably help.** None of the 18 matched weather comparisons is statistically significant after adjusting for multiple testing. On the equity basket, all three weather models scored worse. This does not prove weather is irrelevant.
2. **Natural gas breaks the models.** Four of nine gas models reach the red zone of Basel's traffic-light test. The state-space model with weather had 19 exceptions in 477 observations, against about 5 expected.
3. **A year-end check would have missed it.** All 27 model and asset pairs are green in the last window. The failures only show up in the rolling history.
4. **Passing is not the same as accurate.** Gas GARCH had 1 exception in 477 observations. It passes, but it overstates risk, which could tie up capital.
5. **Model choice moves the number.** On the same CAD 1 million equity basket, average 99% ES ranges from CAD 20,122 to CAD 25,535 depending on the model.

The Basel view was added after the evaluation. It describes saved results and is not a regulatory backtest.

## Which model would I use?

| Asset | Best supported here | Why, and what is still wrong |
|---|---|---|
| Canadian equities | EWMA or GJR-GARCH | Among the lowest losses at 95%. EWMA has 8 exceptions at 99% against 5 expected; GJR-GARCH errs on the cautious side. |
| WTI crude | GARCH | 5 exceptions at 99% against 4.7 expected, with among the lowest losses. Its exceptions cluster in time. |
| Natural gas | None | Models either overstate risk (GARCH, regressions) or understate it (recurrent models, historical simulation). |

This ranking is descriptive, and most differences between models are not statistically significant. EWMA, 250-day and filtered historical simulation, and a Student-t GARCH were added after the evaluation as [desk benchmarks](reports/desk-benchmarks/desk_benchmarks_report.md). Two things they showed:

- **Fatter tails do not fix gas.** A Student-t tail raises average 99% ES from 33% to 50% on a model that already overstated risk.
- **Weather does not help in winter either.** None of the 27 winter comparisons shows a significant gain.

## Explore the results

Clone the repository and open [`docs/index.html`](docs/index.html) in a browser. It is one self-contained interactive page and needs no server.

With Python 3.11+ and `make`, these commands use only the standard library. They need no API keys or data downloads:

```sh
make verify-results   # recompute the published VaR statistics from 27,882 exception records
make traffic-light    # rebuild the Basel-style backtest
make demo             # run the data pipeline on synthetic data
make test             # run the tests available in this environment
```

## How the study works

| Part | Choice |
|---|---|
| Targets | Henry Hub gas (log return), WTI crude (USD change, because the price went negative in April 2020), equal-weight basket of Enbridge, Suncor, Fortis and Emera (log return) |
| Models | Historical simulation, GARCH, GJR-GARCH, seasonal regression, and two small recurrent networks (an 8-unit GRU and a 32-state diagonal state-space model). The last three run with and without weather. The networks forecast variance only, with a normal tail. |
| Weather | Lagged heating and cooling degree days observed in Toronto and Calgary. This is a weak proxy for US gas demand, and its link to regulated utilities and pipelines is indirect. |
| Periods | 2018–2021 development, 2022–2023 tuning, 2024–2025 final evaluation |
| Tests | Exact coverage, independence and conditional coverage for VaR; residual test for ES; paired block bootstrap for model scores; Holm adjustment |

Three design choices matter most:

- **No early information.** Every input has an availability time, and a model trains only on outcomes already known at that point.
- **Fair comparisons.** Each weather model has a twin with the same design and training budget, scored on the same dates.
- **Errors stay visible.** The first bootstrap used too few draws to detect anything after adjustment. The original result is kept beside a [disclosed correction](docs/phase-5-bootstrap-addendum.md).

## What this does not show

- **It is not a trading strategy** and makes no claim of alpha. Spot prices are not investable futures.
- **The main limitation is revised history.** Prices and weather come with assumed release delays, not a record of what was known each day.
- **Tail samples are small.** Two years give about five expected exceptions per asset at 99%.
- **The 2024–2025 period is now used up.** A new model or feature needs a new test period.

## Code and reproduction

| Location | Contents |
|---|---|
| [`src/weather_risk`](src/weather_risk) | Data adapters, time alignment, models, risk measures and backtests |
| [`tests`](tests) | Offline unit and integration tests |
| [`reports`](reports) and [`notebooks`](notebooks) | Published results and notebooks that inspect them |
| [`docs`](docs/README.md) | Method, data policy, limitations and research history |
| [`experiments/pilot`](experiments/pilot) | The original sealed implementation, kept unchanged |

The published statistics can be checked from a clone. Refitting the models also needs the original provider data, which cannot be redistributed; see the [data policy](docs/data-policy.md). For the full test suite, install `requirements-ml.lock.txt` in a virtual environment and run `make test-full PYTHON=.venv/bin/python`.

## Authorship

Built with substantial help from AI coding assistants (OpenAI Codex and Anthropic's Claude) for implementation, tests and documentation. Original code is under the [MIT license](LICENSE). Provider data and third-party materials keep their own terms.
