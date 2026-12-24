# Weather and energy tail risk

[![CI](https://github.com/lukelu389/weather-risk-forcaster/actions/workflows/ci.yml/badge.svg)](https://github.com/lukelu389/weather-risk-forcaster/actions/workflows/ci.yml)

**Does weather data improve risk forecasts for energy markets?** This is a rigorous null result with a disclosed protocol: across two studies covering 2008–2025, weather added no reliable improvement to Value at Risk (VaR) or Expected Shortfall (ES) forecasts for natural gas, crude oil or a basket of Canadian energy and utility stocks.

- **Pilot, 2024–2025:** nine models, three of them with and without Toronto and Calgary weather.
- **Multi-period study, 2008–2017:** one main test on natural gas, using US gas-demand cities. The plan was committed before the study was run.

The most useful finding for a risk desk is a different one: **most standard models fail a bank-style backtest once the history is long enough**. GARCH with filtered historical simulation held up best.

[Multi-period study](reports/multi-period/multi_period_report.md) · [Two-page pilot memo](output/pdf/committee-memo.pdf) · [Backtest report](reports/traffic-light/traffic_light_report.md) · [Desk benchmarks](reports/desk-benchmarks/desk_benchmarks_report.md) · [Pilot results](reports/phase5/evaluation_report.md) · [Limitations](docs/model-limitations.md)

## Key findings

![Most 99% VaR exceptions in any 250-observation window, by model and asset](reports/traffic-light/worst_window.svg)

1. **Weather did not reliably help.** In the main test, 2,201 days of gas from 2009 to 2017, adding weather made the forecast score slightly worse (p = 0.088, not significant). None of the 56 secondary comparisons or the pilot's 18 is significant after adjusting for multiple testing. This does not prove weather is irrelevant.
2. **Natural gas breaks most models.** In the pilot, four of nine gas models reach the red zone of Basel's traffic-light test. The state-space model with weather had 19 exceptions in 477 observations, against about 5 expected. Over 2008–2017, most equity models reach red too.
3. **A year-end check would have missed it.** All 27 pilot model and asset pairs are green in the last window. The failures only show up in the rolling history.
4. **Passing is not the same as accurate.** In the pilot, gas GARCH had 1 exception in 477 observations. It passes, but it overstates risk, which could tie up capital.
5. **Model choice moves the number.** On the same CAD 1 million equity basket, average 99% ES ranges from CAD 20,122 to CAD 25,535 depending on the model.

The chart shows the pilot. Its Basel view was added after the evaluation, describes saved results and is not a regulatory backtest.

## Which model would I use?

**GARCH with filtered historical simulation (FHS)**, which applies the model's own past surprises to its current volatility. Over 2008–2017 it is the only model that passes the exact 99% coverage test and stays out of the red zone for all three assets. It also stays out of red in 2018–2025.

| Asset, 99% VaR | Exceptions with GARCH-FHS | Expected | What is still wrong |
|---|---:|---:|---|
| Canadian equities, 2008–2017 | 23 | 25.0 | Worst 250-day window has 9 exceptions, one short of red |
| WTI crude, 2008–2017 | 21 | 23.4 | Worst window has 7, in amber |
| Natural gas, 2009–2017 | 28 | 22.0 | Exceptions cluster in time |

I chose it after seeing the results, so this ranking is descriptive, and most differences between models are not statistically significant. EWMA, 250-day and filtered historical simulation, and a Student-t GARCH were added after the evaluation as [desk benchmarks](reports/desk-benchmarks/desk_benchmarks_report.md). Two things they showed on the pilot period:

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

## How the pilot works

| Part | Choice |
|---|---|
| Targets | Henry Hub gas (log return), WTI crude (USD change, because the price went negative in April 2020), equal-weight basket of Enbridge, Suncor, Fortis and Emera (log return) |
| Models | Historical simulation, GARCH, GJR-GARCH, seasonal regression, and two small recurrent networks (an 8-unit GRU and a 32-state diagonal state-space model). The last three run with and without weather. The networks forecast variance only, with a normal tail. |
| Weather | Lagged heating and cooling degree days observed in Toronto and Calgary. This is a weak proxy for US gas demand, and its link to regulated utilities and pipelines is indirect. |
| Periods | 2018–2021 development, 2022–2023 tuning, 2024–2025 final evaluation |
| Tests | Exact coverage, independence and conditional coverage for VaR; residual test for ES; paired block bootstrap for model scores; Holm adjustment |

The multi-period study keeps the same targets and forecast time, and lets gas and oil prices be used the next day instead of after seven. It adds Chicago, New York and Houston weather measured against normal, gas storage, a Model Confidence Set and Diebold–Mariano checks. Its [protocol](docs/multi-period-protocol.md) fixes one main hypothesis.

Three design choices matter most:

- **No early information.** Every input has an availability time, and a model trains only on outcomes already known at that point.
- **Fair comparisons.** Each weather model has a twin with the same design and training budget, scored on the same dates.
- **Errors stay visible.** The first bootstrap used too few draws to detect anything after adjustment. The original result is kept beside a [disclosed correction](docs/phase-5-bootstrap-addendum.md).

## What this does not show

- **It is not a trading strategy** and makes no claim of alpha. Spot prices are not investable futures.
- **The main limitation is revised history.** Prices and weather come with assumed release delays, not a record of what was known each day.
- **Tail samples are small.** The pilot has about five expected exceptions per asset at 99%. The longer study has 22 to 25.
- **All years from 2008 to 2025 are now used up.** A new model or feature needs a new test period.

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
