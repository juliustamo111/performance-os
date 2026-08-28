import io
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.analysis.workout_evaluator import WorkoutEvaluator, main
from backend.coach.coach_engine import CoachEngine
from backend.models.activity import Activity, ExecutedInterval, Sport
from backend.parser.fit_parser import FitParser


class WorkoutEvaluatorTests(unittest.TestCase):
    def test_main_prints_debug_output_and_error_for_missing_file(self):
        with patch("sys.stdout", new_callable=io.StringIO) as stdout, patch("sys.stderr", new_callable=io.StringIO) as stderr:
            exit_code = main(["/tmp/does-not-exist.fit"])

        output = stdout.getvalue()
        error_output = stderr.getvalue()
        self.assertIn("Starting evaluator...", output)
        self.assertIn("Loading", output)
        self.assertIn("Error:", error_output)
        self.assertEqual(exit_code, 1)

    def test_evaluate_creates_deterministic_findings(self):
        activity = Activity(id="a1", source="fit", sport=Sport.RUN)
        intervals = [
            ExecutedInterval(id="i1", rep_number=1, type="Interval", avg_hr=150.0, avg_cadence=85.0, avg_pace=300.0, distance=400.0, duration=120.0),
            ExecutedInterval(id="i2", rep_number=2, type="Interval", avg_hr=160.0, avg_cadence=87.0, avg_pace=310.0, distance=400.0, duration=120.0),
            ExecutedInterval(id="i3", rep_number=3, type="Interval", avg_hr=140.0, avg_cadence=83.0, avg_pace=290.0, distance=400.0, duration=120.0),
        ]

        evaluation = WorkoutEvaluator().evaluate(activity, intervals)

        self.assertEqual(evaluation.completion_percentage, 100.0)
        self.assertAlmostEqual(evaluation.average_interval_pace, 300.0)
        self.assertEqual(evaluation.average_recovery_pace, None)
        self.assertAlmostEqual(evaluation.heart_rate_drift, 10.0)
        self.assertTrue(any("Completed all prescribed intervals." in finding for finding in evaluation.findings))
        self.assertTrue(any("Heart rate drifted by 10 bpm." in finding for finding in evaluation.findings))

    def test_collect_lap_metrics_uses_true_hard_laps_from_fit_file(self):
        fit_path = Path(__file__).resolve().parents[3] / "data" / "test" / "23844981214_ACTIVITY.fit"
        activity = FitParser().parse(fit_path)

        lap_metrics = WorkoutEvaluator()._collect_lap_metrics(activity)

        self.assertIn("hard", lap_metrics)
        self.assertAlmostEqual(lap_metrics["hard"]["pace"], 229.34, places=2)

    def test_parser_preserves_raw_fit_lap_and_workout_step_fields(self):
        fit_path = Path(__file__).resolve().parents[3] / "data" / "test" / "23844981214_ACTIVITY.fit"
        activity = FitParser().parse(fit_path)

        self.assertTrue(activity.workout_steps)
        first_step = activity.workout_steps[0]
        self.assertEqual(first_step["raw_fields"]["duration_type"], "distance")
        self.assertEqual(first_step["raw_fields"]["duration_value"], 4000.0)

        hard_lap = next(lap for lap in activity.laps if lap.raw_fields.get("total_distance") == 400.0)
        self.assertIn("total_timer_time", hard_lap.raw_fields)
        self.assertIn("enhanced_avg_speed", hard_lap.raw_fields)

    def test_cycling_fit_fixture_uses_power_metrics_and_coach_findings(self):
        fit_path = Path(__file__).resolve().parents[3] / "data" / "test" / "23844981214_ACTIVITY.fit"
        activity = FitParser().parse(fit_path)
        activity.sport = Sport.RIDE

        intervals = [
            ExecutedInterval(id="i1", rep_number=1, type="Interval", avg_power=300.0, avg_cadence=90.0, avg_hr=150.0, avg_speed=10.0, distance=1000.0, duration=120.0),
            ExecutedInterval(id="i2", rep_number=2, type="Interval", avg_power=290.0, avg_cadence=88.0, avg_hr=154.0, avg_speed=9.8, distance=1000.0, duration=120.0),
            ExecutedInterval(id="i3", rep_number=3, type="Interval", avg_power=280.0, avg_cadence=86.0, avg_hr=160.0, avg_speed=9.4, distance=1000.0, duration=120.0),
            ExecutedInterval(id="r1", rep_number=1, type="Recovery", avg_power=120.0, avg_cadence=80.0, avg_hr=130.0, avg_speed=6.0, distance=200.0, duration=60.0),
        ]

        evaluation = WorkoutEvaluator().evaluate(activity, intervals)
        analysis = CoachEngine().analyze(evaluation)

        self.assertEqual(evaluation.sport, Sport.RIDE)
        self.assertIn("average_power", evaluation.sport_metrics)
        self.assertGreaterEqual(evaluation.sport_metrics["average_power"], 0)
        self.assertTrue(any("power" in finding.lower() for finding in analysis.concerns))


if __name__ == "__main__":
    unittest.main()
