import unittest

from backend.analysis.workout_evaluator import WorkoutEvaluation
from backend.coach.coach_engine import CoachEngine
from backend.models.activity import ExecutedInterval


class CoachEngineTests(unittest.TestCase):
    def test_analyze_returns_structured_coaching_summary(self):
        evaluation = WorkoutEvaluation(
            completion_percentage=100.0,
            average_interval_pace=230.0,
            pace_variability=3.5,
            average_recovery_pace=260.0,
            recovery_pace_variability=4.0,
            heart_rate_drift=6.0,
            cadence_variability=1.8,
            fastest_interval=None,
            slowest_interval=None,
            strongest_interval=None,
            weakest_interval=None,
            findings=["Completed all prescribed intervals."],
        )

        analysis = CoachEngine().analyze(evaluation)

        self.assertGreaterEqual(analysis.workout_score, 0)
        self.assertLessEqual(analysis.workout_score, 100)
        self.assertIn(analysis.execution_rating, {"Elite", "Excellent", "Good", "Moderate", "Needs Improvement"})
        self.assertTrue(analysis.positives)
        self.assertTrue(analysis.concerns)
        self.assertEqual(len(analysis.recommendations), 1)
        self.assertTrue(analysis.findings)
        self.assertTrue(all(getattr(finding, "confidence", 0) >= 0 for finding in analysis.findings))
        self.assertIn("completion_percentage", analysis.summary_metrics)
        self.assertIn("average_hard_pace", analysis.summary_metrics)

    def test_completed_workout_with_strong_consistency_receives_high_score(self):
        evaluation = WorkoutEvaluation(
            completion_percentage=100.0,
            average_interval_pace=230.0,
            pace_variability=4.0,
            average_recovery_pace=260.0,
            recovery_pace_variability=3.0,
            heart_rate_drift=3.0,
            cadence_variability=2.0,
            fastest_interval=None,
            slowest_interval=None,
            strongest_interval=None,
            weakest_interval=None,
            findings=["Completed all prescribed intervals."],
        )

        analysis = CoachEngine().analyze(evaluation)

        self.assertGreaterEqual(analysis.workout_score, 80)
        self.assertIn(analysis.execution_rating, {"Excellent", "Very Good", "Elite"})

    def test_analyze_uses_rep_sequence_for_pacing_insights(self):
        intervals = [
            ExecutedInterval(id="rep-1", rep_number=1, type="Interval", avg_pace=230.0, avg_hr=160.0),
            ExecutedInterval(id="rep-2", rep_number=2, type="Interval", avg_pace=235.0, avg_hr=164.0),
            ExecutedInterval(id="rep-3", rep_number=3, type="Interval", avg_pace=245.0, avg_hr=171.0),
        ]
        evaluation = WorkoutEvaluation(
            completion_percentage=100.0,
            average_interval_pace=236.7,
            pace_variability=7.5,
            average_recovery_pace=260.0,
            recovery_pace_variability=4.0,
            heart_rate_drift=11.0,
            cadence_variability=1.8,
            fastest_interval=intervals[0],
            slowest_interval=intervals[-1],
            strongest_interval=intervals[0],
            weakest_interval=intervals[-1],
            findings=["Completed all prescribed intervals."],
            intervals=intervals,
        )

        analysis = CoachEngine().analyze(evaluation)

        pacing_finding = next(finding for finding in analysis.findings if finding.category == "pacing")
        self.assertIn("Rep 3", pacing_finding.description)
