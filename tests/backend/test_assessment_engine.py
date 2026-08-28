import pytest

from backend.assessment.assessment_engine import AssessmentEngine
from backend.reasoning.hypotheses.models import Hypothesis
from backend.reasoning.models import Evidence
from backend.workout_intent.intent_models import IntentDefinition, WorkoutIntent


@pytest.fixture
def engine() -> AssessmentEngine:
    return AssessmentEngine()


def make_intent(title: str, detection_method: str = "Structured Garmin workout") -> WorkoutIntent:
    definition = IntentDefinition(
        key=title.lower().replace(" ", "_"),
        title=title,
        description=title,
    )
    return WorkoutIntent(id=definition.key, title=title, confidence=0.95, detection_method=detection_method, expected_characteristics=(), definition=definition)


def make_evidence(item_id: str, value=None) -> Evidence:
    return Evidence(id=item_id, category="test", title=item_id, value=value, unit="", confidence=0.9, severity="low", direction="positive")


def make_hypothesis(item_id: str) -> Hypothesis:
    return Hypothesis(id=item_id, category="test", title=item_id, confidence=0.8, severity="low")


def test_vo2_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("VO2 Max")
    assessment = engine.assess(intent, [make_evidence("completion.workout_completed", 1.0)], [make_hypothesis("fatigue.cardiovascular_fatigue")])

    assert assessment.workout_objective == "VO2 Max"
    assert assessment.objective_achieved_score >= 70
    assert assessment.assessment in {"Good", "Very Good", "Excellent"}


def test_threshold_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("Threshold")
    assessment = engine.assess(intent, [make_evidence("completion.workout_completed", 1.0)], [make_hypothesis("execution.excellent_execution")])

    assert assessment.training_effect == "Successful Threshold stimulus"
    assert assessment.primary_limiter in {"Unknown", "Execution", "Recovery"}


def test_long_run_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("Long Run")
    assessment = engine.assess(intent, [make_evidence("completion.workout_completed", 1.0)], [make_hypothesis("recovery.effective_recovery")])

    assert assessment.training_effect == "Strong Aerobic stimulus"
    assert assessment.objective_achieved_score >= 80


def test_unknown_intent_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("Unknown")
    assessment = engine.assess(intent, [], [])

    assert assessment.assessment == "Unknown"
    assert assessment.objective_achieved_score == 0


def test_incomplete_workout_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("VO2 Max")
    assessment = engine.assess(intent, [make_evidence("completion.workout_completed", 0.0)], [make_hypothesis("recovery.incomplete_recovery")])

    assert assessment.assessment in {"Incomplete", "Below Target"}
    assert assessment.objective_achieved_score < 80


def test_poor_execution_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("Threshold")
    assessment = engine.assess(intent, [make_evidence("completion.workout_completed", 1.0)], [make_hypothesis("pacing.late_fade")])

    assert assessment.primary_limiter == "Pacing"
    assert assessment.weakest_characteristic == "Pacing"


def test_excellent_execution_assessment(engine: AssessmentEngine) -> None:
    intent = make_intent("Easy Run")
    assessment = engine.assess(intent, [make_evidence("completion.workout_completed", 1.0)], [make_hypothesis("execution.excellent_execution")])

    assert assessment.assessment == "Excellent"
    assert assessment.objective_achieved_score >= 90
