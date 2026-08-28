import pytest

from backend.assessment.assessment_models import AssessmentResult
from backend.comparison.comparison_engine import ComparisonEngine
from backend.models.activity import Activity, Sport
from backend.workout_intent.intent_models import IntentDefinition, WorkoutIntent


@pytest.fixture
def engine() -> ComparisonEngine:
    return ComparisonEngine()


def make_intent(title: str) -> WorkoutIntent:
    definition = IntentDefinition(key=title.lower().replace(" ", "_"), title=title, description=title)
    return WorkoutIntent(id=definition.key, title=title, confidence=0.95, detection_method="Structured Garmin workout", expected_characteristics=(), definition=definition)


def make_assessment(score: int, primary_limiter: str = "Unknown") -> AssessmentResult:
    return AssessmentResult(
        workout_objective="Test",
        objective_achieved_score=score,
        assessment="Good",
        confidence=0.9,
        certainty=0.8,
        primary_limiter=primary_limiter,
        secondary_limiter="Unknown",
        strongest_characteristic="Consistency",
        weakest_characteristic="Execution",
        training_effect="Moderate training effect",
    )


def make_workout(sport: Sport, title: str = "16x400") -> Activity:
    activity = Activity(id="w1", source="test", sport=sport)
    activity.title = title
    activity.workout_steps = [{"duration_type": "time", "duration_value": 4.0, "intensity": "interval"}]
    return activity


def test_matching_identical_workouts(engine: ComparisonEngine) -> None:
    current = make_workout(Sport.RUN, "16x400")
    previous = make_workout(Sport.RUN, "16x400")

    matched, confidence = engine.rules.match(current, previous, make_intent("VO2 Max"), make_intent("VO2 Max"))

    assert matched is True
    assert confidence >= 0.9


def test_no_previous_workout(engine: ComparisonEngine) -> None:
    current = make_workout(Sport.RUN, "16x400")
    previous = make_workout(Sport.RUN, "Different")
    result = engine.compare(make_assessment(90), current, previous, make_assessment(80), make_intent("VO2 Max"), make_intent("VO2 Max"))

    assert result.match_confidence < 0.5
    assert result.similar == ["No matching previous workout was found."]


def test_different_workout(engine: ComparisonEngine) -> None:
    current = make_workout(Sport.RUN, "16x400")
    previous = make_workout(Sport.RUN, "5x1km")
    result = engine.compare(make_assessment(90), current, previous, make_assessment(80), make_intent("VO2 Max"), make_intent("VO2 Max"))

    assert result.match_confidence < 0.5


def test_running_comparison(engine: ComparisonEngine) -> None:
    current = make_workout(Sport.RUN, "16x400")
    previous = make_workout(Sport.RUN, "16x400")
    result = engine.compare(make_assessment(92, "Mechanical Fatigue"), current, previous, make_assessment(86, "Mechanical Fatigue"), make_intent("VO2 Max"), make_intent("VO2 Max"))

    assert result.match_confidence >= 0.8
    assert result.metrics["objective_achieved"]["status"] == "Improved"
    assert result.improvements


def test_cycling_comparison(engine: ComparisonEngine) -> None:
    current = make_workout(Sport.RIDE, "Sweet Spot")
    previous = make_workout(Sport.RIDE, "Sweet Spot")
    result = engine.compare(make_assessment(88, "Cardiovascular Fatigue"), current, previous, make_assessment(82, "Cardiovascular Fatigue"), make_intent("Sweet Spot"), make_intent("Sweet Spot"))

    assert result.match_confidence >= 0.8
    assert "average_interval_power" in result.metrics
    assert result.metrics["objective_achieved"]["status"] == "Improved"
