"""Observation engine: context-aware, athlete-meaningful observations from interval data.

Observations are only surfaced when they differ from what the workout type would
normally produce. Expected physiological responses are not reported as findings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Any, Optional

from backend.analysis.history_engine import _compute_fade_point


def _fmt_pace(secs: float) -> str:
    s = round(secs)
    return f"{s // 60}:{s % 60:02d}"


def _is_cycling(activity: Any) -> bool:
    sport = getattr(activity, "sport", None)
    val = getattr(sport, "value", str(sport)).lower() if sport else ""
    return val in ("ride", "cycling", "bike")


# ── Workout context ────────────────────────────────────────────────────────

@dataclass
class WorkoutContext:
    """Per-intent thresholds and expectations. Controls what counts as interesting."""
    category: str                          # vo2_max | threshold | long | speed | unknown
    # Pace: sec/km fade before it's flagged
    pace_fade_threshold: float = 8.0
    # Recovery HR: bpm total drift before flagged
    recovery_hr_threshold: float = 8.0
    # Hard interval HR: bpm total drift before flagged
    hr_drift_threshold: float = 12.0
    # Consistency: max sec/km spread to call pacing "tight"
    consistency_tight: float = 5.0
    consistency_solid: float = 10.0
    # Flags for expected vs unexpected
    pace_fade_expected: bool = False
    recovery_deterioration_expected: bool = False
    hr_drift_expected: bool = False


def _workout_context(intent: Any) -> WorkoutContext:
    """Map an intent to a WorkoutContext with appropriate thresholds."""
    intent_id = getattr(intent, "id", "") or ""
    title = (getattr(intent, "title", "") or "").lower()

    # VO₂ Max and anaerobic — very high intensity, fatigue accumulation is expected
    if intent_id in ("vo2_max", "anaerobic", "sprint_session", "hill_repeats") or "vo2" in title or "vo₂" in title:
        return WorkoutContext(
            category="vo2_max",
            pace_fade_threshold=15.0,       # small fade is normal at VO₂ intensity
            recovery_hr_threshold=14.0,     # rising recovery HR is expected
            hr_drift_threshold=20.0,        # cardiac drift is normal here
            consistency_tight=5.0,
            consistency_solid=10.0,
            pace_fade_expected=True,
            recovery_deterioration_expected=True,
            hr_drift_expected=True,
        )

    # Threshold / tempo / sweet spot — sustainable effort, drift signals a problem
    if intent_id in ("threshold", "tempo", "sweet_spot") or any(w in title for w in ("threshold", "tempo", "cruise")):
        return WorkoutContext(
            category="threshold",
            pace_fade_threshold=6.0,        # fade at threshold is unusual
            recovery_hr_threshold=7.0,
            hr_drift_threshold=10.0,
            consistency_tight=4.0,
            consistency_solid=8.0,
            pace_fade_expected=False,
            recovery_deterioration_expected=False,
            hr_drift_expected=False,
        )

    # Easy / long / recovery — drift and some fade are fine
    if intent_id in ("easy_run", "long_run", "recovery_run", "endurance_ride", "recovery_ride"):
        return WorkoutContext(
            category="long",
            pace_fade_threshold=20.0,
            recovery_hr_threshold=12.0,
            hr_drift_threshold=18.0,
            pace_fade_expected=True,
            recovery_deterioration_expected=False,
            hr_drift_expected=True,
        )

    # Default: moderate thresholds
    return WorkoutContext(
        category="unknown",
        pace_fade_threshold=8.0,
        recovery_hr_threshold=8.0,
        hr_drift_threshold=12.0,
    )


# ── Observation dataclass ──────────────────────────────────────────────────

@dataclass
class Observation:
    title: str
    text: str
    evidence: str
    coach_note: str
    learn_more: str
    confidence: float
    theme: str  # execution | heart_rate | cadence | recovery | event
    signal_count: int = 1
    unexpected: bool = False
    actionable: bool = False
    flagged_reps: List[int] = field(default_factory=list)


# ── Engine ─────────────────────────────────────────────────────────────────

class ObservationEngine:
    """Generates context-aware observations.

    Only work intervals (warmup/cooldown excluded) are analysed for pacing.
    Observations are only surfaced when they deviate from what the workout type
    would normally produce — expected physiological responses are discarded.
    """

    def generate(
        self,
        hard_intervals: List[Any],
        recovery_intervals: List[Any],
        activity: Any,
        intent: Any = None,
        baselines: Any = None,  # Optional[PersonalBaselines]
    ) -> List[Observation]:
        if len(hard_intervals) < 2:
            return []

        ctx = _workout_context(intent)
        cycling = _is_cycling(activity)

        obs: List[Observation] = []

        if baselines and baselines.session_count >= 3:
            # With history: only surface what differs from this athlete's norm
            obs.extend(self._historical_comparisons(hard_intervals, recovery_intervals, baselines))
            # Still add non-numeric observations (events, cadence, execution patterns)
            obs.extend(self._events(hard_intervals, ctx, cycling))
            obs.extend(self._cadence(hard_intervals, cycling))
        else:
            # Without history: standalone observations with context-aware thresholds
            obs.extend(self._execution(hard_intervals, ctx, cycling))
            if cycling:
                obs.extend(self._execution_power(hard_intervals, ctx))
            obs.extend(self._hr(hard_intervals, ctx))
            obs.extend(self._cadence(hard_intervals, cycling))
            obs.extend(self._recovery(hard_intervals, recovery_intervals, ctx, cycling))
            obs.extend(self._events(hard_intervals, ctx, cycling))

        return obs

    def _historical_comparisons(
        self, hard_intervals: List[Any], recovery_intervals: List[Any], baselines: Any
    ) -> List[Observation]:
        """Generate observations by comparing today to this athlete's personal baselines.
        Only surfaces what differs meaningfully from their norm."""
        obs: List[Observation] = []
        label = baselines.comparison_label

        paces = [i.avg_pace for i in hard_intervals if i.avg_pace is not None]
        hrs = [i.avg_hr for i in hard_intervals if i.avg_hr is not None]
        rec_hrs = [i.avg_hr for i in recovery_intervals if i.avg_hr is not None]

        # ── Recovery HR increase ──
        if len(rec_hrs) >= 3:
            n = len(rec_hrs)
            avg_r = sum(rec_hrs) / n
            x_mean = (n - 1) / 2
            sn = sum((i - x_mean) * (rec_hrs[i] - avg_r) for i in range(n))
            sd = sum((i - x_mean) ** 2 for i in range(n))
            today_rec = round((sn / sd) * (n - 1), 1) if sd > 0 else 0

            if baselines.typical_recovery_hr_increase is not None:
                diff = today_rec - baselines.typical_recovery_hr_increase
                baseline_r = round(baselines.typical_recovery_hr_increase)
                if diff >= 5:
                    obs.append(Observation(
                        title="Recovery More Demanding Than Usual",
                        text=f"Recovery HR increased {round(today_rec)} bpm — {round(diff)} bpm more than your typical {baseline_r} bpm across {label}.",
                        evidence=f"Today: +{round(today_rec)} bpm · Your baseline: +{baseline_r} bpm ({label})",
                        coach_note="Note whether this pattern repeats in your next session of this type.",
                        learn_more="When today's recovery HR increase meaningfully exceeds your norm, it signals the session generated more cumulative stress than usual — or conditions were more demanding.",
                        confidence=0.88, theme="recovery", signal_count=n,
                        unexpected=True, actionable=True,
                    ))
                elif diff <= -5:
                    obs.append(Observation(
                        title="Recovery Better Than Usual",
                        text=f"Recovery HR increased only {round(today_rec)} bpm — {round(abs(diff))} bpm less than your typical {baseline_r} bpm across {label}.",
                        evidence=f"Today: +{round(today_rec)} bpm · Your baseline: +{baseline_r} bpm ({label})",
                        coach_note="This is worth noting as a positive indicator. See whether it repeats.",
                        learn_more="When recovery HR deteriorates less than usual, it suggests your body managed today's stress better than typical — potentially a fitness adaptation.",
                        confidence=0.85, theme="recovery", signal_count=n,
                        unexpected=True, actionable=False,
                    ))
                # else: within normal range — do not surface

        # ── Pace consistency ──
        if len(paces) >= 4:
            today_spread = max(paces) - min(paces)
            if baselines.typical_pace_spread is not None:
                diff = today_spread - baselines.typical_pace_spread
                baseline_s = round(baselines.typical_pace_spread)
                if diff <= -4:  # Today is notably more consistent
                    obs.append(Observation(
                        title="More Consistent Than Usual",
                        text=f"Today's pacing stayed within {round(today_spread)} sec/km — {round(abs(diff))} sec/km tighter than your typical {baseline_s} sec/km for {label}.",
                        evidence=f"Today spread: {round(today_spread)} sec/km · Your baseline: {baseline_s} sec/km ({label})",
                        coach_note="Consistency like this is a reliable marker of aerobic development. Note whether it repeats.",
                        learn_more="When your pacing is tighter than your historical norm, it reflects improved effort calibration or particularly controlled execution.",
                        confidence=0.87, theme="execution", signal_count=len(paces),
                        unexpected=True, actionable=False,
                    ))
                elif diff >= 6:  # Today is notably more variable
                    obs.append(Observation(
                        title="More Variable Than Usual",
                        text=f"Today's pace varied {round(today_spread)} sec/km — {round(diff)} sec/km more than your typical {baseline_s} sec/km for {label}.",
                        evidence=f"Today spread: {round(today_spread)} sec/km · Your baseline: {baseline_s} sec/km ({label})",
                        coach_note="Note whether today's conditions (fatigue, terrain, external factors) explain the extra variability.",
                        learn_more="Greater-than-usual pace variation can indicate accumulated fatigue, external disruption, or difficulty calibrating effort for this session.",
                        confidence=0.84, theme="execution", signal_count=len(paces),
                        unexpected=True, actionable=True,
                    ))

        # ── HR drift ──
        if len(hrs) >= 4:
            n = len(hrs)
            avg_h = sum(hrs) / n
            x_mean = (n - 1) / 2
            sn = sum((i - x_mean) * (hrs[i] - avg_h) for i in range(n))
            sd = sum((i - x_mean) ** 2 for i in range(n))
            today_drift = round((sn / sd) * (n - 1), 1) if sd > 0 else 0

            if baselines.typical_hr_drift is not None:
                diff = today_drift - baselines.typical_hr_drift
                baseline_d = round(baselines.typical_hr_drift)
                if diff <= -6:
                    obs.append(Observation(
                        title="Heart Rate More Stable Than Usual",
                        text=f"HR drifted only {round(today_drift)} bpm — {round(abs(diff))} bpm less than your typical {baseline_d} bpm across {label}.",
                        evidence=f"Today drift: +{round(today_drift)} bpm · Your baseline: +{baseline_d} bpm ({label})",
                        coach_note="Lower-than-usual cardiac drift is a positive signal worth noting across sessions.",
                        learn_more="When cardiac drift is lower than your norm, it can reflect better hydration, cooler conditions, or genuine aerobic development.",
                        confidence=0.83, theme="heart_rate", signal_count=n,
                        unexpected=True, actionable=False,
                    ))
                elif diff >= 7:
                    obs.append(Observation(
                        title="More Cardiac Drift Than Usual",
                        text=f"HR drifted {round(today_drift)} bpm — {round(diff)} bpm more than your typical {baseline_d} bpm across {label}.",
                        evidence=f"Today drift: +{round(today_drift)} bpm · Your baseline: +{baseline_d} bpm ({label})",
                        coach_note="Note whether today's conditions (heat, hydration, fatigue) explain the extra drift.",
                        learn_more="Cardiac drift above your personal norm can indicate heat stress, dehydration, or accumulated fatigue from recent training.",
                        confidence=0.84, theme="heart_rate", signal_count=n,
                        unexpected=True, actionable=True,
                    ))

        # ── Fade point ──
        if len(paces) >= 4:
            today_fade = _compute_fade_point(paces)
            if baselines.typical_fade_point is not None:
                baseline_f = baselines.typical_fade_point
                if today_fade is not None and today_fade < baseline_f - 1:
                    obs.append(Observation(
                        title="Faded Earlier Than Usual",
                        text=f"Today's pace declined from rep {today_fade} — {round(baseline_f - today_fade)} reps earlier than your usual pattern across {label}.",
                        evidence=f"Today fade point: rep {today_fade} · Your baseline: rep {round(baseline_f)} ({label})",
                        coach_note="Note whether today's conditions explain the earlier fade, or whether it becomes a recurring pattern.",
                        learn_more="When fatigue sets in earlier than your norm, it often points to accumulated training load, poor sleep, or inadequate fuelling rather than a permanent fitness change.",
                        confidence=0.82, theme="execution", signal_count=len(paces),
                        unexpected=True, actionable=True,
                        flagged_reps=[today_fade],
                    ))
                elif today_fade is None and baseline_f is not None:
                    obs.append(Observation(
                        title="No Fade Today",
                        text=f"You didn't show a sustained fade — better than your typical pattern which usually sees pace drop around rep {round(baseline_f)}.",
                        evidence=f"No sustained fade detected · Your baseline fade point: rep {round(baseline_f)} ({label})",
                        coach_note="Holding pace all the way through is worth noting. See whether this pattern repeats.",
                        learn_more="Sessions without a clear fade point signal excellent pacing discipline or an unusually good day.",
                        confidence=0.83, theme="execution", signal_count=len(paces),
                        unexpected=True, actionable=False,
                    ))
                elif today_fade is not None and today_fade > baseline_f + 1:
                    obs.append(Observation(
                        title="Held On Longer Than Usual",
                        text=f"Pace held well until rep {today_fade} — {round(today_fade - baseline_f)} reps later than your usual fade point across {label}.",
                        evidence=f"Today fade point: rep {today_fade} · Your baseline: rep {round(baseline_f)} ({label})",
                        coach_note="Holding pace longer than usual is a positive performance signal worth monitoring.",
                        learn_more="A later fade point can reflect fitness progression, better pacing strategy, or favourable conditions.",
                        confidence=0.83, theme="execution", signal_count=len(paces),
                        unexpected=True, actionable=False,
                    ))

        # ── Average pace relative to baseline ──
        if len(paces) >= 3 and baselines.typical_avg_pace is not None:
            today_avg = sum(paces) / len(paces)
            diff = today_avg - baselines.typical_avg_pace  # positive = slower today
            baseline_p = baselines.typical_avg_pace
            if diff <= -6:
                obs.append(Observation(
                    title="Faster Than Your Usual",
                    text=f"Today's average interval pace was {abs(round(diff))} sec/km faster than your typical {_fmt_pace(baseline_p)}/km across {label}.",
                    evidence=f"Today avg: {_fmt_pace(today_avg)}/km · Your baseline: {_fmt_pace(baseline_p)}/km ({label})",
                    coach_note="Note whether today's conditions, rest, or tapering explain the improvement.",
                    learn_more="When average pace meaningfully beats your historical baseline, it can signal genuine fitness progression or a particularly good day.",
                    confidence=0.84, theme="execution", signal_count=len(paces),
                    unexpected=True, actionable=False,
                ))
            elif diff >= 8:
                obs.append(Observation(
                    title="Slower Than Your Usual",
                    text=f"Today's average interval pace was {round(diff)} sec/km slower than your typical {_fmt_pace(baseline_p)}/km across {label}.",
                    evidence=f"Today avg: {_fmt_pace(today_avg)}/km · Your baseline: {_fmt_pace(baseline_p)}/km ({label})",
                    coach_note="Note whether accumulated fatigue, conditions, or illness explain the slower pace today.",
                    learn_more="When pace is meaningfully below your historical baseline, it usually reflects fatigue, illness, heat, or a heavy training week — not a permanent regression.",
                    confidence=0.82, theme="execution", signal_count=len(paces),
                    unexpected=True, actionable=True,
                ))

        return obs

    # ── execution ──────────────────────────────────────────────────────

    def _execution(self, intervals: List[Any], ctx: WorkoutContext, cycling: bool) -> List[Observation]:
        # Only work intervals — warmup/cooldown are excluded by caller
        paces = [i.avg_pace for i in intervals if i.avg_pace is not None]
        if len(paces) < 3:
            return []

        obs: List[Observation] = []
        n = len(paces)
        avg = sum(paces) / n
        spread = max(paces) - min(paces)
        third = max(1, n // 3)
        first_avg = sum(paces[:third]) / third
        last_avg = sum(paces[n - third:]) / third

        # Negative split — interesting in all contexts
        if last_avg < first_avg - 5:
            diff = round(first_avg - last_avg)
            obs.append(Observation(
                title="Negative Split",
                text=f"You ran the back half {diff} sec/km faster than the front — a textbook negative split.",
                evidence=f"First third avg: {_fmt_pace(first_avg)}/km · Last third avg: {_fmt_pace(last_avg)}/km",
                coach_note="This pacing pattern is worth repeating. Note whether you can reproduce it next time.",
                learn_more="A negative split means your second half was faster than your first. It's the gold standard for endurance pacing — it signals you started within your aerobic threshold, conserved glycogen, and had reserves to spend when it mattered.",
                confidence=0.90, theme="execution", signal_count=2,
                unexpected=False, actionable=True,
            ))

        # Positive split — only flag if above the context threshold
        elif last_avg > first_avg + ctx.pace_fade_threshold:
            diff = round(last_avg - first_avg)
            is_unexpected = not ctx.pace_fade_expected
            obs.append(Observation(
                title="Pace Faded",
                text=f"Your pace dropped {diff} sec/km from the opening reps to the final reps.",
                evidence=f"First third avg: {_fmt_pace(first_avg)}/km · Last third avg: {_fmt_pace(last_avg)}/km",
                coach_note="Note whether this pattern repeats in future sessions of this type, or whether today's conditions were a factor.",
                learn_more="A positive split means the second half was slower than the first. At threshold intensity, this usually signals starting above sustainable pace. At VO₂ intensity, some fade is expected — only significant fade is worth monitoring.",
                confidence=0.87 if is_unexpected else 0.78,
                theme="execution", signal_count=2,
                unexpected=is_unexpected, actionable=True,
            ))

        # Strong finish — always interesting
        if paces[-1] < avg - 5 and n >= 4:
            diff = round(avg - paces[-1])
            obs.append(Observation(
                title="Strong Finish",
                text=f"Your final rep was {diff} sec/km faster than your average — you finished with something left.",
                evidence=f"Last rep: {_fmt_pace(paces[-1])}/km · Session avg: {_fmt_pace(avg)}/km",
                coach_note="This is worth noting. See whether this finishing pattern appears in future sessions.",
                learn_more="A strong final rep signals that pacing was conservative enough to preserve neuromuscular reserve. Athletes who regularly finish fast may have room to push average effort slightly higher over time.",
                confidence=0.88, theme="execution", signal_count=1,
                unexpected=False, actionable=False,
            ))

        # Tight consistency — always interesting, especially at VO₂
        if spread <= ctx.consistency_tight and n >= 5:
            extra = " — particularly impressive at this intensity." if ctx.category == "vo2_max" else "."
            obs.append(Observation(
                title="Exceptional Consistency",
                text=f"All {n} reps within {round(spread)} sec/km of each other{extra}",
                evidence=f"Pace range: {_fmt_pace(min(paces))} → {_fmt_pace(max(paces))} across {n} reps",
                coach_note="This level of precision is a strong performance signal. Note it for comparison in future sessions.",
                learn_more="Tight pacing consistency indicates strong aerobic development and well-calibrated effort perception. At VO₂ intensity specifically, maintaining even pacing across all reps is very difficult.",
                confidence=0.92, theme="execution", signal_count=n,
                unexpected=ctx.category == "vo2_max", actionable=False,
            ))
        elif spread <= ctx.consistency_solid and n >= 8:
            obs.append(Observation(
                title="Consistent Pacing",
                text=f"Good pacing control — {n} reps within {round(spread)} sec/km.",
                evidence=f"Pace range: {_fmt_pace(min(paces))} → {_fmt_pace(max(paces))}",
                coach_note="Consistent pacing across a long session is a reliable indicator of aerobic development.",
                learn_more="Good pacing consistency signals effective effort distribution across many reps.",
                confidence=0.80, theme="execution", signal_count=n,
                unexpected=False, actionable=False,
            ))

        # Gradual drift — only meaningful if unexpected for this workout type
        if n >= 6:
            x_mean = (n - 1) / 2
            sn = sum((i - x_mean) * (paces[i] - avg) for i in range(n))
            sd = sum((i - x_mean) ** 2 for i in range(n))
            slope = sn / sd if sd > 0 else 0
            # Only flag if slope × reps > context threshold
            total_drift = slope * (n - 1)
            if slope > 2.0 and total_drift > ctx.pace_fade_threshold:
                is_unexpected = not ctx.pace_fade_expected
                obs.append(Observation(
                    title="Gradual Pace Fade",
                    text=f"Pace drifted {round(total_drift)} sec/km slower across the session — a gradual slide, not a sudden drop.",
                    evidence=f"Linear drift of {round(slope, 1)} sec/km per rep across {n} reps",
                    coach_note="Note whether the same drift pattern appears next time under similar conditions.",
                    learn_more="Gradual pace drift is different from a sudden collapse — it's a slow, consistent decline across the session. At threshold intensity, it often indicates the effort was at or slightly above the sustainable ceiling.",
                    confidence=0.80 if is_unexpected else 0.70,
                    theme="execution", signal_count=n,
                    unexpected=is_unexpected, actionable=True,
                ))

        return obs

    # ── power (cycling) ─────────────────────────────────────────────────

    def _execution_power(self, intervals: List[Any], ctx: WorkoutContext) -> List[Observation]:
        powers = [getattr(i, "avg_power", None) for i in intervals]
        powers = [p for p in powers if p is not None]
        if len(powers) < 3:
            return []
        obs: List[Observation] = []
        n = len(powers)
        avg = sum(powers) / n
        third = max(1, n // 3)
        first_avg = sum(powers[:third]) / third
        last_avg = sum(powers[n - third:]) / third

        if last_avg > first_avg + 10:
            diff = round(last_avg - first_avg)
            obs.append(Observation(
                title="Negative Power Split",
                text=f"You produced {diff}W more power in the final third — a strong power negative split.",
                evidence=f"First third: {round(first_avg)}W · Last third: {round(last_avg)}W",
                coach_note="This is worth noting. See whether you can replicate this distribution next time.",
                learn_more="A negative power split on the bike signals efficient effort distribution and real aerobic capacity.",
                confidence=0.88, theme="execution", signal_count=2,
                unexpected=False, actionable=True,
            ))
        elif last_avg < first_avg - 15 and not ctx.pace_fade_expected:
            diff = round(first_avg - last_avg)
            obs.append(Observation(
                title="Power Fade",
                text=f"Power dropped {diff}W from opening to closing reps.",
                evidence=f"First third: {round(first_avg)}W · Last third: {round(last_avg)}W",
                coach_note="Note whether this pattern appears in future sessions at similar intensity.",
                learn_more="Power fade in structured intervals often indicates starting above sustainable FTP or insufficient recovery.",
                confidence=0.85, theme="execution", signal_count=2,
                unexpected=True, actionable=True,
            ))
        return obs

    # ── heart rate ──────────────────────────────────────────────────────

    def _hr(self, intervals: List[Any], ctx: WorkoutContext) -> List[Observation]:
        hrs = [i.avg_hr for i in intervals if i.avg_hr is not None]
        if len(hrs) < 4:
            return []

        obs: List[Observation] = []
        n = len(hrs)
        avg = sum(hrs) / n
        x_mean = (n - 1) / 2
        sn = sum((i - x_mean) * (hrs[i] - avg) for i in range(n))
        sd = sum((i - x_mean) ** 2 for i in range(n))
        slope = sn / sd if sd > 0 else 0
        total_drift = round(slope * (n - 1))

        # HR drift — only flag if above context threshold
        if total_drift >= ctx.hr_drift_threshold:
            is_unexpected = not ctx.hr_drift_expected
            obs.append(Observation(
                title="Heart Rate Climbed Throughout",
                text=f"HR rose {total_drift} bpm from your first rep to your last at the same pace.",
                evidence=f"Rep 1: {round(hrs[0])} bpm → Rep {n}: {round(hrs[-1])} bpm",
                coach_note="Note whether the same drift pattern appears in future sessions under similar conditions.",
                learn_more="Cardiac drift is when heart rate rises progressively even as pace stays constant — caused by dehydration reducing stroke volume, rising core temperature, and shifting fuel sources. At VO₂ intensity, some drift is expected. At threshold intensity, significant drift signals the effort may have been above the sustainable ceiling.",
                confidence=0.85 if is_unexpected else 0.75,
                theme="heart_rate", signal_count=n,
                unexpected=is_unexpected, actionable=False,
            ))

        # HR stable — interesting at VO₂ (expected at threshold, so lower interest there)
        elif abs(slope) < 0.5 and n >= 5:
            is_notable = ctx.category == "vo2_max"  # more interesting at VO₂
            obs.append(Observation(
                title="Heart Rate Stayed Stable",
                text=f"HR averaged {round(avg)} bpm with almost no drift across all {n} reps.",
                evidence=f"HR range: {round(min(hrs))}–{round(max(hrs))} bpm · Only {round(abs(total_drift))} bpm total drift",
                coach_note="This is a useful baseline. Note whether the same pattern holds next time.",
                learn_more="A stable heart rate across repeated hard intervals indicates the cardiovascular system is operating efficiently. At VO₂ intensity specifically, this is a strong signal of aerobic development.",
                confidence=0.85 if is_notable else 0.75,
                theme="heart_rate", signal_count=n,
                unexpected=is_notable, actionable=False,
            ))

        # High HR + tight pace — multi-signal, strong regardless of context
        paces = [i.avg_pace for i in intervals if i.avg_pace is not None]
        if len(paces) >= 4 and avg > 172:
            pace_spread = max(paces) - min(paces)
            if pace_spread <= 10:
                obs.append(Observation(
                    title="High Effort, Held Pace",
                    text=f"You held pace within {round(pace_spread)} sec/km despite averaging {round(avg)} bpm — strong execution under pressure.",
                    evidence=f"Avg HR: {round(avg)} bpm · Pace variation: {round(pace_spread)} sec/km",
                    coach_note="This is a strong performance signal worth noting for future reference.",
                    learn_more="Maintaining precise pace at very high HR requires both physical capacity and mental discipline. This combination of signals is a useful benchmark.",
                    confidence=0.83, theme="heart_rate", signal_count=2,
                    unexpected=False, actionable=False,
                ))
        return obs

    # ── cadence ─────────────────────────────────────────────────────────

    def _cadence(self, intervals: List[Any], cycling: bool) -> List[Observation]:
        cadences = [i.avg_cadence for i in intervals if i.avg_cadence is not None]
        if len(cadences) < 4:
            return []

        obs: List[Observation] = []
        n = len(cadences)
        avg = sum(cadences) / n
        spread = max(cadences) - min(cadences)
        unit = "rpm" if cycling else "spm"

        if spread <= 3 and n >= 5:
            obs.append(Observation(
                title="Rock-Steady Cadence",
                text=f"Cadence held at {round(avg)} {unit} across all {n} reps without variation.",
                evidence=f"Cadence range: {round(min(cadences))}–{round(max(cadences))} {unit} across {n} reps",
                coach_note="This is a useful baseline for cadence. Note if it changes under greater fatigue.",
                learn_more=f"{'Pedalling' if cycling else 'Running'} cadence consistency signals that neuromuscular patterns are stable under fatigue. Athletes with consistent cadence tend to have lower injury rates because mechanical loading on joints stays predictable.",
                confidence=0.88, theme="cadence", signal_count=n,
                unexpected=False, actionable=False,
            ))

        # Cadence maintained despite pace drop — only report if meaningful
        paces = [i.avg_pace for i in intervals if i.avg_pace is not None]
        if len(paces) >= 4 and len(cadences) == len(paces):
            pace_avg = sum(paces) / len(paces)
            half = len(paces) // 2
            later_slower = sum(1 for p in paces[half:] if p > pace_avg + 5)
            later_cad_ok = all(abs(c - avg) <= 4 for c in cadences[half:])
            if later_slower >= 3 and later_cad_ok:
                obs.append(Observation(
                    title="Form Held Under Fatigue",
                    text=f"Cadence stayed consistent even as pace slowed — mechanics stayed intact.",
                    evidence=f"Cadence variation: {round(spread)} {unit} despite pace dropping in the later reps",
                    coach_note="This is a useful signal for understanding how fatigue affects your mechanics.",
                    learn_more="When pace drops but cadence stays consistent, fatigue is affecting power per step, not movement pattern. This is generally a better quality of fatigue than cadence collapse.",
                    confidence=0.80, theme="cadence", signal_count=2,
                    unexpected=False, actionable=False,
                ))
        return obs

    # ── recovery ─────────────────────────────────────────────────────────

    def _recovery(self, hard_intervals: List[Any], rec_intervals: List[Any], ctx: WorkoutContext, cycling: bool) -> List[Observation]:
        obs: List[Observation] = []
        rec_hrs = [i.avg_hr for i in rec_intervals if i.avg_hr is not None]

        if len(rec_hrs) >= 4:
            n = len(rec_hrs)
            avg = sum(rec_hrs) / n
            x_mean = (n - 1) / 2
            sn = sum((i - x_mean) * (rec_hrs[i] - avg) for i in range(n))
            sd = sum((i - x_mean) ** 2 for i in range(n))
            slope = sn / sd if sd > 0 else 0
            total = round(slope * (n - 1))

            if total >= ctx.recovery_hr_threshold:
                is_unexpected = not ctx.recovery_deterioration_expected
                obs.append(Observation(
                    title="Recovery Deteriorated",
                    text=f"Recovery HR was {total} bpm higher after the final rep than the first.",
                    evidence=f"Recovery HR: {round(rec_hrs[0])} bpm after rep 1 → {round(rec_hrs[-1])} bpm after final rep",
                    coach_note="Note whether this pattern repeats in your next session of this type.",
                    learn_more="Recovery heart rate — how quickly HR drops between intervals — is a reliable real-time fatigue indicator. At VO₂ intensity, some rise across a session is expected. At threshold intensity, it's less expected and worth monitoring across sessions.",
                    confidence=0.87 if is_unexpected else 0.75,
                    theme="recovery", signal_count=n,
                    unexpected=is_unexpected, actionable=True,
                ))
            elif abs(total) <= 3 and n >= 5 and not ctx.recovery_deterioration_expected:
                # Stable recovery is most interesting when deterioration was expected (e.g. VO₂)
                is_notable = ctx.category == "vo2_max"
                obs.append(Observation(
                    title="Recovery Held Steady",
                    text=f"Recovery HR returned consistently to ~{round(avg)} bpm between every rep.",
                    evidence=f"Recovery HR variation: only {round(max(rec_hrs) - min(rec_hrs))} bpm across {n} recoveries",
                    coach_note="This is a useful aerobic fitness baseline. Note whether it holds under greater workloads.",
                    learn_more="Consistent recovery HR across multiple intervals means lactate is being cleared at a predictable rate — a marker of aerobic conditioning.",
                    confidence=0.86 if is_notable else 0.75,
                    theme="recovery", signal_count=n,
                    unexpected=is_notable, actionable=False,
                ))

        # Recovery pace — only flag if deterioration is significant
        rec_paces = [i.avg_pace for i in rec_intervals if i.avg_pace is not None]
        if len(rec_paces) >= 4:
            n = len(rec_paces)
            avg = sum(rec_paces) / n
            x_mean = (n - 1) / 2
            sn = sum((i - x_mean) * (rec_paces[i] - avg) for i in range(n))
            sd = sum((i - x_mean) ** 2 for i in range(n))
            slope = sn / sd if sd > 0 else 0
            total = round(slope * (n - 1))
            if total >= 15:
                obs.append(Observation(
                    title="Recovery Pace Slowed",
                    text=f"Recovery jogs slowed {total} sec/km across the session.",
                    evidence=f"Recovery pace: {_fmt_pace(rec_paces[0])}/km early → {_fmt_pace(rec_paces[-1])}/km late",
                    coach_note="Note whether this pattern repeats in your next similar session.",
                    learn_more="Recovery pace reflects how well the aerobic system is clearing lactate and restoring muscle function between intervals.",
                    confidence=0.78, theme="recovery", signal_count=n,
                    unexpected=True, actionable=True,
                ))
        return obs

    # ── events ─────────────────────────────────────────────────────────

    def _events(self, intervals: List[Any], ctx: WorkoutContext, cycling: bool) -> List[Observation]:
        paces = [i.avg_pace for i in intervals if i.avg_pace is not None]
        if len(paces) < 4:
            return []

        obs: List[Observation] = []
        avg = sum(paces) / len(paces)

        # Outlier rep — only middle reps, must be very different (>25 sec/km)
        for i in range(1, len(paces) - 1):
            if paces[i] > avg + 25:
                rep_num = getattr(intervals[i], "rep_number", i + 1)
                obs.append(Observation(
                    title=f"Disruption at Rep {rep_num}",
                    text=f"Rep {rep_num} was {round(paces[i] - avg)} sec/km off your average — something disrupted it.",
                    evidence=f"Rep {rep_num}: {_fmt_pace(paces[i])}/km vs session avg: {_fmt_pace(avg)}/km",
                    coach_note="If the disruption was external (terrain, traffic, etc.), this rep can be excluded from patterns. If not, note whether the same point recurs.",
                    learn_more="A single anomalous interval in an otherwise consistent session almost always has an identifiable cause — terrain, external interruption, or a brief physical issue.",
                    confidence=0.75, theme="event", signal_count=1,
                    unexpected=True, actionable=False,
                    flagged_reps=[rep_num],
                ))
                break

        # Bounce-back after a dip
        for i in range(1, len(paces) - 1):
            if paces[i] > paces[i - 1] + 10 and paces[i + 1] < paces[i] - 10:
                rep_num = getattr(intervals[i], "rep_number", i + 1)
                obs.append(Observation(
                    title="Recovered After a Difficult Rep",
                    text=f"After a tough rep {rep_num}, you came back stronger immediately.",
                    evidence=f"Rep {rep_num - 1}: {_fmt_pace(paces[i-1])}/km → Rep {rep_num}: {_fmt_pace(paces[i])}/km → Rep {rep_num + 1}: {_fmt_pace(paces[i+1])}/km",
                    coach_note="The ability to reset after a difficult rep is worth noting as a pattern.",
                    learn_more="Recovering pace after one difficult rep requires both physical capacity and mental discipline — the ability to reset without letting one bad rep spiral.",
                    confidence=0.82, theme="event", signal_count=3,
                    unexpected=False, actionable=False,
                ))
                break
        return obs
