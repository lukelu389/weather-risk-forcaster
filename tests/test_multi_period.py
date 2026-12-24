"""Synthetic checks for the multi-period study: fitting, timing and inference."""

import json
from pathlib import Path
import unittest

try:
    import numpy as np
    import pandas as pd
    from scipy.optimize import minimize
    from weather_risk import multi_period as study
except ModuleNotFoundError as exc:
    raise unittest.SkipTest(f"Research dependency unavailable: {exc.name}")

ROOT = Path(__file__).resolve().parents[1]
SPECS = json.loads((ROOT / "config/baselines.json").read_text())["prices"]


def settings():
    config = json.loads((ROOT / "config/multi_period.json").read_text())
    config.update(train_window=300, minimum_train=150, short_window=150, normal_minimum_years=1,
                  test_start={a: "2003-01-01" for a in study.ASSETS}, test_end="2003-01-31",
                  seen_end="2003-02-28", storage_start="2003-01-01")
    return config


def snapshot():
    rng = np.random.default_rng(8)
    days, frames = pd.bdate_range("2000-01-03", "2003-02-28"), []
    for spec in SPECS:
        price = 50 * np.exp(np.cumsum(rng.normal(0, .02, len(days))))
        frames.append(pd.DataFrame({"series_id": spec["series_id"], "observation_date": days, "value": price}))
    calendar = pd.date_range("2000-01-01", "2003-02-28")
    for city in study.CITIES:
        temperature = 12 - 14 * np.cos(2 * np.pi * calendar.dayofyear / 365.25) + rng.normal(0, 4, len(calendar))
        for kind, value in (("hdd", np.maximum(18 - temperature, 0)), ("cdd", np.maximum(temperature - 18, 0))):
            frames.append(pd.DataFrame({"series_id": f"{city}_{kind}18", "observation_date": calendar, "value": value}))
    weeks = pd.date_range("1997-01-03", "2003-02-28", freq="7D")
    frames.append(pd.DataFrame({"series_id": "us_gas_storage", "observation_date": weeks, "value": 2000 + rng.normal(0, 50, len(weeks)).cumsum()}))
    data = pd.concat(frames, ignore_index=True)
    data["available_at"] = (data.observation_date + pd.Timedelta(days=8, hours=23)).dt.tz_localize("UTC")
    return data


class FittingTests(unittest.TestCase):
    def test_log_linear_fit_matches_general_optimizer(self):
        rng = np.random.default_rng(2)
        X = rng.normal(size=(600, 2))
        y = rng.standard_normal(600) * np.exp(.5 * (.4 + .7 * X[:, 0]))
        fit = study.fit_log_linear(X, y, 1.)
        Z = np.column_stack((np.ones(600), (X - X.mean(0)) / X.std(0)))
        square = y ** 2 / np.mean(y ** 2)
        reference = minimize(lambda b: .5 * np.sum(Z @ b + square * np.exp(-Z @ b)) + .5 * np.sum(b[1:] ** 2), np.zeros(3), tol=1e-10)
        np.testing.assert_allclose(fit["beta"], reference.x, atol=1e-4)
        self.assertAlmostEqual(fit["beta"][1], .7, delta=.15)

    def test_prediction_does_not_extrapolate_and_constant_inputs_are_ignored(self):
        rng = np.random.default_rng(3)
        X = np.column_stack((rng.normal(size=300), np.ones(300)))
        fit = study.fit_log_linear(X, rng.normal(size=300))
        edge = study.predict_log_linear([X[:, 0].max(), 1], fit)
        np.testing.assert_allclose(study.predict_log_linear([1e6, 5], fit), edge)
        with self.assertRaises(ValueError):
            study.fit_log_linear(X, np.zeros(300))


class TimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, cls.data = settings(), snapshot()
        cls.panel = study.build_panel(cls.data, SPECS, cls.config, 1)

    def gas(self, panel):
        return study.forecast_asset("henry_hub_spot", panel.loc[panel.asset.eq("henry_hub_spot")], self.config, "2003-01-31")

    def test_normal_uses_earlier_years_only(self):
        daily = study.weather_table(self.data, self.config)
        changed = self.data.copy()
        changed.loc[changed.series_id.str.endswith("hdd18") & changed.observation_date.ge("2002-06-01"), "value"] += 100
        after = study.weather_table(changed, self.config)
        before_change = daily.index < "2002-06-01"
        pd.testing.assert_series_equal(daily.hdd_anomaly[before_change], after.hdd_anomaly[before_change])
        self.assertTrue(daily.hdd_anomaly["2000-01-01":"2000-12-20"].isna().all())

    def test_weather_input_is_two_days_old_and_complete(self):
        daily = study.weather_table(self.data, self.config)
        row = self.panel.loc[self.panel.asset.eq("wti_spot") & self.panel.date.eq("2002-03-13")].iloc[0]
        origin = pd.Timestamp("2002-03-11")
        self.assertEqual(row.origin_at.tz_convert("America/Toronto"), origin.tz_localize("America/Toronto") + pd.Timedelta(hours=18))
        last = origin - pd.Timedelta(days=2)
        self.assertAlmostEqual(row.hdd, daily.hdd[last - pd.Timedelta(days=6):last].mean())
        self.assertAlmostEqual(row.same_day_hdd, daily.hdd["2002-03-13"])

    def test_future_information_does_not_change_forecasts(self):
        day = pd.Timestamp("2003-01-22")
        origin = pd.Timestamp("2003-01-20")
        changed = self.data.copy()
        late = changed.observation_date.ge(origin) & ~changed.series_id.eq("us_gas_storage")
        late |= changed.series_id.eq("us_gas_storage") & changed.available_at.gt(origin.tz_localize("America/Toronto") + pd.Timedelta(hours=18))
        changed.loc[late, "value"] *= 3
        original, altered = self.gas(self.panel), self.gas(study.build_panel(changed, SPECS, self.config, 1))
        models = [m for m in original.model.unique() if m != "same_day_weather"]
        self.assertIn("weather_storage", models)
        for frame in (original, altered):
            frame.drop(frame.index[~(frame.date.eq(day) & frame.model.isin(models))], inplace=True)
        self.assertEqual(len(original), 3 * len(models))
        np.testing.assert_allclose(original[["var", "es"]], altered[["var", "es"]])

    def test_longer_price_delay_uses_older_returns(self):
        slow = study.build_panel(self.data, SPECS, self.config, 7)
        fast_row, slow_row = (p.loc[p.asset.eq("wti_spot") & p.date.eq("2002-03-13"), "label_available_at"].iloc[0] for p in (self.panel, slow))
        self.assertEqual((slow_row - fast_row).days, 6)


class InferenceTests(unittest.TestCase):
    def test_diebold_mariano_reduces_to_t_ratio_without_autocorrelation_terms(self):
        d = np.random.default_rng(5).normal(.2, 1, 500)
        self.assertAlmostEqual(study.diebold_mariano(d, 0), d.mean() / (d.std() / 500 ** .5))
        with self.assertRaises(ValueError):
            study.diebold_mariano(np.zeros(100))

    def test_confidence_set_drops_the_clearly_worse_model(self):
        rng = np.random.default_rng(6)
        shared = rng.normal(size=800)
        losses = pd.DataFrame({"a": shared + rng.normal(0, .3, 800), "b": shared + rng.normal(0, .3, 800),
                               "bad": shared + 1 + rng.normal(0, .3, 800)})
        result = study.model_confidence_set(losses, replications=1000)
        self.assertLess(result["bad"], .01)
        self.assertGreater(min(result["a"], result["b"]), .01)
        self.assertEqual(max(result.values()), 1.)


if __name__ == "__main__":
    unittest.main()
