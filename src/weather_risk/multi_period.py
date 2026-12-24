"""Multi-period weather study. The plan is docs/multi-period-protocol.md.

One primary hypothesis on 2009-2017 Henry Hub gas; everything else is
secondary. Inputs are the private 2000-2025 snapshot; only derived tables are
published.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline_models import fit_garch, garch_variances
from .baselines import target_availability
from .desk_benchmarks import ewma_variance, fit_student_t, student_t_var_es
from .eda_core import make_targets
from .evaluation import coverage_tests, fz0_score, holm_adjust, moving_block_bootstrap, stable_seed
from .risk import empirical_var_es, gaussian_var_es
from .traffic_light import ASSETS, rolling_counts, zone

ROOT = Path(__file__).resolve().parents[2]
CITIES = ("us_chicago", "us_new_york", "us_houston")
SEASON = ["annual_sin", "annual_cos"]
WEATHER = ["hdd", "cdd", "hdd_anomaly", "cdd_anomaly"]
SAME_DAY = [f"same_day_{name}" for name in WEATHER]
# Models in a group are fitted on identical rows: those with every group input.
GROUPS = {"main": {"control": [], "weather": WEATHER, "same_day_weather": SAME_DAY},
          "storage": {"weather_storage_rows": WEATHER, "weather_storage": WEATHER + ["storage_surprise"]}}
CORE = ["historical_250", "ewma", "garch", "garch_t", "garch_fhs", "control", "weather"]
NAMES = {"historical_250": "Historical, 250 days", "ewma": "EWMA", "garch": "GARCH", "garch_t": "GARCH, Student-t",
         "garch_fhs": "GARCH, FHS", "control": "Control", "weather": "Control + weather",
         "weather_storage": "Control + weather + storage", "same_day_weather": "Control + same-day weather",
         "weather_storage_rows": "Control + weather, same rows as storage"}


def fit_log_linear(X, y, ridge=1.0, iterations=100):
    """Gaussian quasi-likelihood fit of variance = exp(a + b'z), ridge on b.

    The objective is convex. Newton steps are halved until it falls. Columns are
    standardized with training statistics; constant columns get zero weight.
    """
    X, y = np.asarray(X, dtype=float), np.asarray(y, dtype=float)
    if X.ndim != 2 or len(X) != len(y) or not np.isfinite(X).all() or not np.isfinite(y).all() or not np.any(y):
        raise ValueError("Log-linear fit needs aligned finite inputs and a nonzero target")
    low, high, center, spread = X.min(0), X.max(0), X.mean(0), X.std(0)
    spread = np.where(spread > 1e-12, spread, np.inf)
    Z = np.column_stack((np.ones(len(X)), (X - center) / spread))
    scale = float(np.mean(y ** 2))
    square = y ** 2 / scale
    penalty = np.r_[0., np.full(X.shape[1], ridge)]

    def objective(b):
        eta = np.clip(Z @ b, -50, 50)
        return .5 * float(np.sum(eta + square * np.exp(-eta))) + .5 * float(penalty @ (b * b))
    beta, value = np.zeros(Z.shape[1]), objective(np.zeros(Z.shape[1]))
    for _ in range(iterations):
        weight = square * np.exp(-np.clip(Z @ beta, -50, 50))
        gradient = .5 * Z.T @ (1 - weight) + penalty * beta
        if np.max(np.abs(gradient)) < 1e-7 * len(y):
            break
        step = np.linalg.solve(.5 * (Z * weight[:, None]).T @ Z + np.diag(penalty + 1e-9), gradient)
        rate = 1.
        while rate > 1e-10 and not objective(beta - rate * step) < value:
            rate /= 2
        if rate <= 1e-10:
            break
        beta = beta - rate * step
        value = objective(beta)
    else:
        raise RuntimeError("Log-linear variance fit did not converge")
    if np.max(np.abs(gradient)) > 1e-4 * len(y):
        raise RuntimeError("Log-linear variance fit stopped away from the optimum")
    return {"beta": beta, "low": low, "high": high, "center": center, "spread": spread, "scale": scale}


def predict_log_linear(X, fit):
    X = np.clip(np.atleast_2d(np.asarray(X, dtype=float)), fit["low"], fit["high"])
    return fit["scale"] * np.exp(fit["beta"][0] + (X - fit["center"]) / fit["spread"] @ fit["beta"][1:])


def weather_table(observations, config):
    """Daily city-average degree days and anomalies against earlier years only."""
    daily = pd.DataFrame({kind: pd.concat(
        [observations.loc[observations.series_id.eq(f"{city}_{kind}18")].set_index("observation_date").value for city in CITIES],
        axis=1).mean(axis=1, skipna=False) for kind in ("hdd", "cdd")}).asfreq("D")
    offset = config["normal_days"]
    for kind in ("hdd", "cdd"):
        centered = daily[kind].rolling(2 * offset + 1, center=True, min_periods=offset + 1).mean()
        normal = pd.Series(np.nan, index=daily.index)
        for day in daily.index:
            past = [centered.get(day - pd.DateOffset(years=k), np.nan) for k in range(1, day.year - daily.index[0].year + 1)]
            past = [v for v in past if np.isfinite(v)]
            if len(past) >= config["normal_minimum_years"]:
                normal[day] = np.mean(past)
        daily[f"{kind}_anomaly"] = daily[kind] - normal
    return daily


def storage_table(observations):
    """Weekly change minus the mean change 52, 104 and 156 weeks earlier."""
    rows = observations.loc[observations.series_id.eq("us_gas_storage")].sort_values("observation_date")
    if rows.observation_date.diff().dt.days.dropna().ne(7).any():
        raise ValueError("Storage observations are not weekly")
    change = rows.value.diff()
    normal = pd.concat([change.shift(52 * k) for k in (1, 2, 3)], axis=1).mean(axis=1, skipna=False)
    return pd.DataFrame({"available_at": rows.available_at.to_numpy(), "storage_surprise": (change - normal).to_numpy()})


def build_panel(observations, specs, config, lag_days):
    """Targets, label availability and forecast-time inputs for all assets."""
    observations = observations.copy()
    prices = observations.series_id.isin([s["series_id"] for s in specs])
    local = observations.loc[prices, "observation_date"] + pd.Timedelta(days=lag_days, hours=18)
    observations.loc[prices, "available_at"] = local.dt.tz_localize("America/Toronto").dt.tz_convert("UTC")
    targets = make_targets(observations, specs, 4)
    panel = target_availability(observations, targets, specs)
    panel = panel.loc[panel.asset.isin(ASSETS)].sort_values(["asset", "date"]).reset_index(drop=True)
    daily = weather_table(observations, config)
    smooth = daily.rolling(config["weather_days"], min_periods=config["weather_days"]).mean()
    smooth.index = (smooth.index + pd.Timedelta(days=2, hours=12)).tz_localize("America/New_York").tz_convert("UTC")
    storage = storage_table(observations)
    order = panel.dropna(subset=["origin_at"]).sort_values("origin_at")[["origin_at"]].reset_index()
    order["origin_at"] = order.origin_at.astype("datetime64[ns, UTC]")
    smooth = smooth.rename_axis("available_at").reset_index()
    smooth["available_at"] = smooth.available_at.astype("datetime64[ns, UTC]")
    storage["available_at"] = pd.to_datetime(storage.available_at, utc=True).astype("datetime64[ns, UTC]")
    for table, tolerance in ((smooth, 7), (storage, 14)):
        joined = pd.merge_asof(order, table, left_on="origin_at", right_on="available_at", tolerance=pd.Timedelta(days=tolerance))
        for column in table.columns.drop("available_at"):
            panel.loc[joined["index"], column] = joined[column].to_numpy()
    for name in WEATHER:
        panel[f"same_day_{name}"] = daily[name].reindex(panel.date).to_numpy()
    toronto = panel.origin_at.dt.tz_convert("America/Toronto")
    angle = 2 * np.pi * (toronto.dt.dayofyear - 1) / 365.25
    panel["annual_sin"], panel["annual_cos"] = np.sin(angle), np.cos(angle)
    lags = [f"log_square_{h}" for h in config["horizons"]]
    for asset, group in panel.groupby("asset"):
        y, available, origin = group.target.to_numpy(), group.label_available_at, group.origin_at
        values = np.full((len(group), len(lags)), np.nan)
        for i in range(len(group)):
            known = known_rows(y, available, origin, i)
            recent = y[known]
            if len(recent) >= max(config["horizons"]):
                values[i] = [np.log(max(np.mean(recent[-h:] ** 2), 1e-12)) for h in config["horizons"]]
        panel.loc[group.index, lags] = values
    return panel


def known_rows(y, available, origin, i, window=250):
    """Positions before i whose returns were usable at origin i.

    Labels mature in date order apart from missing rows, so scanning a recent
    window is enough for inputs; fits scan the full training window.
    """
    if pd.isna(origin.iloc[i]):
        return np.array([], dtype=int)
    start = max(0, i - window)
    ok = (available.iloc[start:i] <= origin.iloc[i]).to_numpy() & np.isfinite(y[start:i])
    return start + np.flatnonzero(ok)


def forecast_asset(asset, group, config, end):
    """Walk forward for one asset; returns rows of VaR and ES by model."""
    group = group.sort_values("date").reset_index(drop=True)
    y, available, origins = group.target.to_numpy(dtype=float), group.label_available_at, group.origin_at
    base = [f"log_square_{h}" for h in config["horizons"]] + SEASON
    matrices = {m: group[base + extra].to_numpy(dtype=float) for models in GROUPS.values() for m, extra in models.items()}
    complete = {name: np.logical_and.reduce([np.isfinite(matrices[m]).all(axis=1) for m in models]) for name, models in GROUPS.items()}
    rows, month = [], None
    for i, row in enumerate(group.itertuples()):
        if not pd.Timestamp(config["test_start"][asset]) <= row.date <= pd.Timestamp(end) or pd.isna(row.origin_at):
            continue
        known = known_rows(y, available, origins, i, window=config["train_window"] + 30)
        if len(known) < config["minimum_train"]:
            raise ValueError(f"Insufficient usable returns: {asset} {row.date.date()}")
        stop = int(known[-1]) + 1
        start = max(0, stop - config["train_window"])
        every, known = known, known[known >= start]
        path = np.full(i + 1 - start, np.nan)
        path[known - start] = y[known]
        current = row.origin_at.tz_convert("America/Toronto").strftime("%Y-%m")
        if current != month:
            month, first = current, start
            training = path[:stop - start]
            garch = fit_garch(training)
            residuals = training / np.sqrt(garch_variances(training, garch))
            residuals = residuals[np.isfinite(residuals)]
            df, fits = fit_student_t(residuals), {}
            for name, models in GROUPS.items():
                if name == "storage" and (asset != "henry_hub_spot" or row.date < pd.Timestamp(config["storage_start"])):
                    continue
                usable = known[complete[name][known]]
                if len(usable) < config["minimum_train"]:
                    raise ValueError(f"Insufficient complete inputs: {asset} {name} {row.date.date()}")
                for model in models:
                    X = matrices[model][usable]
                    fit = fit_log_linear(X, y[usable], config["ridge"])
                    fits[model] = fit, y[usable] / np.sqrt(predict_log_linear(X, fit))
        lengthened = np.full(i + 1 - first, np.nan)
        lengthened[every[every >= first] - first] = y[every[every >= first]]
        sigma = float(np.sqrt(garch_variances(lengthened, garch)[-1]))
        ewma = float(np.sqrt(ewma_variance(path[:-1], config["ewma_decay"])))
        recent = y[known][-config["short_window"]:].tolist()
        scales = {m: float(np.sqrt(predict_log_linear(matrices[m][i], fit)[0])) if np.isfinite(matrices[m][i]).all() else np.nan
                  for m, (fit, _) in fits.items()}
        for confidence in config["confidences"]:
            tail = empirical_var_es(residuals.tolist(), confidence)
            risk = {"historical_250": empirical_var_es(recent, confidence), "ewma": gaussian_var_es(0., ewma, confidence),
                    "garch": gaussian_var_es(0., sigma, confidence), "garch_t": student_t_var_es(sigma, df, confidence),
                    "garch_fhs": (sigma * tail[0], sigma * tail[1])}
            for model, scale in scales.items():
                q, e = empirical_var_es(fits[model][1].tolist(), confidence)
                risk[model] = scale * q, scale * e
            rows += [(asset, row.date, model, confidence, row.target, var, es) for model, (var, es) in risk.items()]
    return pd.DataFrame(rows, columns=["asset", "date", "model", "confidence", "target", "var", "es"])


def forecast(panel, config, end, assets=tuple(ASSETS)):
    with ProcessPoolExecutor(max_workers=len(assets)) as pool:
        jobs = [pool.submit(forecast_asset, a, panel.loc[panel.asset.eq(a)], config, end) for a in assets]
        return pd.concat([job.result() for job in jobs], ignore_index=True)


def diebold_mariano(difference, lags=20):
    """Mean loss difference over its Newey-West standard error, gaps removed."""
    d = np.asarray(difference, dtype=float)
    d = d[np.isfinite(d)]
    if len(d) <= lags or np.ptp(d) == 0:
        raise ValueError("Diebold-Mariano needs a varying series longer than the lag length")
    centered = d - d.mean()
    variance = centered @ centered / len(d)
    for k in range(1, lags + 1):
        variance += 2 * (1 - k / (lags + 1)) * (centered[k:] @ centered[:-k]) / len(d)
    return float(d.mean() / np.sqrt(variance / len(d)))


def model_confidence_set(losses, *, level=.10, block_length=20, replications=5000, seed=1729):
    """Hansen-Lunde-Nason T-max elimination. Returns {model: MCS p-value}.

    Models with a p-value at or above ``level`` form the confidence set.
    """
    data = losses.dropna()
    if len(data) < block_length or data.shape[1] < 2:
        raise ValueError("Model confidence set needs at least two models and one block")
    rng = np.random.default_rng(seed)
    count = int(np.ceil(len(data) / block_length))
    starts = rng.integers(0, len(data) - block_length + 1, size=(replications, count))
    # Block sums from cumulative sums; the last block may be cut short.
    cumulative = np.vstack((np.zeros(data.shape[1]), np.cumsum(data.to_numpy(), axis=0)))
    last = len(data) - (count - 1) * block_length
    sums = sum(cumulative[starts[:, j] + (block_length if j < count - 1 else last)] - cumulative[starts[:, j]] for j in range(count))
    boot = sums / len(data) - data.mean().to_numpy()
    names, active, result, running = list(data.columns), list(range(data.shape[1])), {}, 0.
    mean = data.mean().to_numpy()
    while len(active) > 1:
        gap = mean[active] - mean[active].mean()
        spread = boot[:, active] - boot[:, active].mean(axis=1, keepdims=True)
        error = np.sqrt(np.mean(spread ** 2, axis=0))
        if np.any(error == 0):
            raise ValueError("Model confidence set received identical loss series")
        statistic = gap / error
        running = max(running, float(np.mean((spread / error).max(axis=1) >= statistic.max())))
        worst = active[int(np.argmax(statistic))]
        result[names[worst]] = running
        active.remove(worst)
    result[names[active[0]]] = 1.
    return result


def grid(forecasts, asset, confidence, models, start, end):
    """Losses, risk and FZ0 on dates where every listed model is available."""
    part = forecasts.loc[forecasts.asset.eq(asset) & forecasts.confidence.eq(confidence)
                         & forecasts.model.isin(models) & forecasts.date.between(start, end)]
    wide = {c: part.pivot(index="date", columns="model", values=c)[models] for c in ("var", "es", "target")}
    loss = -wide["target"][models[0]].to_numpy()
    valid = np.isfinite(loss) & np.isfinite(wide["var"]).all(axis=1).to_numpy() & (wide["es"] > 0).all(axis=1).to_numpy()
    loss = np.where(valid, loss, np.nan)
    score = pd.DataFrame({m: fz0_score(loss, np.where(valid, wide["var"][m], np.nan), np.where(valid, wide["es"][m], np.nan), confidence)
                          for m in models}, index=wide["var"].index)
    return loss, wide["var"], wide["es"], score


def compare(score, candidate, reference, keep, key, config):
    difference = np.where(keep, score[candidate] - score[reference], np.nan)
    boot = moving_block_bootstrap(difference, key=key, block_length=config["bootstrap_block_length"],
                                  replications=config["bootstrap_replications"], seed=config["bootstrap_seed"],
                                  min_observations=config["bootstrap_minimum_observations"])
    return {"candidate": candidate, "reference": reference, "observations": boot["observations"], "difference": boot["mean"],
            "ci_low": boot["ci_low"], "ci_high": boot["ci_high"], "pvalue": boot["pvalue"],
            "dm_statistic": diebold_mariano(difference) if boot["available"] else None}


def evaluate(forecasts, config):
    """Scores, comparisons and confidence sets for the test and seen periods."""
    scores, comparisons, sets = [], [], []
    day = pd.Timedelta(days=1)
    for asset in ASSETS:
        test = pd.Timestamp(config["test_start"][asset]), pd.Timestamp(config["test_end"])
        periods = {"test": test, "seen": (test[1] + day, pd.Timestamp(config["seen_end"]))}
        for period, (start, end) in periods.items():
            if not forecasts.loc[forecasts.asset.eq(asset), "date"].ge(start).any():
                continue
            for confidence in config["confidences"]:
                models = CORE + ["same_day_weather"]
                loss, var, es, score = grid(forecasts, asset, confidence, models, start, end)
                index, scored = score.index, np.isfinite(loss)
                slices = {"all": np.ones(len(index), dtype=bool)}
                slices["winter"] = index.month.isin(config["winter_months"])
                slices["summer"] = ~slices["winter"]
                for name, (first, last) in config["regimes"].items():
                    if (inside := (index >= first) & (index <= last)).any():
                        slices[name] = inside
                for name, keep in slices.items():
                    if (scored & keep).sum() < config["bootstrap_minimum_observations"]:
                        continue
                    for model in models:
                        test_result = coverage_tests(np.where(keep, loss, np.nan), var[model].to_numpy(), confidence)
                        item = {"asset": asset, "period": period, "slice": name, "confidence": confidence, "model": model,
                                "scored": test_result["observations"], "exceptions": test_result["exceedances"],
                                "expected": test_result["observations"] * (1 - confidence),
                                "exact_pvalue": test_result["exact"]["pvalue"], "independence_pvalue": test_result["independence"]["pvalue"],
                                "conditional_pvalue": test_result["conditional"]["pvalue"],
                                "mean_fz0": float(score.loc[keep, model].mean()), "mean_es": float(es.loc[scored & keep, model].mean())}
                        if confidence == .99 and name == "all":
                            hits = [(str(d.date()), int(l > q)) for d, l, q in zip(index[scored], loss[scored], var[model][scored])]
                            counts = [c for _, c in rolling_counts(hits)]
                            if counts:
                                item.update(worst_window=max(counts), worst_zone=zone(max(counts))[0],
                                            green_share=float(np.mean([c <= 4 for c in counts])))
                        scores.append(item)
                    for candidate, reference in (("weather", "control"), ("same_day_weather", "control")):
                        if candidate == "same_day_weather" and name != "all":
                            continue
                        comparisons.append({"asset": asset, "period": period, "slice": name, "confidence": confidence,
                                            **compare(score, candidate, reference, keep, f"{asset}|{period}|{name}|{confidence}|{candidate}", config)})
                if confidence == config["primary_confidence"]:
                    values = model_confidence_set(score[CORE], level=config["mcs_level"], block_length=config["bootstrap_block_length"],
                                                  replications=config["mcs_replications"], seed=stable_seed(config["bootstrap_seed"], f"mcs|{asset}|{period}"))
                    sets += [{"asset": asset, "period": period, "model": m, "mcs_pvalue": p, "in_set": p >= config["mcs_level"]}
                             for m, p in values.items()]
                if asset == "henry_hub_spot" and period == "test":
                    begin = pd.Timestamp(config["storage_start"])
                    _, _, _, extra = grid(forecasts, asset, confidence, ["weather_storage_rows", "weather_storage"], begin, end)
                    comparisons.append({"asset": asset, "period": period, "slice": "2014-2017", "confidence": confidence,
                                        **compare(extra, "weather_storage", "weather_storage_rows", np.ones(len(extra), dtype=bool), f"storage|{confidence}", config)})
    comparisons = pd.DataFrame(comparisons)
    primary = (comparisons.asset.eq("henry_hub_spot") & comparisons.period.eq("test") & comparisons.slice.eq("all")
               & comparisons.confidence.eq(config["primary_confidence"]) & comparisons.candidate.eq("weather"))
    if primary.sum() != 1:
        raise ValueError("Expected exactly one primary comparison")
    comparisons["role"] = np.where(primary, "primary", np.where(comparisons.period.eq("test"), "secondary", "descriptive"))
    comparisons["pvalue_holm"] = np.nan
    secondary = comparisons.role.eq("secondary")
    comparisons.loc[secondary, "pvalue_holm"] = np.array(holm_adjust(comparisons.loc[secondary, "pvalue"]), dtype=float)
    return pd.DataFrame(scores), comparisons, pd.DataFrame(sets)


def load(config):
    source = ROOT / config["input_run"]
    if not (source / "observations.csv").is_file():
        raise FileNotFoundError("The private 2000-2025 snapshot is absent; see docs/data-policy.md.")
    if hashlib.sha256((source / "observations.csv").read_bytes()).hexdigest() != config["observations_sha256"]:
        raise ValueError("Input snapshot differs from the pinned digest")
    data = pd.read_csv(source / "observations.csv", usecols=["series_id", "observation_date", "value", "available_at"])
    data["observation_date"] = pd.to_datetime(data.observation_date)
    data["available_at"] = pd.to_datetime(data.available_at, utc=True)
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=ROOT / "reports/multi-period")
    args = parser.parse_args(argv)
    config = json.loads((ROOT / "config/multi_period.json").read_text())
    specs = json.loads((ROOT / "config/baselines.json").read_text())["prices"]
    observations = load(config)
    panel = build_panel(observations, specs, config, config["price_lag_days"])
    forecasts = forecast(panel, config, config["seen_end"])
    private = ROOT / "runs/multi-period"
    private.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(private / "forecasts.csv", index=False)
    scores, comparisons, sets = evaluate(forecasts, config)
    slow = build_panel(observations, specs, config, config["sensitivity_price_lag_days"])
    delayed = forecast(slow, config, config["test_end"], ("henry_hub_spot", "wti_spot"))
    delayed.to_csv(private / "forecasts_delayed.csv", index=False)
    slow_scores, slow_comparisons, _ = evaluate(delayed, config)
    args.output.mkdir(parents=True, exist_ok=True)
    tables = {"scores.csv": scores, "comparisons.csv": comparisons, "confidence_sets.csv": sets,
              "delay_scores.csv": slow_scores.loc[slow_scores.slice.eq("all")],
              "delay_comparisons.csv": slow_comparisons.loc[slow_comparisons.slice.eq("all")].drop(columns=["pvalue_holm", "role"])}
    for name, frame in tables.items():
        frame.to_csv(args.output / name, index=False, float_format="%.10g", lineterminator="\n")
    print(comparisons.loc[comparisons.role.eq("primary")].T.to_string())


if __name__ == "__main__":
    main()
