"""Benchmark formulas, availability rule, and published benchmark tables."""

import csv
import gzip
import hashlib
import json
from pathlib import Path
import unittest

try:
    import numpy as np
    import pandas as pd
    from scipy import integrate
    from scipy.stats import t as student_t
    from weather_risk import desk_benchmarks as desk
except ModuleNotFoundError as exc:
    raise unittest.SkipTest(f"Research dependency unavailable: {exc.name}")

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"train_window": 60, "minimum_train": 30, "short_window": 40, "ewma_decay": .94, "confidences": [.95, .99]}


def panel():
    rng = np.random.default_rng(4)
    days = pd.bdate_range("2024-01-01", periods=90)
    frames = []
    for asset in desk.ASSETS:
        frames.append(pd.DataFrame({"asset": asset, "date": days, "target": rng.normal(size=len(days)),
                                    "origin_at": (days - pd.Timedelta(hours=12)).tz_localize("UTC"),
                                    "label_available_at": (days + pd.Timedelta(hours=30)).tz_localize("UTC")}))
    return pd.concat(frames, ignore_index=True)


class DeskBenchmarkTests(unittest.TestCase):
    def test_ewma_recursion_and_missing_return(self):
        start = (1 + 9) / 2
        first = .94 * start + .06 * 1
        self.assertAlmostEqual(desk.ewma_variance([1, float("nan"), 3], .94), .94 * first + .06 * 9)
        with self.assertRaises(ValueError):
            desk.ewma_variance([1, 2], 1)

    def test_student_t_risk_matches_integration_and_normal_limit(self):
        df, sigma, level = 5, 2., .975
        var, es = desk.student_t_var_es(sigma, df, level)
        scale = sigma * ((df - 2) / df) ** .5
        numeric = integrate.quad(lambda x: x * student_t.pdf(x / scale, df) / scale, var, np.inf)[0] / (1 - level)
        self.assertAlmostEqual(es, numeric, places=6)
        self.assertAlmostEqual(desk.student_t_var_es(1, 1e7, level)[0], 1.959964, places=4)

    def test_student_t_fit_separates_fat_and_thin_tails(self):
        rng = np.random.default_rng(1)
        self.assertAlmostEqual(desk.fit_student_t(rng.standard_t(4, 20000)), 4, delta=.5)
        self.assertGreater(desk.fit_student_t(rng.standard_normal(20000)), 30)

    def test_forecasts_ignore_returns_not_yet_available(self):
        base = panel()
        day = base.date.unique()[80]
        dates = {asset: {day} for asset in desk.ASSETS}
        before, _ = desk.forecast(base, dates, CONFIG)
        changed = base.copy()
        origin = base.loc[base.date.eq(day), "origin_at"].iloc[0]
        changed.loc[changed.label_available_at > origin, "target"] = 1000.
        after, _ = desk.forecast(changed, dates, CONFIG)
        pd.testing.assert_frame_equal(before.drop(columns="target"), after.drop(columns="target"))

    def test_mismatch_with_sealed_forecasts_fails(self):
        row = {"asset": ["wti_spot"], "date": [1], "model": ["garch"], "confidence": [.99], "var": [1.], "es": [2.]}
        self.assertEqual(desk.check_reproduction(pd.DataFrame(row), pd.DataFrame(row)), 0)
        with self.assertRaisesRegex(ValueError, "do not match"):
            desk.check_reproduction(pd.DataFrame(row), pd.DataFrame({**row, "var": [1.1]}))

    def test_published_tables_agree_with_original_evidence(self):
        folder = ROOT / "reports/desk-benchmarks"
        manifest = json.loads((folder / "manifest.json").read_text())
        for name, digest in manifest["artifacts"].items():
            self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), digest)
        counts = {}
        with gzip.open(ROOT / "evidence/coverage-events.csv.gz", "rt") as stream:
            for r in csv.DictReader(stream):
                if r["valid"] == "1":
                    key = r["asset"], r["model"], float(r["confidence"])
                    counts[key] = counts.get(key, 0) + int(r["exception"])
        scores = pd.read_csv(folder / "scores.csv")
        for r in scores.loc[~scores.added & scores.confidence.ne(.975)].itertuples():
            self.assertEqual(r.exceptions, counts[r.asset, r.model, r.confidence])


if __name__ == "__main__":
    unittest.main()
