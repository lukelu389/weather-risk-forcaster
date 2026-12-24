"""Zone boundaries, rolling-window accounting, and published backtest output."""

from datetime import date, timedelta
from pathlib import Path
import unittest

from weather_risk.traffic_light import build, green_probability, rolling_counts, summarize, zone

ROOT = Path(__file__).resolve().parents[1]


def events(flags):
    return [((date(2024, 1, 1) + timedelta(days=i)).isoformat(), flag) for i, flag in enumerate(flags)]


class TrafficLightTests(unittest.TestCase):
    def test_zones_match_basel_mar32_table_1(self):
        expected = [("green", 1.5)] * 5 + [("amber", 1.70), ("amber", 1.76), ("amber", 1.83),
                                           ("amber", 1.88), ("amber", 1.92), ("red", 2.0), ("red", 2.0)]
        self.assertEqual([zone(count) for count in range(12)], expected)
        for invalid in (-1, 2.5, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                zone(invalid)

    def test_exception_leaves_the_window_after_exactly_window_observations(self):
        counts = [count for _, count in rolling_counts(events([1, 0, 0, 1, 1, 0]), 3)]
        self.assertEqual(counts, [1, 1, 2, 2])

    def test_short_history_has_no_window(self):
        self.assertEqual(rolling_counts(events([0, 1]), 3), [])
        with self.assertRaisesRegex(ValueError, "Fewer than"):
            summarize({("wti_spot", "garch"): events([0, 1])})

    def test_unordered_or_unavailable_events_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "ordered"):
            rolling_counts(events([0, 1])[::-1], 1)
        with self.assertRaisesRegex(ValueError, "0 or 1"):
            rolling_counts([("2024-01-01", None)], 1)

    def test_worst_window_is_kept_after_a_model_recovers(self):
        summary, _ = summarize({("wti_spot", "garch"): events([1] * 10 + [0] * 300)})
        self.assertEqual((summary[0]["worst_exceptions"], summary[0]["worst_zone"]), (10, "red"))
        self.assertEqual((summary[0]["last_exceptions"], summary[0]["last_zone"]), (0, "green"))

    def test_correct_model_green_probability(self):
        # Basel's own table gives 10.8% for five or more exceptions at 99% coverage.
        self.assertAlmostEqual(1 - green_probability(), .108, places=3)

    def test_published_report_is_current(self):
        for name, text in build(ROOT).items():
            with self.subTest(name=name):
                self.assertEqual((ROOT / "reports/traffic-light" / name).read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
