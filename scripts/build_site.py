"""Build docs/index.html, the public results page, from hash-checked reports.

Standard library only. The output is one self-contained file: open it locally or
serve the docs/ folder with GitHub Pages. No figure is typed in by hand.
"""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from weather_risk.traffic_light import ASSETS, MODELS  # noqa: E402

REPO = "https://github.com/lukelu389/weather-risk-forcaster"
PAIRS = {"weather_variance": ("seasonal_variance", "Regression"),
         "gru_weather": ("gru_control", "GRU"), "ssm_weather": ("ssm_control", "State-space")}
ADDED = {"historical_250": "Historical, 250 days*", "ewma": "EWMA (RiskMetrics)*",
         "garch_t": "GARCH, Student-t*", "garch_fhs": "GARCH, filtered hist. sim.*"}


def rows(root, folder, name):
    base = root / "reports" / folder
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    content = (base / name).read_bytes()
    if hashlib.sha256(content).hexdigest() != manifest["artifacts"][name]:
        raise ValueError(f"Report differs from its manifest: {folder}/{name}")
    return list(csv.DictReader(io.StringIO(content.decode())))


def payload(root):
    summary = rows(root, "traffic-light", "summary.csv")
    rolling = rows(root, "traffic-light", "rolling.csv")
    scores = rows(root, "phase5", "calibration_scores.csv")
    pairs = rows(root, "phase5-sensitivity", "paired_comparisons.csv")
    book = [r for r in rows(root, "phase6", "summary.csv")
            if r["period"] == "all" and r["cost_bps"] == "0" and r["confidence"] == "0.99"]

    traffic, windows, notes = [], {}, {}
    for r in summary:
        path = [q for q in rolling if (q["asset"], q["model"]) == (r["asset"], r["model"])]
        windows[r["asset"]] = [q["window_end"] for q in path]
        traffic.append({"asset": r["asset"], "model": r["model"], "counts": [int(q["exceptions"]) for q in path],
                        "worst": int(r["worst_exceptions"]), "last": int(r["last_exceptions"]),
                        "exceptions": int(r["exceptions"]), "scored": int(r["scored_observations"])})
    for asset in ASSETS:
        zones = [r["worst_zone"] for r in summary if r["asset"] == asset]
        notes[asset] = (f"{ASSETS[asset]}: {zones.count('red')} of 9 models reach red, "
                        f"{zones.count('amber')} peak in amber and {zones.count('green')} stay green.")

    loss = {(r["asset"], r["model"], r["confidence"]): float(r["mean_quantile_loss"]) for r in scores}
    weather = []
    for asset in ASSETS:
        for candidate, (control, label) in PAIRS.items():
            for r in pairs:
                if (r["asset"], r["candidate"], r["reference"], r["metric"]) == (asset, candidate, control, "quantile_loss"):
                    scale = 100 / loss[asset, control, r["confidence"]]
                    weather.append({"asset": asset, "pair": label, "level": float(r["confidence"]), "season": "all",
                                    "value": float(r["mean"]) * scale, "low": float(r["ci_low"]) * scale,
                                    "high": float(r["ci_high"]) * scale, "p": float(r["pvalue_holm"])})
    if len(weather) != 18 or any(r["p"] < .05 for r in weather):
        raise ValueError("Weather comparisons no longer support the page's headline")

    for r in rows(root, "desk-benchmarks", "paired_comparisons.csv"):
        if r["family"] == "weather":
            weather.append({"asset": r["asset"], "pair": PAIRS[r["candidate"]][1], "level": float(r["confidence"]), "season": r["season"],
                            "value": float(r["change_pct"]), "low": float(r["ci_low_pct"]), "high": float(r["ci_high_pct"]),
                            "p": float(r["pvalue_holm"])})
    if any(r["p"] < .05 and r["value"] < 0 for r in weather):
        raise ValueError("Seasonal comparisons no longer support the page's headline")

    red = [r for r in summary if r["worst_zone"] == "red"]
    es = [float(r["mean_es_cad"]) for r in book]
    added = {"weather": "weather", "same_day_weather": "same-day weather", "weather_storage": "storage"}
    comparisons = [r for r in rows(root, "multi-period", "comparisons.csv") if r["period"] == "test"]
    main, = [r for r in comparisons if r["role"] == "primary"]
    others = [r for r in comparisons if r["role"] == "secondary"]
    if not (float(main["difference"]) > 0 and float(main["pvalue"]) > .05 and all(float(r["pvalue_holm"]) > .05 for r in others)):
        raise ValueError("Multi-period results no longer support the page's headline")
    long = [{"asset": r["asset"], "added": added[r["candidate"]], "level": float(r["confidence"]), "n": int(r["observations"]),
             "value": float(r["difference"]), "low": float(r["ci_low"]), "high": float(r["ci_high"]), "primary": r is main,
             "p": float(r["pvalue"] if r is main else r["pvalue_holm"])}
            for r in comparisons if r["slice"] in ("all", "2014-2017")]
    long_note = (f"It gives p = {float(main['pvalue']):.3f}, in the direction of weather doing worse, and is not significant. "
                 f"None of the {len(others)} secondary comparisons is significant after adjustment.")

    facts = [[f"p = {float(main['pvalue']):.2f}", "in the main gas test, where adding weather made forecasts slightly worse, not better"],
             [f"{len(red)} of {len(summary)}", "pilot model and asset pairs hit Basel's red zone, all in natural gas"],
             [f"CAD {min(es):,.0f}–{max(es):,.0f}", "range of average 99% ES across nine models on the same CAD 1 million"]]
    if {r["asset"] for r in red} != {"henry_hub_spot"}:
        raise ValueError("Red-zone results no longer support the page's headline")
    coverage = [{"asset": r["asset"], "model": r["model"], "level": float(r["confidence"]), "k": int(r["exceptions"]),
                 "n": int(r["scored"]), "value": 100 * float(r["rate"]),
                 "low": 100 * float(r["rate_ci_low"]), "high": 100 * float(r["rate_ci_high"])}
                for r in rows(root, "desk-benchmarks", "scores.csv")]
    return {"assets": ASSETS, "models": {**MODELS, **ADDED}, "facts": facts, "traffic": traffic, "windows": windows, "notes": notes,
            "coverage": coverage, "weather": weather, "worst": max(float(r["worst_realized_loss_cad"]) for r in book),
            "long": long, "longNote": long_note,
            "cad": [{"model": r["model"], "var": float(r["mean_var_cad"]), "es": float(r["mean_es_cad"])} for r in book]}


def render(root):
    data = json.dumps(payload(root), separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    template = (root / "scripts/site.html").read_text(encoding="utf-8")
    return template.replace("__REPO__", REPO).replace("__DATA__", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if docs/index.html is out of date")
    args = parser.parse_args()
    target, page = ROOT / "docs/index.html", render(ROOT)
    if args.check:
        if not target.is_file() or target.read_text(encoding="utf-8") != page:
            sys.exit("docs/index.html is out of date: run make site")
    else:
        target.write_text(page, encoding="utf-8", newline="\n")
    print(f"{'Checked' if args.check else 'Wrote'} {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
