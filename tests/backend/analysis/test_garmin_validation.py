import unittest
from pathlib import Path

from backend.analysis.garmin_validation import GarminValidationEngine
from backend.analysis.interval_engine import IntervalEngine
from backend.parser.fit_parser import FitParser


class GarminValidationEngineTests(unittest.TestCase):
    def test_builds_interval_comparison_for_real_fit_file(self):
        fit_path = Path(__file__).resolve().parents[3] / "data" / "test" / "23844981214_ACTIVITY.fit"
        activity = FitParser().parse(fit_path)
        intervals = IntervalEngine().execute(activity)

        report = GarminValidationEngine().validate(activity, intervals)

        self.assertTrue(report.entries)
        self.assertEqual(report.entries[0].rep_number, 1)
        self.assertTrue(any(entry.garmin_pace is not None for entry in report.entries))
        self.assertTrue(report.comparison_table)


if __name__ == "__main__":
    unittest.main()
