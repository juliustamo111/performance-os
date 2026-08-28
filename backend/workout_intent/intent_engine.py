"""Rule-based workout intent engine for Performance OS."""

from __future__ import annotations

from backend.models.activity import Activity, Sport
from backend.workout_intent.intent_models import WorkoutIntent
from backend.workout_intent.intent_rules import ALL_INTENTS, CYCLING_INTENTS, RUNNING_INTENTS


class WorkoutIntentEngine:
    """Infer the likely physiological objective of a workout."""

    def detect(self, activity: Activity, intervals: list | None = None) -> WorkoutIntent:
        intervals = intervals or []

        if activity.workout_steps:
            intent = self._from_structured_steps(activity)
            if intent is not None:
                return intent

        if getattr(activity, "metadata", None) and getattr(activity.metadata, "source", None):
            intent = self._from_metadata(activity)
            if intent is not None:
                return intent

        if intervals:
            intent = self._from_intervals(activity, intervals)
            if intent is not None:
                return intent

        if activity.duration is not None:
            intent = self._from_duration(activity)
            if intent is not None:
                return intent

        if activity.sport == Sport.RIDE:
            intent = self._from_power_targets(activity)
            if intent is not None:
                return intent

        intent = self._from_pace_targets(activity)
        if intent is not None:
            return intent

        return WorkoutIntent(
            id="unknown",
            title="Unknown",
            confidence=0.2,
            detection_method="Insufficient evidence",
            expected_characteristics=(),
            definition=None,
        )

    def _from_structured_steps(self, activity: Activity) -> WorkoutIntent | None:
        for step in activity.workout_steps:
            intensity = step.get("intensity")
            if not intensity:
                continue
            key = self._intent_key_for_step(activity, step)
            if not key:
                continue
            definition = self._definition_for(activity.sport, key)
            if definition is None:
                continue
            return WorkoutIntent(
                id=definition.key,
                title=definition.title,
                confidence=0.95,
                detection_method="Structured Garmin workout",
                expected_characteristics=definition.success_characteristics,
                definition=definition,
            )
        return None

    def _from_metadata(self, activity: Activity) -> WorkoutIntent | None:
        if not getattr(activity, "metadata", None):
            return None
        title = None
        if hasattr(activity.metadata, "source"):
            title = getattr(activity.metadata, "source", None)
        if not title:
            return None
        if activity.sport == Sport.RUN and "run" in str(title).lower():
            return self._fallback_intent(activity, "easy_run", 0.55, "Workout metadata")
        if activity.sport == Sport.RIDE and "ride" in str(title).lower():
            return self._fallback_intent(activity, "endurance_ride", 0.55, "Workout metadata")
        return None

    def _from_intervals(self, activity: Activity, intervals: list) -> WorkoutIntent | None:
        if not intervals:
            return None
        if activity.sport == Sport.RIDE and len(intervals) >= 3:
            return self._fallback_intent(activity, "vo2_max", 0.7, "Interval structure")
        if activity.sport == Sport.RUN and len(intervals) >= 3:
            return self._fallback_intent(activity, "vo2_max", 0.72, "Interval structure")
        return None

    def _from_duration(self, activity: Activity) -> WorkoutIntent | None:
        duration = activity.duration or 0.0
        if activity.sport == Sport.RUN:
            if duration >= 90.0:
                return self._fallback_intent(activity, "long_run", 0.6, "Duration")
            if duration >= 45.0:
                return self._fallback_intent(activity, "easy_run", 0.55, "Duration")
            if duration <= 30.0:
                return self._fallback_intent(activity, "recovery_run", 0.5, "Duration")
        if activity.sport == Sport.RIDE:
            if duration >= 120.0:
                return self._fallback_intent(activity, "endurance_ride", 0.58, "Duration")
            if duration >= 60.0:
                return self._fallback_intent(activity, "tempo_ride", 0.52, "Duration")
        return None

    def _from_power_targets(self, activity: Activity) -> WorkoutIntent | None:
        return None

    def _from_pace_targets(self, activity: Activity) -> WorkoutIntent | None:
        return None

    def _fallback_intent(self, activity: Activity, key: str, confidence: float, detection_method: str) -> WorkoutIntent:
        definition = self._definition_for(activity.sport, key)
        if definition is None:
            return None
        return WorkoutIntent(
            id=definition.key,
            title=definition.title,
            confidence=confidence,
            detection_method=detection_method,
            expected_characteristics=definition.success_characteristics,
            definition=definition,
        )

    def _definition_for(self, sport: Sport, key: str):
        if sport == Sport.RIDE:
            return CYCLING_INTENTS.get(key)
        return RUNNING_INTENTS.get(key)

    def _intent_key_for_step(self, activity: Activity, step: dict) -> str:
        normalized = self._normalize_intensity(step.get("intensity"))
        duration_value = step.get("duration_value") or 0.0

        if activity.sport == Sport.RUN:
            if normalized == "easy_run" and duration_value >= 90.0:
                return "long_run"
            if normalized == "easy_run":
                return "easy_run"
            if normalized == "recovery_run":
                return "recovery_run"
            if normalized == "tempo":
                return "tempo"
            if normalized == "threshold":
                return "threshold"
            if normalized == "vo2_max":
                return "vo2_max"
            if normalized == "hill_repeats":
                return "hill_repeats"
            if normalized == "sprint_session":
                return "sprint_session"
            if normalized == "race":
                return "race"
            return normalized

        if activity.sport == Sport.RIDE:
            if normalized == "easy_run":
                return "endurance_ride"
            if normalized == "recovery_run":
                return "recovery_ride"
            if normalized == "tempo":
                return "tempo_ride"
            if normalized == "threshold":
                return "threshold"
            if normalized == "vo2_max":
                return "vo2_max"
            if normalized == "sprint_session":
                return "sprint"
            if normalized == "race":
                return "race"
            if normalized == "anaerobic":
                return "anaerobic"
            if normalized == "sweet_spot":
                return "sweet_spot"
            return normalized

        return normalized

    def _normalize_intensity(self, intensity: str) -> str:
        if not isinstance(intensity, str):
            return ""
        normalized = intensity.strip().lower().replace(" ", "_")
        mapping = {
            "easy": "easy_run",
            "recovery": "recovery_run",
            "tempo": "tempo",
            "threshold": "threshold",
            "interval": "vo2_max",
            "hill": "hill_repeats",
            "sprint": "sprint_session",
            "race": "race",
            "sweetspot": "sweet_spot",
            "anaerobic": "anaerobic",
            "sweet_spot": "sweet_spot",
        }
        return mapping.get(normalized, normalized)
