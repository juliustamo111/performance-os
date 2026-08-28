import pytest

from backend.models.activity import Activity, Sport
from backend.workout_intent.intent_engine import WorkoutIntentEngine


@pytest.fixture
def engine() -> WorkoutIntentEngine:
    return WorkoutIntentEngine()


def build_activity(sport: Sport, duration: float = 60.0, workout_steps=None) -> Activity:
    activity = Activity(id="intent-test", source="test", sport=sport, duration=duration)
    activity.workout_steps = workout_steps or []
    return activity


@pytest.mark.parametrize(
    ("sport", "workout_steps", "expected_title"),
    [
        (Sport.RUN, [{"duration_type": "time", "duration_value": 20.0, "intensity": "easy"}], "Easy Run"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 90.0, "intensity": "easy"}], "Long Run"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 25.0, "intensity": "recovery"}], "Recovery Run"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 20.0, "intensity": "tempo"}], "Tempo"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 20.0, "intensity": "threshold"}], "Threshold"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 10.0, "intensity": "interval"}, {"duration_type": "time", "duration_value": 3.0, "intensity": "rest"}], "VO2 Max"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 6.0, "intensity": "hill"}], "Hill Repeats"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 8.0, "intensity": "sprint"}], "Sprint Session"),
        (Sport.RUN, [{"duration_type": "time", "duration_value": 60.0, "intensity": "race"}], "Race"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 25.0, "intensity": "recovery"}], "Recovery Ride"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 120.0, "intensity": "easy"}], "Endurance Ride"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 20.0, "intensity": "tempo"}], "Tempo Ride"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 20.0, "intensity": "sweetspot"}], "Sweet Spot"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 20.0, "intensity": "threshold"}], "Threshold"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 10.0, "intensity": "interval"}, {"duration_type": "time", "duration_value": 3.0, "intensity": "rest"}], "VO2 Max"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 45.0, "intensity": "anaerobic"}], "Anaerobic"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 8.0, "intensity": "sprint"}], "Sprint"),
        (Sport.RIDE, [{"duration_type": "time", "duration_value": 90.0, "intensity": "race"}], "Race"),
    ],
)
def test_detects_supported_intents(engine: WorkoutIntentEngine, sport: Sport, workout_steps: list[dict], expected_title: str) -> None:
    activity = build_activity(sport=sport, workout_steps=workout_steps)

    intent = engine.detect(activity, [])

    assert intent.title == expected_title
    assert intent.confidence >= 0.6


def test_returns_unknown_when_confidence_is_low(engine: WorkoutIntentEngine) -> None:
    activity = build_activity(sport=Sport.RUN, duration=40.0)

    intent = engine.detect(activity, [])

    assert intent.title == "Unknown"
    assert intent.confidence <= 0.5


def test_structured_workout_detection_uses_high_confidence(engine: WorkoutIntentEngine) -> None:
    activity = build_activity(
        sport=Sport.RIDE,
        workout_steps=[{"duration_type": "time", "duration_value": 10.0, "intensity": "threshold"}],
    )

    intent = engine.detect(activity, [])

    assert intent.title == "Threshold"
    assert intent.confidence >= 0.9
    assert intent.detection_method == "Structured Garmin workout"
