import unittest
from pathlib import Path

from backend.analysis.interval_engine import IntervalEngine
from backend.analysis.lap_interval_debug_report import build_lap_interval_debug_report
from backend.parser.fit_parser import FitParser


class LapIntervalDebugReportTests(unittest.TestCase):
    def test_build_report_for_sample_fit(self):
        fit_path = Path(__file__).resolve().parents[3] / "data" / "test" / "23844981214_ACTIVITY.fit"
        activity = FitParser().parse(fit_path)
        intervals = IntervalEngine().execute(activity)

        report = build_lap_interval_debug_report(activity, intervals)

        self.assertIn("Lap/Interval Debug Report", report)
        self.assertIn("Total FIT laps:", report)
        self.assertIn("Total engine intervals:", report)
        self.assertIn("FIT Lap", report)
        self.assertIn("Engine Interval", report)
        self.assertIn("Matched FIT Lap", report)
        self.assertIn("Overlap:", report)
        self.assertIn("Engine pace:", report)
        self.assertIn("FIT pace:", report)
        self.assertIn("Difference:", report)
        self.assertIn("Recommendation:", report)
        self.assertIn("Total matched intervals:", report)
        self.assertIn("Unmatched intervals:", report)
        self.assertIn("Duplicated FIT matches:", report)
        self.assertIn("Average timestamp overlap:", report)
        self.assertIn("Average pace difference:", report)
