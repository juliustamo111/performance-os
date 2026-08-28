"""Workout segmentation for canonical activities."""

from __future__ import annotations

import logging
from typing import List, Optional

from backend.models.activity import Activity, Segment, SegmentType


logger = logging.getLogger(__name__)


class Segmenter:
    """Populate an Activity with segments using available structured data."""

    def __init__(self) -> None:
        self.last_strategy: str = "STEADY"

    def segment(self, activity: Activity) -> Activity:
        """Return the activity with populated segments."""
        if activity.segments:
            return activity

        strategy = "STRUCTURED"
        segments: Optional[List[Segment]] = self._from_structured_steps(activity)
        if segments is None:
            strategy = "LAPS"
            if activity.laps:
                segments = self._from_laps(activity)
            else:
                strategy = "STEADY"
                segments = [self._single_steady_segment(activity)]

        activity.segments = segments
        self.last_strategy = strategy
        logger.info(
            "Segmentation strategy: %s | Records: %d | Laps: %d | Segments: %d",
            strategy,
            len(activity.samples),
            len(activity.laps),
            len(activity.segments),
        )
        return activity

    def _from_structured_steps(self, activity: Activity) -> Optional[List[Segment]]:
        """Use structured workout steps from the FIT file when present."""
        if not getattr(activity, "workout_steps", None):
            return None

        segments: List[Segment] = []
        for index, step in enumerate(activity.workout_steps, start=1):
            segment_type = self._map_step_type(step.get("intensity"))
            duration_value = step.get("duration_value")
            duration = float(duration_value) if duration_value is not None else None
            distance_value = None
            if step.get("duration_type") == "distance":
                distance = duration
                duration = None
            else:
                distance = None
            segments.append(
                Segment(
                    type=segment_type,
                    order=index,
                    duration=duration,
                    distance=distance,
                    avg_hr=None,
                    max_hr=None,
                    avg_power=None,
                    max_power=None,
                    avg_cadence=None,
                    avg_speed=None,
                )
            )

        return segments or None

    def _map_step_type(self, intensity: Optional[object]) -> SegmentType:
        if intensity is None:
            return SegmentType.STEADY
        normalized = str(intensity).lower()
        if "warm" in normalized:
            return SegmentType.WARMUP
        if "cool" in normalized:
            return SegmentType.COOLDOWN
        if "recovery" in normalized or normalized == "rest":
            return SegmentType.RECOVERY
        if "interval" in normalized or normalized == "active":
            return SegmentType.INTERVAL
        return SegmentType.STEADY

    def _from_laps(self, activity: Activity) -> List[Segment]:
        if not activity.laps:
            return [self._single_steady_segment(activity)]

        segments: List[Segment] = []
        for index, lap in enumerate(activity.laps, start=1):
            segment_type = self._infer_segment_type(index, len(activity.laps))
            segments.append(
                Segment(
                    type=segment_type,
                    order=index,
                    start_time=lap.start_time,
                    end_time=None,
                    duration=lap.duration,
                    distance=lap.distance,
                    avg_hr=None,
                    max_hr=None,
                    avg_power=None,
                    max_power=None,
                    avg_cadence=None,
                    avg_speed=None,
                )
            )

        if not segments:
            return [self._single_steady_segment(activity)]

        return segments

    def _infer_segment_type(self, index: int, total: int) -> SegmentType:
        if total == 1:
            return SegmentType.STEADY
        if index == 1:
            return SegmentType.WARMUP
        if index == total:
            return SegmentType.COOLDOWN
        if index % 2 == 0:
            return SegmentType.RECOVERY
        return SegmentType.INTERVAL

    def _single_steady_segment(self, activity: Activity) -> Segment:
        return Segment(
            type=SegmentType.STEADY,
            order=1,
            duration=activity.duration,
            distance=activity.distance,
            avg_hr=activity.avg_hr,
            max_hr=activity.max_hr,
            avg_power=activity.avg_power,
            max_power=activity.max_power,
            avg_cadence=activity.avg_cadence,
            avg_speed=activity.avg_speed,
        )
