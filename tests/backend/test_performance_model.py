import importlib
from dataclasses import FrozenInstanceError


def test_shared_performance_model_definitions_load() -> None:
    fatigue = importlib.import_module("backend.performance_model.shared.fatigue")
    recovery = importlib.import_module("backend.performance_model.shared.recovery")
    durability = importlib.import_module("backend.performance_model.shared.durability")
    cardiovascular = importlib.import_module("backend.performance_model.shared.cardiovascular")
    execution = importlib.import_module("backend.performance_model.shared.execution")

    assert fatigue.MECHANICAL_FATIGUE.key == "mechanical"
    assert recovery.EXCELLENT_RECOVERY.label == "Excellent"
    assert durability.DURABLE.key == "durable"
    assert cardiovascular.STABLE_RESPONSE.key == "stable_response"
    assert execution.CONTROLLED_EXECUTION.key == "controlled"


def test_sport_specific_performance_model_definitions_load() -> None:
    running = importlib.import_module("backend.performance_model.running.definitions")
    cycling = importlib.import_module("backend.performance_model.cycling.definitions")

    assert running.EASY_RUN.key == "easy_run"
    assert running.VO2_SESSION.key == "vo2_session"
    assert cycling.ENDURANCE_RIDE.key == "endurance_ride"
    assert cycling.SPRINT_SESSION.key == "sprint_session"


def test_definitions_are_immutable() -> None:
    recovery = importlib.import_module("backend.performance_model.shared.recovery")

    try:
        recovery.EXCELLENT_RECOVERY.label = "Changed"
    except FrozenInstanceError:
        return
    else:
        raise AssertionError("Expected immutable dataclass to reject mutation")
