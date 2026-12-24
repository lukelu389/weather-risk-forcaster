"""Write the multi-period report and manifest from its published tables.

Standard library only: python -m weather_risk.multi_period_report [--check]
Fits nothing. It stops if a stated conclusion no longer matches the tables.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

from .traffic_light import ASSETS

ROOT = Path(__file__).resolve().parents[2]
TABLES = ("scores.csv", "comparisons.csv", "confidence_sets.csv", "delay_scores.csv", "delay_comparisons.csv")
MODELS = {"historical_250": "Historical, 250 days", "ewma": "EWMA", "garch": "GARCH", "garch_t": "GARCH, Student-t",
          "garch_fhs": "GARCH, FHS", "control": "Control", "weather": "Control + weather",
          "weather_storage": "Control + weather + storage", "same_day_weather": "Control + same-day weather"}
YEARS = {"henry_hub_spot": "2009–2017", "wti_spot": "2008–2017", "canadian_basket": "2008–2017"}
SCOPE = "Primary test on 2009-2017 Henry Hub gas; other test-period results are secondary; 2018-2025 is descriptive."


def signed(value, digits=3):
    return f"{'+' if value > 0 else '−' if value < 0 else ''}{abs(value):.{digits}f}"


def table(head, rows, text=1):
    """Markdown table whose first ``text`` columns are left-aligned."""
    lines = ["| " + " | ".join(head) + " |", "|---" * text + "|---:" * (len(head) - text) + "|"]
    return "\n".join(lines + ["| " + " | ".join(map(str, row)) + " |" for row in rows])


def interval(row):
    return f"{signed(float(row['ci_low']))} to {signed(float(row['ci_high']))}"


def render(data):
    comparisons, scores = data["comparisons.csv"], data["scores.csv"]
    primary, = [r for r in comparisons if r["role"] == "primary"]
    secondary = [r for r in comparisons if r["role"] == "secondary"]
    score = {(r["period"], r["asset"], r["slice"], r["confidence"], r["model"]): r for r in scores}
    sets = {(r["asset"], r["period"], r["model"]): float(r["mcs_pvalue"]) for r in data["confidence_sets.csv"]}
    fhs = [score["test", a, "all", "0.99", "garch_fhs"] for a in ASSETS]
    conclusions = {
        "weather is not supported in the primary test": float(primary["difference"]) > 0 and float(primary["pvalue"]) > .05,
        "no secondary comparison is significant": all(float(r["pvalue_holm"]) > .05 for r in secondary),
        "FHS passes exact 99% coverage and avoids red for every asset":
            all(float(r["exact_pvalue"]) > .05 and r["worst_zone"] != "red" for r in fhs),
        "no other model does both": all(any(
            float(score["test", a, "all", "0.99", m]["exact_pvalue"]) <= .05 or score["test", a, "all", "0.99", m]["worst_zone"] == "red"
            for a in ASSETS) for m in MODELS if m not in ("garch_fhs", "weather_storage")),
        "only two models leave a test confidence set, both for equities":
            {k for k, p in sets.items() if k[1] == "test" and p < .10}
            == {("canadian_basket", "test", "historical_250"), ("canadian_basket", "test", "weather")},
        "no price-delay comparison is significant": all(float(r["pvalue"]) > .05 for r in data["delay_comparisons.csv"]),
    }
    if failed := [text for text, holds in conclusions.items() if not holds]:
        raise ValueError(f"Tables no longer support the report: {failed}")

    control, weather = (score["test", "henry_hub_spot", "all", "0.975", m] for m in ("control", "weather"))
    main = [[ASSETS[r["asset"]], YEARS[r["asset"]] if r["slice"] == "all" else "Mar 2014–2017", MODELS[r["candidate"]], f"{int(r['observations']):,}",
             signed(float(r["difference"])), interval(r), f"{float(r['pvalue']):.3f}",
             "primary" if r is primary else f"{float(r['pvalue_holm']):.2f}"]
            for r in comparisons if r["period"] == "test" and r["confidence"] == "0.975" and r["slice"] in ("all", "2014-2017")]
    slices = [[ASSETS[a], label, *[signed(float(r["difference"])) + f" ({float(r['pvalue']):.2f})" if (r := next(
        (r for r in comparisons if (r["asset"], r["period"], r["slice"], r["confidence"], r["candidate"])
         == (a, "test", key, level, "weather")), None)) else "–" for level in ("0.95", "0.975", "0.99")]]
        for a in ASSETS for key, label in (("winter", "Winter"), ("summer", "Summer"),
                                           ("2008-2009", "2009" if a == "henry_hub_spot" else "2008–2009"), ("2014-2016", "2014–2016"))]
    seen = [[ASSETS[r["asset"]], "2018–2025" if r["slice"] == "all" else r["slice"].capitalize(), f"{int(r['observations']):,}",
             signed(float(r["difference"])), interval(r), f"{float(r['pvalue']):.2f}"]
            for r in comparisons if r["period"] == "seen" and r["confidence"] == "0.975" and r["candidate"] == "weather"]
    backtest = [[ASSETS[a], MODELS[m], f"{r['exceptions']} / {float(r['expected']):.1f}", f"{float(r['exact_pvalue']):.3f}",
                 f"{float(r['independence_pvalue']):.3f}", f"{float(r['worst_window']):.0f}, {r['worst_zone']}"]
                for a in ASSETS for m in MODELS if (r := score.get(("test", a, "all", "0.99", m)))]
    members = [[MODELS[m], *[f"{sets[a, p, m]:.2f}" + ("" if sets[a, p, m] >= .10 else " (out)") for p in ("test", "seen") for a in ASSETS]]
               for m in MODELS if ("wti_spot", "test", m) in sets]
    delay = [[ASSETS[r["asset"]], MODELS[r["candidate"]], signed(float(r["difference"])), interval(r), f"{float(r['pvalue']):.2f}"]
             for r in data["delay_comparisons.csv"] if r["confidence"] == "0.975"]
    return f"""# Multi-period weather study

**Weather did not improve gas risk forecasts in 2009–2017.** The one primary test compared a volatility model with and without weather on {int(primary['observations']):,} days the project had never fitted or scored. Adding weather made the joint VaR/ES score slightly worse, not better: {signed(float(primary['difference']))} (95% interval {interval(primary)}, p = {float(primary['pvalue']):.3f}). The difference is not statistically significant, so this is not proof that weather harms forecasts or has no effect.

The [protocol](../../docs/multi-period-protocol.md) and code were committed before the study was run. Scores are FZ0 losses, where lower is better, so a positive difference means weather did worse.

## Main results

1. **No secondary comparison helps either.** None of the {len(secondary)} secondary comparisons is significant after Holm adjustment. They cover oil and equities, three confidence levels, winter, summer, two market regimes, gas storage and same-day weather.
2. **Knowing the day's weather did not help this model.** Giving it the weather that actually occurred, which no forecaster could have, also shows no gain.
3. **For gas, weather lowered risk and missed more losses.** Average 97.5% ES fell from {float(control['mean_es']):.2f}% to {float(weather['mean_es']):.2f}%, while exceptions rose from {control['exceptions']} to {weather['exceptions']} against {float(control['expected']):.0f} expected.
4. **GARCH with filtered historical simulation is the most dependable model here.** It is the only one that passes the exact 99% coverage test and stays out of Basel's red zone for all three assets. Its gas exceptions still cluster in time, and this ranking was not the planned test.

## Weather comparisons at 97.5%

{table(["Asset", "Period", "Added to the control", "Days", "Difference", "95% interval", "p-value", "Holm p-value"], main, 3)}

The storage model is compared with the weather model refitted on the same rows. The primary Diebold–Mariano statistic is {float(primary['dm_statistic']):.2f}, which agrees with the bootstrap.

## Seasons and regimes

Weather minus control, with unadjusted p-values in brackets. Gas testing starts in 2009.

{table(["Asset", "Period", "95%", "97.5%", "99%"], slices, 2)}

A few unadjusted p-values fall below 0.05, all with weather doing worse. None survives adjustment.

## Backtest at 99%, unused period

{table(["Asset", "Model", "Exceptions / expected", "Exact p-value", "Independence p-value", "Worst 250-day window"], backtest, 2)}

Zones follow Basel's exception counts of 0–4 green, 5–9 amber and 10 or more red. This is not a regulatory backtest.

## Model Confidence Set

Models marked "out" are rejected from the 90% set on 97.5% FZ0. A high value does not mean a model is right, only that this sample cannot separate it from the best.

{table(["Model", *[f"{ASSETS[a]}, {p}" for p in ("test", "2018–2025") for a in ASSETS]], members)}

## 2018–2025, descriptive only

The pilot used these years, so they carry no test. Weather minus control at 97.5%:

{table(["Asset", "Period", "Days", "Difference", "95% interval", "p-value"], seen, 2)}

## Does the price delay matter?

The pilot made gas and oil prices wait seven days before use. This study assumes the next day. Rerunning the test period with the seven-day wait does not change the answer at 97.5%:

{table(["Asset", "Added to the control", "Difference", "95% interval", "p-value"], delay, 2)}

## Corrections

One change followed the first protocol commit: a data-type error that stopped the code from writing its tables. It was found on synthetic data and fixed before the real run. No model, input or window changed after results were seen.

## Limits

- Prices and weather are revised history with assumed release times.
- Three US cities with equal weights are a simple proxy for gas demand. This is not population-weighted weather and not a weather forecast.
- Prices are spot prices, not tradable futures.
- The result covers one log-linear volatility model. Another model could use weather better.
- The test years are now used up. A new model needs new data.
"""


def build(folder):
    data = {name: list(csv.DictReader((folder / name).read_text(encoding="utf-8").splitlines())) for name in TABLES}
    report = render(data).encode()
    digests = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in TABLES}
    digests["multi_period_report.md"] = hashlib.sha256(report).hexdigest()
    manifest = {"artifact_root": "manifest_directory", "artifacts": dict(sorted(digests.items())),
                "config_sha256": hashlib.sha256((ROOT / "config/multi_period.json").read_bytes()).hexdigest(),
                "manifest_kind": "published_subset", "scope": SCOPE, "status": "passed"}
    return {"multi_period_report.md": report, "manifest.json": (json.dumps(manifest, indent=2) + "\n").encode()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the report is out of date")
    args = parser.parse_args(argv)
    folder = ROOT / "reports/multi-period"
    for name, content in build(folder).items():
        if not args.check:
            (folder / name).write_bytes(content)
        elif not (folder / name).is_file() or (folder / name).read_bytes() != content:
            sys.exit(f"{name} is out of date: run make multi-period-report")
    print(f"{'Checked' if args.check else 'Wrote'} reports/multi-period")


if __name__ == "__main__":
    main()
