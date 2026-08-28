import unittest

from backend.analysis.workout_evaluator import WorkoutEvaluation
from backend.models.activity import ExecutedInterval
from backend.reasoning.builder import EvidenceBuilder
from backend.reasoning.hypotheses.engine import PerformanceReasoningEngine
from backend.reasoning.hypotheses.models import Hypothesis
from backend.reasoning.hypotheses.ranking import rank_hypotheses


class HypothesisEngineTests(unittest.TestCase):
    def make_evaluation(self) -> WorkoutEvaluation:
        intervals = [
            ExecutedInterval(id="rep-1", rep_number=1, type="Interval", avg_pace=230.0, avg_hr=160.0, avg_cadence=88.0),
            ExecutedInterval(id="rep-2", rep_number=2, type="Interval", avg_pace=240.0, avg_hr=166.0, avg_cadence=90.0),
            ExecutedInterval(id="rep-3", rep_number=3, type="Interval", avg_pace=247.0, avg_hr=172.0, avg_cadence=86.0),
        ]
        recovery_intervals = [
            ExecutedInterval(id="rec-1", rep_number=1, type="Recovery", avg_pace=330.0, avg_hr=120.0),
            ExecutedInterval(id="rec-2", rep_number=2, type="Recovery", avg_pace=338.0, avg_hr=122.0),
        ]
        return WorkoutEvaluation(
            completion_percentage=100.0,
            average_interval_pace=239.0,
            pace_variability=7.5,
            average_recovery_pace=334.0,
            recovery_pace_variability=4.0,
            heart_rate_drift=12.0,
            cadence_variability=2.0,
            fastest_interval=intervals[0],
            slowest_interval=intervals[-1],
            strongest_interval=intervals[-1],
            weakest_interval=intervals[0],
            findings=["Completed all prescribed intervals."],
            intervals=intervals + recovery_intervals,
        )

    def test_pacing_reasoner_builds_expected_hypotheses(self):
        evidence = EvidenceBuilder().build(self.make_evaluation())
        hypotheses = PerformanceReasoningEngine().build(evidence)
        pacing_titles = [hypothesis.title for hypothesis in hypotheses if hypothesis.category == "pacing"]
        self.assertIn("Late Fade", pacing_titles)
        self.assertIn("Positive Pacing", pacing_titles)

    def test_recovery_reasoner_builds_expected_hypotheses(self):
        evidence = EvidenceBuilder().build(self.make_evaluation())
        hypotheses = PerformanceReasoningEngine().build(evidence)
        recovery_titles = [hypothesis.title for hypothesis in hypotheses if hypothesis.category == "recovery"]
        self.assertIn("Incomplete Recovery", recovery_titles)

    def test_fatigue_reasoner_builds_expected_hypotheses(self):
        evidence = EvidenceBuilder().build(self.make_evaluation())
        hypotheses = PerformanceReasoningEngine().build(evidence)
        fatigue_titles = [hypothesis.title for hypothesis in hypotheses if hypothesis.category == "fatigue"]
        self.assertIn("Mechanical Fatigue", fatigue_titles)
        self.assertIn("Cardiovascular Fatigue", fatigue_titles)

    def test_cardiovascular_reasoner_builds_expected_hypotheses(self):
        evidence = EvidenceBuilder().build(self.make_evaluation())
        hypotheses = PerformanceReasoningEngine().build(evidence)
        cardiovascular_titles = [hypothesis.title for hypothesis in hypotheses if hypothesis.category == "cardiovascular"]
        self.assertIn("Increasing Cardiovascular Strain", cardiovascular_titles)

    def test_execution_reasoner_builds_expected_hypotheses(self):
        evidence = EvidenceBuilder().build(self.make_evaluation())
        hypotheses = PerformanceReasoningEngine().build(evidence)
        execution_titles = [hypothesis.title for hypothesis in hypotheses if hypothesis.category == "execution"]
        self.assertIn("Good Execution", execution_titles)

    def test_rank_hypotheses_sorts_by_confidence(self):
        hypotheses = [
            Hypothesis(id="low", category="general", title="Low", confidence=0.1, severity="low", supporting_evidence=[], contradicting_evidence=[], reasoning=[]),
            Hypothesis(id="high", category="fatigue", title="High", confidence=0.9, severity="moderate", supporting_evidence=[], contradicting_evidence=[], reasoning=[]),
        ]
        ranked = rank_hypotheses(hypotheses)
        self.assertEqual(ranked[0].id, "high")

    def test_confidence_engine_is_deterministic(self):
        evidence = EvidenceBuilder().build(self.make_evaluation())
        first = PerformanceReasoningEngine().build(evidence)
        second = PerformanceReasoningEngine().build(evidence)
        self.assertEqual(first, second)
