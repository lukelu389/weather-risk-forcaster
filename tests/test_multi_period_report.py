"""The published multi-period report must follow from its tables."""

import copy
import csv
from pathlib import Path
import unittest

from weather_risk import multi_period_report as report

FOLDER = Path(__file__).resolve().parents[1] / "reports/multi-period"


class MultiPeriodReportTests(unittest.TestCase):
    def test_committed_report_and_manifest_match_the_tables(self):
        for name, content in report.build(FOLDER).items():
            self.assertEqual((FOLDER / name).read_bytes(), content, name)

    def test_report_stops_when_a_conclusion_no_longer_holds(self):
        data = {name: list(csv.DictReader((FOLDER / name).read_text(encoding="utf-8").splitlines())) for name in report.TABLES}
        changed = copy.deepcopy(data)
        next(r for r in changed["comparisons.csv"] if r["role"] == "secondary")["pvalue_holm"] = "0.01"
        with self.assertRaisesRegex(ValueError, "no secondary comparison"):
            report.render(changed)


if __name__ == "__main__":
    unittest.main()
