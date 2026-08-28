"""Athlete profile access and queries."""
from __future__ import annotations
from typing import List, Optional
from backend.athlete.athlete_engine import AthleteEngine
from backend.athlete.athlete_models import AthletePattern


def get_athlete_patterns(athlete_id: str) -> List[AthletePattern]:
    """Get discovered patterns for an athlete."""
    engine = AthleteEngine(athlete_id)
    
    # Get recent workouts to build patterns from
    workouts = engine.repo.get_workouts(athlete_id, limit=20)
    if not workouts:
        return []
    
    # For now, patterns are generated during ingest
    # This function can query the database or regenerate from history
    patterns: List[AthletePattern] = []
    
    # In production, would query the patterns table
    # For now, returning empty list — patterns are populated on workout ingest
    
    return patterns
