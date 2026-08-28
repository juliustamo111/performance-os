import unittest
from pathlib import Path

from backend.analysis.interval_engine import IntervalEngine
from backend.analysis.workout_evaluator import WorkoutEvaluator
from backend.analysis.workout_insights import ExecutedSteps, WorkoutInsightsEngine
from backend.models.activity import Activity, ExecutedInterval, Sport
from backend.parser.fit_parser import FitParser


class WorkoutInsightsEngineTests(unittest.TestCase):
    def test_builds_deterministic_insights_from_synthetic_intervals(self):
        activity = Activity(id="a1", source="fit", sport=Sport.RUN)
        intervals = [
            ExecutedInterval(id=f"i{index}", rep_number=index + 1, type="Interval", avg_hr=140.0 + index, avg_cadence=85.0, avg_pace=240.0 + index, distance=400.0, duration=96.0)
            for index in range(4)
        ]
        intervals.extend(
            ExecutedInterval(id=f"i{index}", rep_number=index + 1, type="Interval", avg_hr=145.0 + index, avg_cadence=85.0, avg_pace=260.0 + index, distance=400.0, duration=96.0)
            for index in range(4, 8)
        )
        evaluation = WorkoutEvaluator().evaluate(activity, intervals)

        insights = WorkoutInsightsEngine().build(activity, evaluation, ExecutedSteps(intervals))

        self.assertTrue(insights.summary)
        self.assertTrue(insights.strengths)
        self.assertTrue(insights.weaknesses)
        self.assertTrue(insights.observations)
        self.assertTrue(insights.recommendations)
        self.assertTrue(any("Pace slowed" in observation for observation in insights.observations))

    def test_builds_insights_for_real_fit_file(self):
        fit_path = Path(__file__).resolve().parents[3] / "data" / "test" / "23844981214_ACTIVITY.fit"
        activity = FitParser().parse(fit_path)
        intervals = IntervalEngine().execute(activity)
        evaluation = WorkoutEvaluator().evaluate(activity, intervals)

        insights = WorkoutInsightsEngine().build(activity, evaluation, ExecutedSteps(intervals))

        self.assertTrue(any("Completed all prescribed intervals." in observation for observation in insights.observations))
        self.assertTrue(any("Pace slowed" in observation for observation in insights.observations))
        self.assertTrue(any("Average HR increased" in observation for observation in insights.observations))


if __name__ == "__main__":
    unittest.main()
