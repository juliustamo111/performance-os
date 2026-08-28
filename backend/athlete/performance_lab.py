"""Performance Laboratory — analyze conditions that correlate with performance outcomes."""
from __future__ import annotations
from typing import List, Dict, Optional
from backend.athlete.athlete_models import (
    PerformanceCorrelation, WorkoutInvestigation, WorkoutMetadata
)
from backend.athlete.athlete_repository import AthleteRepository


class PerformanceLab:
    """Discover what conditions consistently lead to athlete's best performances."""

    def __init__(self, athlete_id: str, db_path: str = "backend/data/athlete.db"):
        self.athlete_id = athlete_id
        self.repo = AthleteRepository(db_path)

    def analyze_performance_correlations(self) -> List[PerformanceCorrelation]:
        """Analyze investigation data to discover performance patterns.
        
        Returns:
            List of discovered correlations between conditions and performance.
        """
        # Get all investigations for this athlete
        investigations = self.repo.get_investigations_by_athlete(self.athlete_id)
        
        if len(investigations) < 3:
            # Not enough data for meaningful analysis
            return []
        
        # Get all workouts to cross-reference
        workouts = self.repo.get_workouts(self.athlete_id)
        workout_map = {w.workout_id: w for w in workouts}
        
        correlations: List[PerformanceCorrelation] = []
        
        # Analyze satisfaction ratings across different conditions
        correlations.extend(self._analyze_sleep_patterns(investigations, workout_map))
        correlations.extend(self._analyze_fueling_patterns(investigations, workout_map))
        correlations.extend(self._analyze_hydration_patterns(investigations, workout_map))
        correlations.extend(self._analyze_leg_feel(investigations, workout_map))
        correlations.extend(self._analyze_stress_levels(investigations, workout_map))
        
        return correlations

    def _analyze_sleep_patterns(self, investigations: List[WorkoutInvestigation], 
                                workout_map: Dict[str, WorkoutMetadata]) -> List[PerformanceCorrelation]:
        """Analyze correlation between sleep and performance satisfaction."""
        correlations = []
        
        sleep_groups: Dict[str, List[int]] = {
            '<6h': [],
            '6-7h': [],
            '7-8h': [],
            '8h+': []
        }
        
        total_with_sleep = 0
        
        for inv in investigations:
            if inv.sleep_hours is None or inv.satisfaction_rating is None:
                continue
            
            total_with_sleep += 1
            hours = inv.sleep_hours
            
            if hours < 6:
                group = '<6h'
            elif hours < 7:
                group = '6-7h'
            elif hours < 8:
                group = '7-8h'
            else:
                group = '8h+'
            
            sleep_groups[group].append(inv.satisfaction_rating)
        
        if total_with_sleep < 3:
            return correlations
        
        # Find groups with enough data (at least 2 samples)
        for group_key, ratings in sleep_groups.items():
            if len(ratings) >= 2:
                avg_satisfaction = sum(ratings) / len(ratings)
                overall_avg = sum(r for inv in investigations if inv.satisfaction_rating 
                                for r in [inv.satisfaction_rating]) / len([r for inv in investigations 
                                if inv.satisfaction_rating for r in [inv.satisfaction_rating]])
                
                correlation_type = 'positive' if avg_satisfaction > overall_avg else ('negative' if avg_satisfaction < overall_avg else 'neutral')
                confidence = 'high' if len(ratings) >= 5 else ('medium' if len(ratings) >= 3 else 'low')
                
                correlations.append(PerformanceCorrelation(
                    athlete_id=self.athlete_id,
                    metric='sleep_hours',
                    value=group_key,
                    correlation_type=correlation_type,
                    evidence_count=len(ratings),
                    comparable_workouts=total_with_sleep,
                    avg_satisfaction=avg_satisfaction,
                    confidence=confidence,
                ))
        
        return correlations

    def _analyze_fueling_patterns(self, investigations: List[WorkoutInvestigation],
                                  workout_map: Dict[str, WorkoutMetadata]) -> List[PerformanceCorrelation]:
        """Analyze correlation between pre-workout fueling and performance."""
        correlations = []
        
        fueled_ratings = []
        unfueled_ratings = []
        
        for inv in investigations:
            if inv.intentional_pre_fuel is None or inv.satisfaction_rating is None:
                continue
            
            if inv.intentional_pre_fuel:
                fueled_ratings.append(inv.satisfaction_rating)
            else:
                unfueled_ratings.append(inv.satisfaction_rating)
        
        if len(fueled_ratings) >= 2:
            avg_fueled = sum(fueled_ratings) / len(fueled_ratings)
            correlations.append(PerformanceCorrelation(
                athlete_id=self.athlete_id,
                metric='pre_fuel',
                value='yes',
                correlation_type=self._determine_correlation_type(avg_fueled),
                evidence_count=len(fueled_ratings),
                comparable_workouts=len(fueled_ratings) + len(unfueled_ratings),
                avg_satisfaction=avg_fueled,
                confidence=self._determine_confidence(len(fueled_ratings)),
            ))
        
        if len(unfueled_ratings) >= 2:
            avg_unfueled = sum(unfueled_ratings) / len(unfueled_ratings)
            correlations.append(PerformanceCorrelation(
                athlete_id=self.athlete_id,
                metric='pre_fuel',
                value='no',
                correlation_type=self._determine_correlation_type(avg_unfueled),
                evidence_count=len(unfueled_ratings),
                comparable_workouts=len(fueled_ratings) + len(unfueled_ratings),
                avg_satisfaction=avg_unfueled,
                confidence=self._determine_confidence(len(unfueled_ratings)),
            ))
        
        return correlations

    def _analyze_hydration_patterns(self, investigations: List[WorkoutInvestigation],
                                    workout_map: Dict[str, WorkoutMetadata]) -> List[PerformanceCorrelation]:
        """Analyze correlation between hydration and performance."""
        correlations = []
        
        hydration_groups: Dict[str, List[int]] = {
            'poor': [],
            'average': [],
            'good': [],
            'excellent': []
        }
        
        for inv in investigations:
            if inv.hydration is None or inv.satisfaction_rating is None:
                continue
            
            if inv.hydration.lower() in hydration_groups:
                hydration_groups[inv.hydration.lower()].append(inv.satisfaction_rating)
        
        for hydration_level, ratings in hydration_groups.items():
            if len(ratings) >= 2:
                avg_satisfaction = sum(ratings) / len(ratings)
                correlations.append(PerformanceCorrelation(
                    athlete_id=self.athlete_id,
                    metric='hydration',
                    value=hydration_level,
                    correlation_type=self._determine_correlation_type(avg_satisfaction),
                    evidence_count=len(ratings),
                    comparable_workouts=sum(len(r) for r in hydration_groups.values()),
                    avg_satisfaction=avg_satisfaction,
                    confidence=self._determine_confidence(len(ratings)),
                ))
        
        return correlations

    def _analyze_leg_feel(self, investigations: List[WorkoutInvestigation],
                          workout_map: Dict[str, WorkoutMetadata]) -> List[PerformanceCorrelation]:
        """Analyze how leg feel correlates with session satisfaction."""
        correlations = []
        
        leg_feel_groups: Dict[str, List[int]] = {
            'fresh': [],
            'normal': [],
            'heavy': [],
            'dead': []
        }
        
        for inv in investigations:
            if inv.leg_feel is None or inv.satisfaction_rating is None:
                continue
            
            if inv.leg_feel.lower() in leg_feel_groups:
                leg_feel_groups[inv.leg_feel.lower()].append(inv.satisfaction_rating)
        
        for feel, ratings in leg_feel_groups.items():
            if len(ratings) >= 2:
                avg_satisfaction = sum(ratings) / len(ratings)
                correlations.append(PerformanceCorrelation(
                    athlete_id=self.athlete_id,
                    metric='leg_feel',
                    value=feel,
                    correlation_type=self._determine_correlation_type(avg_satisfaction),
                    evidence_count=len(ratings),
                    comparable_workouts=sum(len(r) for r in leg_feel_groups.values()),
                    avg_satisfaction=avg_satisfaction,
                    confidence=self._determine_confidence(len(ratings)),
                ))
        
        return correlations

    def _analyze_stress_levels(self, investigations: List[WorkoutInvestigation],
                               workout_map: Dict[str, WorkoutMetadata]) -> List[PerformanceCorrelation]:
        """Analyze correlation between stress and performance."""
        correlations = []
        
        stress_groups: Dict[str, List[int]] = {
            'low': [],
            'normal': [],
            'high': []
        }
        
        for inv in investigations:
            if inv.stress_level is None or inv.satisfaction_rating is None:
                continue
            
            if inv.stress_level.lower() in stress_groups:
                stress_groups[inv.stress_level.lower()].append(inv.satisfaction_rating)
        
        for stress_level, ratings in stress_groups.items():
            if len(ratings) >= 2:
                avg_satisfaction = sum(ratings) / len(ratings)
                correlations.append(PerformanceCorrelation(
                    athlete_id=self.athlete_id,
                    metric='stress',
                    value=stress_level,
                    correlation_type=self._determine_correlation_type(avg_satisfaction),
                    evidence_count=len(ratings),
                    comparable_workouts=sum(len(r) for r in stress_groups.values()),
                    avg_satisfaction=avg_satisfaction,
                    confidence=self._determine_confidence(len(ratings)),
                ))
        
        return correlations

    def _determine_correlation_type(self, avg_satisfaction: float, overall_avg: float = 3.0) -> str:
        """Determine if correlation is positive, negative, or neutral."""
        if avg_satisfaction > overall_avg + 0.3:
            return 'positive'
        elif avg_satisfaction < overall_avg - 0.3:
            return 'negative'
        else:
            return 'neutral'

    def _determine_confidence(self, sample_count: int) -> str:
        """Determine confidence level based on sample size."""
        if sample_count >= 8:
            return 'high'
        elif sample_count >= 4:
            return 'medium'
        else:
            return 'low'
