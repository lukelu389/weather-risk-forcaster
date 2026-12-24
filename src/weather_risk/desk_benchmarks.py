"""Exploratory risk-desk benchmarks on the already used 2024-2025 period.

Adds four standard models the original study lacked, plus 97.5% risk and a
winter/summer split. Every setting is a textbook default fixed in
config/desk_benchmarks.json; nothing is tuned here. The evaluation period was
already consumed, so these results can motivate a new study but not confirm one.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import t as student_t

from .baseline_models import fit_garch, garch_variances
from .evaluation import coverage_tests, fz0_score, holm_adjust, moving_block_bootstrap
from .risk import empirical_var_es, gaussian_var_es
from .traffic_light import ASSETS, MODELS as ORIGINAL, rolling_counts, zone

ROOT = Path(__file__).resolve().parents[2]
NEW = {"historical_250": "Historical simulation, 250 days", "ewma": "EWMA (RiskMetrics, 0.94)",
       "garch_t": "GARCH, Student-t tail", "garch_fhs": "GARCH, filtered historical simulation"}
NAMES = {**ORIGINAL, **NEW}
SCORE_PAIRS = [("garch_t", "garch"), ("garch_fhs", "garch"), ("ewma", "garch"), ("historical_250", "historical")]
WEATHER_PAIRS = [("weather_variance", "seasonal_variance"), ("gru_weather", "gru_control"), ("ssm_weather", "ssm_control")]


def ewma_variance(values, decay):
    """Next-row RiskMetrics variance; an unavailable return leaves it unchanged."""
    if not 0 < decay < 1:
        raise ValueError("Decay must lie strictly between 0 and 1")
    values = np.asarray(values, dtype=float)
    finite = values[np.isfinite(values)]
    if not len(finite) or not np.any(finite):
        raise ValueError("EWMA needs at least one nonzero finite return")
    variance = float(np.mean(finite ** 2))
    for value in values:
        if np.isfinite(value):
            variance = decay * variance + (1 - decay) * value * value
    return variance


def fit_student_t(residuals):
    """Degrees of freedom of a unit-variance Student-t, by maximum likelihood.

    Second step after Gaussian QMLE. Residuals are rescaled to unit variance so
    that only tail shape is estimated here.
    """
    z = np.asarray(residuals, dtype=float)
    z = z[np.isfinite(z)]
    if len(z) < 20 or not np.any(z):
        raise ValueError("Student-t fit needs at least 20 finite residuals")
    z = z / np.sqrt(np.mean(z ** 2))

    def objective(log_excess):
        df = 2 + np.exp(log_excess)
        scale = np.sqrt((df - 2) / df)
        return -float(np.mean(student_t.logpdf(z / scale, df) - np.log(scale)))
    result = minimize_scalar(objective, bounds=(np.log(.05), np.log(200)), method="bounded")
    if not result.success:
        raise RuntimeError("Student-t fit did not converge")
    return float(2 + np.exp(result.x))


def student_t_var_es(sigma, df, confidence):
    """Loss VaR and ES for a zero-mean Student-t with standard deviation sigma."""
    if sigma <= 0 or df <= 2 or not 0 < confidence < 1:
        raise ValueError("Invalid Student-t risk input")
    q = student_t.ppf(confidence, df)
    scale = sigma * np.sqrt((df - 2) / df)
    es = student_t.pdf(q, df) / (1 - confidence) * (df + q * q) / (df - 1)
    return float(scale * q), float(scale * es)


def forecast(panel, dates, config):
    """Walk forward with the original label-availability rule and monthly fits.

    Returns forecasts and tail fits. Rebuilt GARCH and historical forecasts are
    included so they can be checked against the sealed run.
    """
    rows, fits = [], []
    for asset in ASSETS:
        group = panel.loc[panel.asset.eq(asset)].sort_values("date").reset_index(drop=True)
        y = group.target.to_numpy(dtype=float)
        month, params = None, None
        for i, row in enumerate(group.itertuples()):
            if row.date not in dates[asset]:
                continue
            origin = row.origin_at
            known = np.where((group.label_available_at <= origin).to_numpy() & np.isfinite(y) & (np.arange(len(y)) < i), y, np.nan)
            indices = np.flatnonzero(np.isfinite(known))
            stop = int(indices[-1] + 1)
            start = max(0, stop - config["train_window"])
            training = known[start:stop]
            finite = training[np.isfinite(training)]
            if len(finite) < config["minimum_train"]:
                raise ValueError(f"Insufficient matured labels: {asset} {row.date}")
            current = origin.tz_convert("America/Toronto").strftime("%Y-%m")
            if current != month:
                month, first, params = current, start, fit_garch(training)
                residuals = training / np.sqrt(garch_variances(training, params))
                residuals = residuals[np.isfinite(residuals)]
                df = fit_student_t(residuals)
                fits.append({"asset": asset, "month": month, "observations": len(residuals), "student_t_df": df,
                             "persistence": params["persistence"]})
            sigma = float(np.sqrt(garch_variances(known[first:i + 1], params)[-1]))
            ewma = float(np.sqrt(ewma_variance(known[start:i], config["ewma_decay"])))
            for confidence in config["confidences"]:
                tail = empirical_var_es(residuals.tolist(), confidence)
                risk = {"garch": gaussian_var_es(0., sigma, confidence),
                        "historical": empirical_var_es(finite.tolist(), confidence),
                        "historical_250": empirical_var_es(finite[-config["short_window"]:].tolist(), confidence),
                        "ewma": gaussian_var_es(0., ewma, confidence),
                        "garch_t": student_t_var_es(sigma, df, confidence),
                        "garch_fhs": (sigma * tail[0], sigma * tail[1])}
                rows += [{"asset": asset, "date": row.date, "model": model, "confidence": confidence,
                          "target": row.target, "var": var, "es": es} for model, (var, es) in risk.items()]
    return pd.DataFrame(rows), pd.DataFrame(fits)


def check_reproduction(rebuilt, original):
    """Largest relative VaR/ES gap between rebuilt and sealed forecasts."""
    keys = ["asset", "date", "model", "confidence"]
    both = rebuilt.merge(original[keys + ["var", "es"]], on=keys, suffixes=("", "_sealed"))
    if both.empty:
        raise ValueError("No overlapping sealed forecasts")
    gap = max(float((both[c] / both[c + "_sealed"] - 1).abs().max()) for c in ("var", "es"))
    if not gap < 1e-3:
        raise ValueError(f"Rebuilt forecasts do not match the sealed run: relative gap {gap:.2e}")
    return gap


def combine(original, rebuilt, config):
    """All thirteen models on one grid; derive the 97.5% level of saved Gaussians."""
    frames = [rebuilt.loc[rebuilt.model.isin(NEW)],
              original.loc[original.confidence.isin(config["confidences"]), ["asset", "date", "model", "confidence", "target", "var", "es"]],
              rebuilt.loc[rebuilt.model.eq("historical") & ~rebuilt.confidence.isin(original.confidence.unique())]]
    base = original.loc[original.confidence.eq(.99) & original.model.ne("historical")]
    for confidence in sorted(set(config["confidences"]) - set(original.confidence.unique())):
        z = [gaussian_var_es(m, np.sqrt(v), confidence) for m, v in zip(base["mean"], base.variance)]
        frames.append(base[["asset", "date", "model", "target"]].assign(
            confidence=confidence, var=[a for a, _ in z], es=[b for _, b in z]))
    return pd.concat(frames, ignore_index=True).sort_values(["asset", "confidence", "model", "date"])


def evaluate(forecasts, config):
    scores, losses, flags = [], {}, []
    options = {"block_length": config["bootstrap_block_length"], "replications": config["bootstrap_replications"],
               "seed": config["bootstrap_seed"], "min_observations": config["bootstrap_minimum_observations"]}
    for (asset, confidence), group in forecasts.groupby(["asset", "confidence"], sort=False):
        wide = {c: group.pivot(index="date", columns="model", values=c)[list(NAMES)] for c in ("target", "var", "es")}
        loss = -wide["target"]["garch"].to_numpy()
        common = np.isfinite(loss) & np.isfinite(wide["var"]).all(axis=1).to_numpy()
        loss = np.where(common, loss, np.nan)
        winter = wide["target"].index.month.isin(config["winter_months"])
        for model in NAMES:
            q, e = wide["var"][model].to_numpy(), wide["es"][model].to_numpy()
            test = coverage_tests(loss, np.where(common, q, np.nan), confidence)
            pinball = np.where(loss >= q, confidence * (loss - q), (1 - confidence) * (q - loss))
            losses[asset, confidence, model] = pinball, winter
            joint = fz0_score(loss, np.where(common, q, np.nan), np.where(e > 0, e, np.nan), confidence)
            hit = np.where(common, loss > q, False)
            result = {"asset": asset, "model": model, "added": model in NEW, "confidence": confidence,
                      "scored": test["observations"], "exceptions": test["exceedances"],
                      "expected": test["observations"] * (1 - confidence), "rate": test["exceedance_rate"],
                      "rate_ci_low": test["exact"]["ci_low"], "rate_ci_high": test["exact"]["ci_high"],
                      "exact_pvalue": test["exact"]["pvalue"], "independence_pvalue": test["independence"]["pvalue"],
                      "conditional_pvalue": test["conditional"]["pvalue"], "winter_scored": int((common & winter).sum()),
                      "winter_exceptions": int((hit & winter).sum()), "summer_scored": int((common & ~winter).sum()),
                      "summer_exceptions": int((hit & ~winter).sum()), "mean_quantile_loss": float(np.nanmean(pinball)),
                      "mean_fz0": float(np.nanmean(joint)), "mean_var": float(np.mean(q[common])), "mean_es": float(np.mean(e[common]))}
            if confidence == .99:
                days = [str(d.date()) for d in wide["target"].index[common]]
                worst = max(count for _, count in rolling_counts(list(zip(days, hit[common].astype(int).tolist()))))
                result.update(worst_window=worst, worst_zone=zone(worst)[0])
                flags += [{"asset": asset, "date": d, "model": model, "exception": int(h)} for d, h in zip(days, hit[common])]
            scores.append(result)
    paired = []
    for (asset, confidence) in dict.fromkeys((a, c) for a, c, _ in losses):
        plans = [("tail", p, "all") for p in SCORE_PAIRS] + [("weather", p, s) for p in WEATHER_PAIRS for s in ("winter", "summer")]
        for family, (candidate, reference), season in plans:
            first, winter = losses[asset, confidence, candidate]
            second = losses[asset, confidence, reference][0]
            keep = np.ones(len(first), dtype=bool) if season == "all" else winter if season == "winter" else ~winter
            boot = moving_block_bootstrap(np.where(keep, first - second, np.nan),
                                          key=f"desk|{asset}|{candidate}|{reference}|{confidence}|{season}", **options)
            scale = 100 / np.nanmean(np.where(keep, second, np.nan))
            paired.append({"family": family, "asset": asset, "candidate": candidate, "reference": reference, "season": season,
                           "confidence": confidence, "observations": boot["observations"], "change_pct": boot["mean"] * scale,
                           "ci_low_pct": boot["ci_low"] * scale, "ci_high_pct": boot["ci_high"] * scale, "pvalue": boot["pvalue"]})
    paired = pd.DataFrame(paired)
    paired["pvalue_holm"] = np.nan
    for _, index in paired.groupby("family").groups.items():
        paired.loc[index, "pvalue_holm"] = holm_adjust(paired.loc[index, "pvalue"])
    return pd.DataFrame(scores), paired, pd.DataFrame(flags)


def load(root, config):
    source = root / config["input_run"]
    for name, key in (("design_panel.csv", "design_panel_sha256"), ("forecasts.csv", "forecasts_sha256")):
        if not (source / name).is_file():
            raise FileNotFoundError(f"{name} is absent. The public repository omits provider-derived inputs; see docs/data-policy.md.")
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != config[key]:
            raise ValueError(f"{name} differs from the sealed evaluation run")
    panel = pd.read_csv(source / "design_panel.csv", parse_dates=["date"])
    for column in ("origin_at", "label_available_at"):
        panel[column] = pd.to_datetime(panel[column], utc=True)
    return panel, pd.read_csv(source / "forecasts.csv", parse_dates=["date"], low_memory=False)


def config():
    return json.loads((ROOT / "config/desk_benchmarks.json").read_text())


def run(settings):
    panel, original = load(ROOT, settings)
    dates = {a: set(g.date) for a, g in original.groupby("asset")}
    rebuilt, fits = forecast(panel, dates, settings)
    gap = check_reproduction(rebuilt, original)
    scores, paired, flags = evaluate(combine(original, rebuilt, settings), settings)
    return scores, paired, flags, fits, gap


def report(scores, paired, fits, config):
    def pick(asset, model, confidence):
        return scores.loc[scores.asset.eq(asset) & scores.model.eq(model) & scores.confidence.eq(confidence)].iloc[0]

    weather = paired.loc[paired.family.eq("weather")]
    significant = weather.loc[weather.pvalue_holm.lt(.05)]
    winter_gains = weather.loc[weather.season.eq("winter") & weather.pvalue_holm.lt(.05) & weather.change_pct.lt(0)]
    df = fits.groupby("asset").student_t_df.median()
    gas = "henry_hub_spot"
    lines = [
        "# Desk benchmarks and seasonal split", "",
        "**Exploratory: the 2024–2025 period was already used.** These results guide the next study and confirm nothing. "
        "All settings are standard defaults fixed in [the configuration](../../config/desk_benchmarks.json), with no tuning.", "",
        "## What was added", "",
        "- **Four models:** EWMA (RiskMetrics, decay 0.94), 250-day historical simulation, GARCH with a Student-t tail, "
        "and GARCH with filtered historical simulation (FHS).",
        "- **97.5% risk**, the ES level in the Basel market-risk rules.",
        "- **A winter/summer split** of the weather comparisons. Winter is November to March.", "",
        "The code first rebuilds the original GARCH and historical forecasts and checks them against the sealed run.", "",
        "## Findings", "",
        f"1. **Fatter tails do not fix gas.** Gas GARCH already overstates 99% risk, with {pick(gas, 'garch', .99).exceptions} exception "
        f"against {pick(gas, 'garch', .99).expected:.1f} expected. A Student-t tail (median {df[gas]:.1f} degrees of freedom) pushes it to "
        f"{pick(gas, 'garch_t', .99).exceptions} and raises mean 99% ES from {pick(gas, 'garch', .99).mean_es:.0f}% to "
        f"{pick(gas, 'garch_t', .99).mean_es:.0f}%. The variance forecast is the problem, not only the tail shape.",
        f"2. **EWMA is a serious benchmark.** At 97.5% it has {pick('canadian_basket', 'ewma', .975).exceptions}, {pick(gas, 'ewma', .975).exceptions} and "
        f"{pick('wti_spot', 'ewma', .975).exceptions} exceptions for equities, gas and oil, against about 12 expected each. At 99% it tends to understate risk: "
        f"{pick('canadian_basket', 'ewma', .99).exceptions}, {pick(gas, 'ewma', .99).exceptions} and {pick('wti_spot', 'ewma', .99).exceptions} against about 5.",
        f"3. **Weather does not help in winter either.** {len(winter_gains)} of {int(weather.season.eq('winter').sum())} winter comparisons show a significant gain. "
        f"The only significant weather effects ({len(significant)} of {len(weather)}) are losses: the gas regression gets worse in summer.", "",
        "## Exceptions by model", "", "Each cell is observed exceptions, with the expected count in the column heading.", ""]
    for asset, name in ASSETS.items():
        sizes = {c: pick(asset, "garch", c).expected for c in config["confidences"]}
        lines += [f"### {name}", "", "| Model | " + " | ".join(f"{100 * c:g}% (expect {n:.1f})" for c, n in sizes.items())
                  + " | Quantile loss, 97.5% | Mean ES, 97.5% | Worst window, 99% |", "|---|" + "---:|" * (len(sizes) + 3)]
        for model, label in NAMES.items():
            cells = [str(pick(asset, model, c).exceptions) for c in sizes]
            mid, last = pick(asset, model, .975), pick(asset, model, .99)
            lines.append(f"| {label}{' (added)' if model in NEW else ''} | " + " | ".join(cells)
                         + f" | {mid.mean_quantile_loss:.3f} | {mid.mean_es:.2f} | {int(last.worst_window)} ({last.worst_zone}) |")
        lines.append("")
    lines += ["ES and quantile loss use the asset's own units: percent for gas and equities, USD per barrel for oil.", "",
              "## Weather effect by season", "",
              "Change in 97.5% quantile loss from adding weather. Negative favors weather.", "",
              "| Asset | Model pair | Winter | Summer |", "|---|---|---:|---:|"]
    for asset, name in ASSETS.items():
        for candidate, reference in WEATHER_PAIRS:
            cells = []
            for season in ("winter", "summer"):
                r = weather.loc[weather.asset.eq(asset) & weather.candidate.eq(candidate) & weather.season.eq(season) & weather.confidence.eq(.975)].iloc[0]
                cells.append(f"{r.change_pct:+.1f}% ({r.ci_low_pct:+.1f} to {r.ci_high_pct:+.1f}){'*' if r.pvalue_holm < .05 else ''}")
            lines.append(f"| {name} | {NAMES[reference]} | {cells[0]} | {cells[1]} |")
    return "\n".join(lines + ["", f"Brackets are 95% block-bootstrap intervals for each comparison alone. * marks a Holm-adjusted p-value below 0.05 in this "
                              f"exploratory family of {len(weather)}.", "",
                              "## Why GARCH and GJR-GARCH look identical", "",
                              "They are separate models, and the asymmetry works for equities. The code requires the asymmetry term to be zero or positive, "
                              "meaning only price falls may add extra volatility. In the final period the estimate sits at that zero limit in all 25 monthly gas fits "
                              "and 22 of 25 oil fits, so GJR-GARCH reduces to GARCH. For equities it is positive in all 25, averaging 0.21. "
                              "Allowing a negative term, where price rises add volatility, is a natural test for gas in a new study.", ""])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=ROOT / "reports/desk-benchmarks")
    args = parser.parse_args(argv)
    scores, paired, flags, fits, gap = run(config())
    args.output.mkdir(parents=True, exist_ok=True)
    tables = {"scores.csv": scores, "paired_comparisons.csv": paired, "exceptions_99.csv": flags, "tail_fits.csv": fits}
    for name, frame in tables.items():
        frame.to_csv(args.output / name, index=False, float_format="%.10g", lineterminator="\n")
    (args.output / "desk_benchmarks_report.md").write_text(report(scores, paired, fits, config()), encoding="utf-8")
    tables = [*tables, "desk_benchmarks_report.md"]
    manifest = {"manifest_kind": "published_subset", "artifact_root": "manifest_directory", "status": "passed",
                "scope": "Exploratory benchmarks on the consumed 2024-2025 period; no confirmatory claim.",
                "config_sha256": hashlib.sha256((ROOT / "config/desk_benchmarks.json").read_bytes()).hexdigest(),
                "maximum_relative_gap_to_sealed_forecasts": float(f"{gap:.3g}"),
                "artifacts": {name: hashlib.sha256((args.output / name).read_bytes()).hexdigest() for name in tables}}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"Wrote {args.output}; largest gap to sealed forecasts {gap:.1e}")


if __name__ == "__main__":
    main()
