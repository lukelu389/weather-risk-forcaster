"""Basel-style traffic-light backtest of the published 99% VaR exceptions.

Counts exceptions in every rolling window of 250 scored observations and maps
the count to the zones and multipliers in Table 1 of the Basel Framework,
MAR32 (https://www.bis.org/basel_framework/chapter/MAR/32.htm).

This is a post-exposure, descriptive reading of saved exception flags. It fits
no model and adds no hypothesis test. It borrows the supervisory yardstick; it
is not a regulatory backtest (see the generated report for the differences).
Standard library only.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from math import comb
from pathlib import Path

WINDOW = 250
CONFIDENCE = "0.99"
ASSETS = {"henry_hub_spot": "Henry Hub gas", "wti_spot": "WTI crude",
          "canadian_basket": "Canadian equity basket"}
MODELS = {"historical": "Historical simulation", "garch": "GARCH", "gjr_garch": "GJR-GARCH",
          "seasonal_variance": "Seasonal regression", "weather_variance": "Seasonal regression + weather",
          "gru_control": "GRU", "gru_weather": "GRU + weather",
          "ssm_control": "State-space", "ssm_weather": "State-space + weather"}
_AMBER_MULTIPLIERS = {5: 1.70, 6: 1.76, 7: 1.83, 8: 1.88, 9: 1.92}


def zone(exceptions):
    """Zone and capital multiplier for a count over 250 observations at 99% VaR."""
    if isinstance(exceptions, bool) or not isinstance(exceptions, int) or exceptions < 0:
        raise ValueError("Exception count must be a nonnegative integer")
    if exceptions <= 4:
        return "green", 1.50
    if exceptions <= 9:
        return "amber", _AMBER_MULTIPLIERS[exceptions]
    return "red", 2.00


def rolling_counts(events, window=WINDOW):
    """[(window end date, count)] for each full window of (date, 0/1) events."""
    if window < 1:
        raise ValueError("Window must be positive")
    if any(flag not in (0, 1) for _, flag in events):
        raise ValueError("Exception flags must be 0 or 1")
    if any(a[0] >= b[0] for a, b in zip(events, events[1:])):
        raise ValueError("Events must be strictly ordered by date")
    result, count = [], 0
    for i, (stamp, flag) in enumerate(events):
        count += flag
        if i >= window:
            count -= events[i - window][1]
        if i >= window - 1:
            result.append((stamp, count))
    return result


def green_probability(window=WINDOW, tail=.01):
    """Chance that a correct model with independent exceptions stays green."""
    return sum(comb(window, k) * tail**k * (1 - tail)**(window - k) for k in range(5))


def load_events(path):
    """Scored 99% events by (asset, model); unavailable outcomes are excluded."""
    groups = {(a, m): [] for a in ASSETS for m in MODELS}
    with gzip.open(path, "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["confidence"] == CONFIDENCE and row["valid"] == "1":
                groups[row["asset"], row["model"]].append((row["date"], int(row["exception"])))
    return groups


def summarize(groups):
    summary, rolling = [], []
    for (asset, model), events in groups.items():
        counts = rolling_counts(events)
        if not counts:
            raise ValueError(f"Fewer than {WINDOW} scored observations: {asset} {model}")
        # Earliest window that reaches the maximum, so ties are deterministic.
        worst_date, worst = max(counts, key=lambda item: item[1])
        last_date, last = counts[-1]
        zones = [zone(count)[0] for _, count in counts]
        summary.append({
            "asset": asset, "model": model, "scored_observations": len(events),
            "exceptions": sum(flag for _, flag in events), "windows": len(counts),
            "worst_exceptions": worst, "worst_zone": zone(worst)[0],
            "worst_multiplier": f"{zone(worst)[1]:.2f}", "worst_first_reached": worst_date,
            "last_exceptions": last, "last_zone": zone(last)[0], "last_window_end": last_date,
            **{f"{name}_share": f"{zones.count(name) / len(zones):.4f}" for name in ("green", "amber", "red")}})
        rolling += [{"asset": asset, "model": model, "window_end": stamp, "exceptions": count,
                     "zone": zone(count)[0]} for stamp, count in counts]
    return summary, rolling


def _csv(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def figure(summary):
    """Worst-window table as SVG. Zones carry a word as well as a colour."""
    colours = {"green": ("#dff0e3", "#0b5a2a"), "amber": ("#fdebc8", "#6b4200"), "red": ("#f8d3d0", "#8a1512")}
    cells = {(r["asset"], r["model"]): r for r in summary}
    left, top, width, height = 232, 92, 176, 34
    total_w, total_h = left + 3 * width + 20, top + 9 * height + 44
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" width="{total_w}" height="{total_h}" '
           'font-family="system-ui,-apple-system,Segoe UI,Helvetica,Arial,sans-serif" role="img" aria-labelledby="t">',
           '<title id="t">Most 99% VaR exceptions in any 250-observation window, by model and asset</title>',
           f'<rect width="{total_w}" height="{total_h}" fill="#ffffff"/>',
           '<text x="20" y="30" font-size="17" font-weight="600" fill="#14202b">Most 99% VaR exceptions in any 250-observation window, 2024–2025</text>',
           '<text x="20" y="51" font-size="13" fill="#52606d">A correct model expects 2.5. Basel zones: green 0–4, amber 5–9, red 10 or more.</text>']
    for j, name in enumerate(ASSETS.values()):
        out.append(f'<text x="{left + j * width + width / 2:g}" y="{top - 11}" font-size="13" font-weight="600" text-anchor="middle" fill="#14202b">{name}</text>')
    for i, (model, name) in enumerate(MODELS.items()):
        y = top + i * height
        out.append(f'<text x="20" y="{y + 21}" font-size="13" fill="#14202b">{name}</text>')
        for j, asset in enumerate(ASSETS):
            row = cells[asset, model]
            fill, ink = colours[row["worst_zone"]]
            x = left + j * width
            out.append(f'<rect x="{x + 1}" y="{y + 1}" width="{width - 2}" height="{height - 2}" rx="3" fill="{fill}"/>'
                       f'<text x="{x + width / 2:g}" y="{y + 22}" font-size="13" text-anchor="middle" fill="{ink}">'
                       f'<tspan font-weight="700">{row["worst_exceptions"]}</tspan>  {row["worst_zone"]}</text>')
    out.append(f'<text x="20" y="{total_h - 16}" font-size="12" fill="#52606d">Descriptive, computed after the evaluation from published exception flags. Not a regulatory backtest.</text></svg>')
    return "\n".join(out) + "\n"


def report(summary):
    tally = {name: sum(r["worst_zone"] == name for r in summary) for name in ("green", "amber", "red")}
    last_green = sum(r["last_zone"] == "green" for r in summary)
    lines = [
        "# Basel-style traffic-light backtest", "",
        "How would a bank's market-risk team read these VaR models? This report counts 99% VaR exceptions in every "
        f"rolling window of {WINDOW} scored observations and applies the zones in "
        "[Basel MAR32, Table 1](https://www.bis.org/basel_framework/chapter/MAR/32.htm).", "",
        "![Worst-window result by model and asset](worst_window.svg)", "",
        "## Findings", "",
        f"- **Worst window:** {tally['green']} of {len(summary)} model/asset pairs never leave green, {tally['amber']} reach amber "
        f"and {tally['red']} reach red. Every red result is Henry Hub gas.",
        f"- **Last window:** {last_green} of {len(summary)} pairs are green. A single year-end snapshot would have hidden every red episode.",
        "- **Weather:** in gas, adding weather raises the worst-window count of both sequence models "
        "(GRU 10 to 13, state-space 8 to 19) and lowers the regression's (3 to 2).",
        "- **Green is not the same as accurate:** the zones only penalise too many exceptions. Gas GARCH has 1 exception in 477 "
        "observations against 4.77 expected. It passes, yet it overstates risk, which could tie up capital.", "",
        "## All results", "",
        "| Asset | Model | Exceptions / scored | Worst window | Multiplier | First reached | Last window | Windows in red |",
        "|---|---|---:|---:|---:|---|---:|---:|"]
    for r in summary:
        lines.append(f"| {ASSETS[r['asset']]} | {MODELS[r['model']]} | {r['exceptions']} / {r['scored_observations']} | "
                     f"{r['worst_exceptions']} ({r['worst_zone']}) | {r['worst_multiplier']} | {r['worst_first_reached']} | "
                     f"{r['last_exceptions']} ({r['last_zone']}) | {100 * float(r['red_share']):.0f}% |")
    lines += ["", "## How to read it", "",
        "The multiplier scales a bank's modelled market-risk capital: 1.50 in green, rising to 2.00 in red, one third higher. "
        "It is shown for context. No capital figure is calculated here.", "",
        f"A correct model with independent exceptions stays green in a given window with probability {100 * green_probability():.1f}%, "
        "so an occasional amber result is expected. Overlapping windows share most of their data and are not separate tests.", "",
        "## Differences from a regulatory backtest", "",
        "- **Timing:** this analysis was added after the final evaluation. It selects no model and leaves the original results unchanged.",
        "- **Scope:** Basel tests bank-wide trading P&L, both actual and hypothetical. These are single benchmarks and one equity basket.",
        "- **Horizon:** Basel uses one-day VaR. Here an observation can span up to four calendar days.",
        "- **Missing outcomes:** Basel counts them as exceptions. Here they are excluded, as in the original evaluation.",
        "- **Input:** exception flags are published, but the prices and forecasts behind them are not. See the [evidence notes](../../evidence/README.md).", "",
        "Rebuild with `make traffic-light`. It needs only the Python standard library.", ""]
    return "\n".join(lines)


def build(root):
    """Return {file name: text} for every published artifact, manifest included."""
    evidence = root / "evidence/coverage-events.csv.gz"
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    pinned = json.loads((root / "evidence/manifest.json").read_text())["artifacts"]
    if digest != pinned["evidence/coverage-events.csv.gz"]:
        raise ValueError("Exception evidence differs from its published digest")
    summary, rolling = summarize(load_events(evidence))
    files = {"summary.csv": _csv(summary), "rolling.csv": _csv(rolling),
             "worst_window.svg": figure(summary), "traffic_light_report.md": report(summary)}
    manifest = {"manifest_kind": "published_subset", "artifact_root": "manifest_directory", "status": "passed",
                "scope": "Post-exposure descriptive backtest of published exception flags; no model fitting or new tests.",
                "source_sha256": {"evidence/coverage-events.csv.gz": digest},
                "artifacts": {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}}
    files["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    out = args.root / "reports/traffic-light"
    out.mkdir(parents=True, exist_ok=True)
    for name, text in build(args.root).items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
