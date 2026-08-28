import unittest

from backend.analysis.workout_evaluator import WorkoutEvaluation
from backend.models.activity import ExecutedInterval
from backend.reasoning.builder import EvidenceBuilder, build_cadence_evidence, build_completion_evidence, build_heart_rate_evidence, build_pacing_evidence, build_recovery_evidence


class EvidenceBuilderTests(unittest.TestCase):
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

    def test_evidence_builder_returns_deterministic_structured_evidence(self):
        evaluation = self.make_evaluation()

        first = EvidenceBuilder().build(evaluation)
        second = EvidenceBuilder().build(evaluation)

        self.assertEqual(first, second)
        self.assertTrue(first)
        self.assertEqual(len(first), len({item.id for item in first}))
        self.assertTrue(all(item.confidence >= 0.0 for item in first))
        self.assertTrue(all(item.supporting_metrics for item in first))
        self.assertTrue(all(item.unit for item in first))

    def test_build_pacing_evidence_returns_expected_structured_facts(self):
        evaluation = self.make_evaluation()

        evidence = build_pacing_evidence(evaluation)
        self.assertEqual([item.id for item in evidence], [
            "pacing.average_pace",
            "pacing.pace_variability",
            "pacing.pace_fade",
            "pacing.fastest_interval",
            "pacing.slowest_interval",
        ])
        self.assertEqual(evidence[2].value, 17.0)
        self.assertEqual(evidence[2].unit, "sec/km")
        self.assertEqual(evidence[2].direction, "negative")

    def test_build_heart_rate_evidence_returns_expected_structured_facts(self):
        evaluation = self.make_evaluation()

        evidence = build_heart_rate_evidence(evaluation)
        self.assertEqual([item.id for item in evidence], [
            "heart_rate.hr_drift",
            "heart_rate.average_interval_hr",
            "heart_rate.average_recovery_hr",
            "heart_rate.peak_hr",
        ])
        self.assertEqual(evidence[0].value, 12.0)
        self.assertEqual(evidence[0].unit, "bpm")
        self.assertEqual(evidence[0].direction, "negative")

    def test_build_cadence_evidence_returns_expected_structured_facts(self):
        evaluation = self.make_evaluation()

        evidence = build_cadence_evidence(evaluation)
        self.assertEqual([item.id for item in evidence], [
            "cadence.cadence_variability",
            "cadence.average_cadence",
            "cadence.cadence_fade",
        ])
        self.assertEqual(evidence[1].value, 88.0)
        self.assertEqual(evidence[1].unit, "spm")

    def test_build_recovery_evidence_returns_expected_structured_facts(self):
        evaluation = self.make_evaluation()

        evidence = build_recovery_evidence(evaluation)
        self.assertEqual([item.id for item in evidence], [
            "recovery.average_recovery_pace",
            "recovery.average_recovery_hr",
            "recovery.recovery_consistency",
        ])
        self.assertEqual(evidence[0].value, 334.0)
        self.assertEqual(evidence[0].unit, "sec/km")

    def test_build_completion_evidence_returns_expected_structured_facts(self):
        evaluation = self.make_evaluation()

        evidence = build_completion_evidence(evaluation)
        self.assertEqual([item.id for item in evidence], [
            "completion.workout_completed",
            "completion.completed_intervals",
            "completion.missed_intervals",
        ])
        self.assertEqual(evidence[0].value, 1.0)
        self.assertEqual(evidence[1].value, 3.0)
        self.assertEqual(evidence[2].value, 0.0)
