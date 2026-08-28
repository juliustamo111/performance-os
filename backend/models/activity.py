"""Canonical internal activity models for Performance OS.

These dataclasses define the core workout representation used across data sources.
They are intentionally source-agnostic and do not implement parsing, persistence,
or AI behavior.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Sport(str, Enum):
    """Canonical sport values used across all activity sources."""

    RUN = "run"
    RIDE = "ride"
    SWIM = "swim"
    OTHER = "other"


class SegmentType(str, Enum):
    """Canonical segment categories for structured workout breakdowns."""

    WARMUP = "warmup"
    INTERVAL = "interval"
    RECOVERY = "recovery"
    COOLDOWN = "cooldown"
    STEADY = "steady"
    RACE = "race"
    OTHER = "other"


@dataclass
class Segment:
    """Represents a logical workout segment such as warm-up, interval, or recovery."""

    type: SegmentType
    order: int
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration: Optional[float] = None
    distance: Optional[float] = None
    avg_hr: Optional[float] = None
    max_hr: Optional[float] = None
    avg_power: Optional[float] = None
    max_power: Optional[float] = None
    avg_cadence: Optional[float] = None
    avg_speed: Optional[float] = None


@dataclass
class ExecutedInterval:
    """Represents one executed interval or rep from a parsed workout."""

    id: str
    rep_number: int
    type: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    start_sample_index: Optional[int] = None
    end_sample_index: Optional[int] = None
    duration: Optional[float] = None
    distance: Optional[float] = None
    avg_hr: Optional[float] = None
    max_hr: Optional[float] = None
    avg_speed: Optional[float] = None
    max_speed: Optional[float] = None
    avg_pace: Optional[float] = None
    avg_power: Optional[float] = None
    max_power: Optional[float] = None
    avg_cadence: Optional[float] = None
    elevation_gain: Optional[float] = None
    samples: list[Sample] = field(default_factory=list)
    classification: Optional[str] = None


@dataclass
class DetectedInterval(ExecutedInterval):
    """An interval inferred from sample behavior when no workout steps are available."""

    detected: bool = True


@dataclass
class Lap:
    """Represents a lap as produced by devices such as Garmin."""

    lap_number: int
    start_time: Optional[datetime] = None
    duration: Optional[float] = None
    distance: Optional[float] = None
    raw_fields: dict = field(default_factory=dict)


@dataclass
class Sample:
    """Represents a single recorded point in a workout stream."""

    timestamp: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    elevation: Optional[float] = None
    distance: Optional[float] = None
    heart_rate: Optional[float] = None
    power: Optional[float] = None
    cadence: Optional[float] = None
    pace: Optional[float] = None
    speed: Optional[float] = None


@dataclass
class Weather:
    """Optional weather context associated with a workout."""

    temperature: Optional[float] = None
    humidity: Optional[float] = None
    condition: Optional[str] = None


@dataclass
class ActivityMetadata:
    """Import-tracking metadata for a workout artifact."""

    external_id: Optional[str] = None
    source: Optional[str] = None
    fit_filename: Optional[str] = None
    imported_at: Optional[datetime] = None
    parser_version: Optional[str] = None


@dataclass
class Activity:
    """Canonical workout model that can be populated from any data source.

    This is the central internal representation for a complete workout and is
    intentionally independent from Garmin or any other provider-specific schema.
    """

    id: str
    source: str
    sport: Sport
    start_time: Optional[datetime] = None
    duration: Optional[float] = None
    moving_time: Optional[float] = None
    elapsed_time: Optional[float] = None
    distance: Optional[float] = None
    elevation_gain: Optional[float] = None
    calories: Optional[float] = None
    avg_hr: Optional[float] = None
    max_hr: Optional[float] = None
    avg_power: Optional[float] = None
    max_power: Optional[float] = None
    avg_cadence: Optional[float] = None
    avg_speed: Optional[float] = None
    max_speed: Optional[float] = None
    device: Optional[str] = None
    perceived_effort: Optional[int] = None
    weather: Optional[Weather] = None
    metadata: Optional[ActivityMetadata] = None
    segments: list[Segment] = field(default_factory=list)
    laps: list[Lap] = field(default_factory=list)
    samples: list[Sample] = field(default_factory=list)
    workout_steps: list[dict] = field(default_factory=list)
