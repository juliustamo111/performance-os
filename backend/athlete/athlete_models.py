"""Athlete Intelligence data models."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class AthleteBaseline:
    """Rolling baseline for a specific workout type."""
    athlete_id: str
    workout_type: str  # intervals, threshold, vo2, easy, long_run, etc.
    sport: str  # running, cycling
    
    # Pacing metrics
    avg_interval_pace: Optional[float] = None
    pace_consistency_cv: Optional[float] = None  # coefficient of variation
    pace_fade_total: Optional[float] = None  # total change from first to last
    
    # Heart rate metrics
    avg_interval_hr: Optional[float] = None
    recovery_hr_increase: Optional[float] = None  # bpm increase from start to end
    hr_stability_std: Optional[float] = None
    
    # Cadence metrics
    avg_cadence: Optional[float] = None
    cadence_stability_std: Optional[float] = None
    
    # Execution metrics
    execution_consistency: Optional[float] = None
    completion_rate: Optional[float] = None  # % of planned workouts completed
    
    # Recovery metrics
    recovery_pace_avg: Optional[float] = None
    recovery_duration_avg: Optional[float] = None
    
    # Metadata
    sample_count: int = 0
    last_updated: Optional[datetime] = None


@dataclass
class AthleterTrend:
    """Track changes in athlete metrics over time."""
    athlete_id: str
    workout_type: str
    sport: str
    metric: str  # pace_consistency, recovery_hr, cadence_stability, etc.
    
    direction: str  # improving, stable, declining, unknown
    magnitude: Optional[float] = None  # how much change
    confidence: float = 0.0  # 0-1 confidence in the trend
    sample_count: int = 0
    time_period_days: int = 30  # rolling window
    
    last_updated: Optional[datetime] = None


@dataclass
class AthleteTendency:
    """Athlete behavioral patterns learned over time."""
    athlete_id: str
    workout_type: str
    sport: str
    
    tendency: str  # usually_starts_conservatively, fades_late, strong_finisher, etc.
    confidence: float  # 0-1
    evidence_count: int  # how many workouts support this
    last_updated: Optional[datetime] = None


@dataclass
class WorkoutEvidence:
    """Persisted evidence from a single workout."""
    athlete_id: str
    workout_id: str
    
    title: str
    category: str
    question: Optional[str]
    observation: str
    pattern: str
    evidence: list  # [{"label": str, "value": str}]
    interpretation: str
    why_this_matters: Optional[str]
    
    importance: float
    confidence: float
    novelty: float  # 0-1, how different from baseline
    actionability: float  # 0-1, how actionable
    athlete_relevance: float  # 0-1, based on athlete history
    overall_priority: float  # 0-1, final ranking
    
    created_at: Optional[datetime] = None


@dataclass
class WorkoutMetadata:
    """Metadata for a stored workout."""
    athlete_id: str
    workout_id: str
    
    date: datetime
    sport: str
    workout_type: str  # intervals, threshold, easy, long_run, etc.
    objective: Optional[str]
    workout_name: Optional[str]
    
    duration: Optional[float]  # seconds
    distance: Optional[float]  # meters
    elevation_gain: Optional[float]  # meters
    
    completed_intervals: int
    planned_intervals: int
    completion_rate: float  # 0-1
    
    # Simplified metrics
    avg_hard_pace: Optional[float]
    avg_hard_hr: Optional[float]
    avg_cadence: Optional[float]
    recovery_hr_increase: Optional[float]
    pace_fade_total: Optional[float]
    
    stored_at: Optional[datetime] = None


@dataclass
class NoveltyAssessment:
    """Assessment of how novel a metric is for this athlete."""
    metric: str
    value: float
    baseline: Optional[float]
    deviation_std: Optional[float]  # how many std devs from baseline
    is_novel: bool  # True if meaningfully different from baseline
    novelty_score: float  # 0-1
    explanation: Optional[str] = None


@dataclass
class AthletePattern:
    """A discovered pattern about this athlete."""
    athlete_id: str
    
    title: str  # "You usually start conservatively"
    pattern_type: str  # baseline_comparison, trend, tendency, anomaly
    
    metric: str
    athlete_value: float
    baseline_value: Optional[float]
    comparison_text: str  # "2 sec/km faster than your typical VO2 sessions"
    
    workout_type_context: str
    confidence: float
    
    is_positive: Optional[bool] = None  # True=improvement, False=regression, None=neutral


@dataclass
class AthleteProfile:
    """Complete athlete profile."""
    athlete_id: str
    
    baselines: dict[str, dict[str, AthleteBaseline]] = field(default_factory=dict)  # {sport: {workout_type: baseline}}
    trends: list[AthleterTrend] = field(default_factory=list)
    tendencies: list[AthleteTendency] = field(default_factory=list)
    
    workout_count: int = 0
    last_workout_date: Optional[datetime] = None
    
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class AthleteIdentity:
    """Core athlete identity and physiology."""
    athlete_id: str
    sex: Optional[str] = None  # 'M', 'F', or None
    date_of_birth: Optional[datetime] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    primary_sport: Optional[str] = None  # 'running', 'cycling', etc.
    experience_level: Optional[str] = None  # 'beginner', 'intermediate', 'advanced'
    primary_goal: Optional[str] = None  # '10K', 'Marathon', '70.3', 'FTP', etc.
    
    measured_max_hr: Optional[float] = None
    resting_hr: Optional[float] = None
    threshold_hr: Optional[float] = None
    ftp: Optional[float] = None  # Cycling: watts
    threshold_pace: Optional[float] = None  # Running: seconds/km
    vo2_max: Optional[float] = None
    
    training_block: Optional[str] = None
    race_date: Optional[datetime] = None
    
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class WorkoutInvestigation:
    """Post-workout reflection data."""
    athlete_id: str
    workout_id: str
    
    # Session satisfaction
    satisfaction_rating: Optional[int] = None  # 1-5 stars
    
    # Physical sensations
    leg_feel: Optional[str] = None  # 'fresh', 'normal', 'heavy', 'dead'
    mental_focus: Optional[str] = None  # 'very_low', 'low', 'normal', 'high', 'locked_in'
    
    # Pre-workout preparation
    intentional_pre_fuel: Optional[bool] = None
    pre_fuel_carbs_g: Optional[int] = None  # 0-30, 30-60, 60-90, 90-120, 120+
    pre_caffeine: Optional[str] = None  # 'none', 'low', 'medium', 'high'
    sleep_hours: Optional[float] = None
    resting_hr_morning: Optional[int] = None
    stress_level: Optional[str] = None  # 'low', 'normal', 'high'
    
    # During-workout (for sessions >= 60 min)
    during_fuel_carbs_g: Optional[int] = None  # 0-30, 30-60, 60-90, 90-120, 120+
    hydration: Optional[str] = None  # 'poor', 'average', 'good', 'excellent'
    electrolytes: Optional[str] = None  # 'none', 'some', 'regularly'
    gi_discomfort: Optional[str] = None  # 'none', 'mild', 'moderate', 'severe'
    
    created_at: Optional[datetime] = None


@dataclass
class PerformanceCorrelation:
    """Discovered relationship between conditions and performance."""
    athlete_id: str
    metric: str  # e.g., 'sleep_hours', 'pre_fuel_carbs', 'hydration', 'stress_level'
    value: str  # e.g., '7.5h+', '90-120g', 'good', 'low'
    
    correlation_type: str  # 'positive', 'negative', 'neutral'
    evidence_count: int  # How many sessions showed this pattern
    comparable_workouts: int  # Total similar workouts in baseline for comparison
    
    avg_satisfaction: float  # Average satisfaction rating with this condition
    confidence: str  # 'low', 'medium', 'high' based on evidence_count
    
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
