"""Relevance engine: ranks observations, returns top 3, generates verdict and recommendation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from backend.analysis.observation_engine import Observation


@dataclass
class RankedObservation:
    rank: int
    title: str
    text: str
    evidence: str
    coach_note: str
    learn_more: str
    confidence: float
    theme: str
    flagged_reps: List[int]


@dataclass
class Verdict:
    title: str
    subtitle: str
    category: str  # excellent | good | warning | concern


class RelevanceEngine:

    def rank(self, observations: List[Observation]) -> List[RankedObservation]:
        if not observations:
            return []
        scored = sorted(observations, key=lambda o: -self._score(o))
        selected: List[Observation] = []
        used_themes: set = set()
        for obs in scored:
            if obs.theme not in used_themes:
                used_themes.add(obs.theme)
                selected.append(obs)
            if len(selected) >= 3:
                break
        # Do NOT pad to 3 — only surface what is genuinely meaningful
        return [
            RankedObservation(
                rank=i + 1,
                title=obs.title,
                text=obs.text,
                evidence=obs.evidence,
                coach_note=obs.coach_note,
                learn_more=obs.learn_more,
                confidence=obs.confidence,
                theme=obs.theme,
                flagged_reps=obs.flagged_reps,
            )
            for i, obs in enumerate(selected)
        ]

    def generate_verdict(self, observations: List[Observation], ranked: List[RankedObservation]) -> Verdict:
        if not observations:
            return Verdict(
                title="Session Complete",
                subtitle="Upload more workouts to unlock personalised insights.",
                category="good",
            )

        # Collect themes from top observations
        top_themes = {o.theme for o in observations if self._score(o) > 1.2}
        has_fade = any("fade" in o.title.lower() or "faded" in o.text.lower() for o in observations)
        has_negative_split = any("negative split" in o.title.lower() for o in observations)
        has_strong_finish = any("strong finish" in o.title.lower() for o in observations)
        has_rec_deteriorated = any("deteriorated" in o.title.lower() or "deteriorated" in o.text.lower() for o in observations)
        has_consistent = any("consistent" in o.title.lower() or "exceptional" in o.title.lower() for o in observations)
        has_disruption = any(o.theme == "event" and o.unexpected for o in observations)

        if has_negative_split and not has_fade:
            return Verdict(
                title="Strong Negative Split",
                subtitle="You became faster as the workout progressed — the mark of well-managed effort.",
                category="excellent",
            )
        if has_strong_finish and not has_fade and not has_rec_deteriorated:
            return Verdict(
                title="Excellent Execution",
                subtitle="Controlled pacing throughout with a strong finish. Well executed.",
                category="excellent",
            )
        if has_consistent and not has_fade and not has_rec_deteriorated:
            return Verdict(
                title="Precise Execution",
                subtitle="Exceptional pacing consistency throughout the session.",
                category="excellent",
            )
        if has_rec_deteriorated and has_fade:
            return Verdict(
                title="Recovery Limited Execution",
                subtitle="Your pace held initially, but recovery deteriorated — your body was under accumulating stress.",
                category="warning",
            )
        if has_rec_deteriorated:
            return Verdict(
                title="Recovery Worth Monitoring",
                subtitle="Your pace was strong, but recovery became progressively less effective after the midpoint.",
                category="warning",
            )
        if has_fade:
            return Verdict(
                title="Pace Faded",
                subtitle="Good early effort, but the session got harder to sustain as it progressed.",
                category="warning",
            )
        if has_disruption:
            return Verdict(
                title="Solid Session",
                subtitle="One interval stood out as anomalous — likely an external disruption. The rest of the session was well executed.",
                category="good",
            )
        if "heart_rate" in top_themes and not has_fade:
            return Verdict(
                title="Controlled Effort",
                subtitle="Solid execution with notable cardiovascular patterns worth understanding.",
                category="good",
            )
        return Verdict(
            title="Solid Session",
            subtitle="Well executed. Review the observations below for what stood out.",
            category="good",
        )

    def watch_for(self, observations: List[Observation]) -> str:
        """Surface what to monitor next time — never prescribe workout changes."""
        actionable = [o for o in observations if o.actionable]
        if not observations:
            return "Complete a few more sessions to unlock personalised patterns."
        if not actionable:
            return "Today's execution was strong. See whether the same pacing control carries into your next similar session."
        top = max(actionable, key=lambda o: self._score(o))
        text = top.text.lower()
        if top.theme == "execution":
            if "faded" in text or "fade" in text:
                return "Pace became harder to sustain toward the end. Watch whether this pattern appears in your next similar session, or whether today was an exception."
            if "negative split" in text:
                return "Today's pacing built well across the session. See if you can replicate the same rhythm next time."
            if "drift" in text:
                return "Gradual pace drift appeared across the session. Note whether the same pattern shows up next time, or whether today's conditions played a role."
        if top.theme == "recovery":
            if "deteriorated" in text or "progressively" in text:
                return "Recovery HR increased across the workout. Watch whether this pattern repeats in your next session of this type."
            return "Recovery pace was slowing late in the session. Monitor whether this is a recurring pattern or a one-off."
        if top.theme == "heart_rate":
            if "climbed" in text:
                return "Cardiac drift was noticeable today. Note whether the same pattern appears under similar conditions next time."
        if top.theme == "event":
            return "One rep stood out as anomalous. If the disruption was external, discount it. If not, watch whether it recurs at the same point in future sessions."
        return "Review the observations above and notice whether any of these patterns appear in your next similar session."

    def _score(self, obs: Observation) -> float:
        score = obs.confidence
        if obs.unexpected:
            score += 0.40
        if obs.actionable:
            score += 0.30
        text_blob = f"{obs.title} {obs.text} {obs.evidence}".lower()
        if "your baseline" in text_blob or "your typical" in text_blob or "your usual" in text_blob:
            score += 0.20
        score += min(obs.signal_count * 0.05, 0.30)
        return score
