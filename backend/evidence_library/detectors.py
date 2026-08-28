"""Deterministic evidence detectors. Each returns one EvidenceItem or None."""
from __future__ import annotations
from typing import List, Optional
from backend.evidence_library.models import EvidenceItem
from backend.models.activity import ExecutedInterval


# ── helpers ──────────────────────────────────────────────────────────────────

def _fmt_pace(s: float) -> str:
    m, sec = divmod(int(round(s)), 60)
    return f"{m}:{sec:02d}/km"


def _fmt_hr(h: float) -> str:
    return f"{int(round(h))} bpm"


def _fmt_cad(c: float) -> str:
    return f"{int(round(c))} spm"


def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _std_dev(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    avg = _mean(vals)
    return (sum((v - avg) ** 2 for v in vals) / len(vals)) ** 0.5


def _slope(vals: List[float]) -> float:
    """OLS slope of vals ~ index."""
    n = len(vals)
    if n < 2:
        return 0.0
    xs = list(range(n))
    xm = _mean(xs)
    ym = _mean(vals)
    num = sum((xs[i] - xm) * (vals[i] - ym) for i in range(n))
    den = sum((xs[i] - xm) ** 2 for i in range(n))
    return num / den if den else 0.0


# ── detectors ─────────────────────────────────────────────────────────────────

def detect_interval_consistency(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    paces = [iv.avg_pace for iv in hard if iv.avg_pace is not None]
    if len(paces) < 3:
        return None
    avg = _mean(paces)
    std = _std_dev(paces)
    spread = max(paces) - min(paces)
    fastest = min(hard, key=lambda iv: iv.avg_pace or float("inf"))
    slowest = max(hard, key=lambda iv: iv.avg_pace or 0.0)
    importance = min(1.0, std / max(avg, 1) * 8)
    return EvidenceItem(
        title="Interval Consistency",
        category="pacing",
        question="How consistent were my hard intervals?",
        importance=importance,
        confidence=min(1.0, len(paces) / 8),
        observation=(
            f"Your {len(paces)} intervals stayed within about {spread:.0f} seconds of each other. "
            f"Rep {fastest.rep_number} was fastest at {_fmt_pace(fastest.avg_pace)}, "
            f"rep {slowest.rep_number} was slowest at {_fmt_pace(slowest.avg_pace)}."
        ),
        pattern=f"{spread:.0f}s/km between your fastest and slowest interval.",
        evidence=[
            {"label": f"Rep {fastest.rep_number} (fastest)", "value": _fmt_pace(fastest.avg_pace)},
            {"label": f"Rep {slowest.rep_number} (slowest)", "value": _fmt_pace(slowest.avg_pace)},
            {"label": "Session average", "value": _fmt_pace(avg)},
            {"label": "Spread", "value": f"{spread:.0f}s/km across {len(paces)} intervals"},
        ],
        interpretation=(
            f"The {spread:.0f}s/km difference between your fastest and slowest interval "
            f"shows {'pacing was tightly controlled from start to finish' if std < 8 else 'real variation in pace across the session — some intervals were run with significantly more effort than others'}."
        ),
    )


def detect_pace_trajectory(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    paces = [iv.avg_pace for iv in hard if iv.avg_pace is not None]
    if len(paces) < 4:
        return None
    slope = _slope(paces)
    total_change = slope * (len(paces) - 1)
    if abs(total_change) < 4:
        return None
    step = max(1, len(hard) // 4)
    sample_ivs = [hard[i] for i in range(0, len(hard), step) if hard[i].avg_pace is not None]
    evidence = [{"label": f"Rep {iv.rep_number}", "value": _fmt_pace(iv.avg_pace)} for iv in sample_ivs]
    direction = "slowed" if slope > 0 else "quickened"
    return EvidenceItem(
        title="Pace Across the Workout",
        category="pacing",
        question="Did my pace change as the workout progressed?",
        importance=min(1.0, abs(total_change) / 20),
        confidence=min(1.0, len(paces) / 10),
        observation=(
            f"Your pace gradually {direction} as the workout progressed — "
            f"a total shift of {abs(total_change):.0f}s/km from your first to last interval."
        ),
        pattern=f"{'+' if total_change >= 0 else ''}{total_change:.0f}s/km from first to last interval.",
        evidence=evidence,
        interpretation=(
            f"{'Slowing gradually across the session is typical when fatigue accumulates over repeated hard efforts' if slope > 0 else 'Quickening across the session suggests you found a rhythm as the workout developed'}."
        ),
    )


def detect_best_interval(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    with_pace = [iv for iv in hard if iv.avg_pace is not None]
    if not with_pace:
        return None
    paces = [iv.avg_pace for iv in with_pace]
    avg = _mean(paces)
    best = min(with_pace, key=lambda iv: iv.avg_pace)
    margin = avg - best.avg_pace
    evidence = [
        {"label": "Best interval pace", "value": _fmt_pace(best.avg_pace)},
        {"label": "Session average", "value": _fmt_pace(avg)},
        {"label": "Margin", "value": f"{margin:.0f}s/km faster than average"},
    ]
    if best.avg_hr is not None:
        evidence.append({"label": "Heart rate during rep", "value": _fmt_hr(best.avg_hr)})
    if best.elevation_gain is not None and best.elevation_gain > 0:
        evidence.append({"label": "Elevation gain", "value": f"+{best.elevation_gain:.0f}m"})
    return EvidenceItem(
        title=f"Strongest Interval — Rep {best.rep_number}",
        category="pacing",
        question="Which interval was my fastest?",
        importance=min(1.0, margin / 20),
        confidence=0.9,
        observation=(
            f"Rep {best.rep_number} was your fastest interval at {_fmt_pace(best.avg_pace)}, "
            f"{margin:.0f}s/km quicker than your session average."
        ),
        pattern=f"Rep {best.rep_number} ran {margin:.0f}s/km faster than the session average.",
        evidence=evidence,
        interpretation=f"Rep {best.rep_number} was where you found your best execution of the session.",
    )


def detect_most_efficient_interval(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    efficient = [(iv, iv.avg_hr / iv.avg_pace) for iv in hard if iv.avg_pace and iv.avg_hr]
    if len(efficient) < 3:
        return None
    avg_eff = _mean([e for _, e in efficient])
    best_iv, best_eff = min(efficient, key=lambda x: x[1])
    worst_iv, worst_eff = max(efficient, key=lambda x: x[1])
    ratio = worst_eff / best_eff if best_eff > 0 else 1.0
    return EvidenceItem(
        title=f"Most Efficient Interval — Rep {best_iv.rep_number}",
        category="heart_rate",
        question="When did I run the most efficiently?",
        importance=min(1.0, (ratio - 1.0) * 2),
        confidence=0.75,
        observation=(
            f"Rep {best_iv.rep_number} achieved the best balance of pace and heart rate: "
            f"{_fmt_pace(best_iv.avg_pace)} at {_fmt_hr(best_iv.avg_hr)}."
        ),
        pattern=f"Rep {best_iv.rep_number} was your most efficient interval of the session.",
        evidence=[
            {"label": f"Rep {best_iv.rep_number} — most efficient", "value": f"{_fmt_pace(best_iv.avg_pace)} @ {_fmt_hr(best_iv.avg_hr)}"},
            {"label": f"Rep {worst_iv.rep_number} — least efficient", "value": f"{_fmt_pace(worst_iv.avg_pace)} @ {_fmt_hr(worst_iv.avg_hr)}"},
        ],
        interpretation=f"Rep {best_iv.rep_number} produced the fastest pace relative to how hard your heart was working.",
    )


def detect_recovery_hr_trend(recovery: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    hrs = [(iv.rep_number, iv.avg_hr) for iv in recovery if iv.avg_hr is not None]
    if len(hrs) < 3:
        return None
    values = [h for _, h in hrs]
    total_change = values[-1] - values[0]
    if abs(total_change) < 3:
        return None
    direction = "increased" if total_change > 0 else "decreased"
    mid_idx = len(hrs) // 2
    return EvidenceItem(
        title="Recovery Heart Rate",
        category="heart_rate",
        question="How did my heart rate change between intervals?",
        importance=min(1.0, abs(total_change) / 20),
        confidence=min(1.0, len(hrs) / 8),
        observation=(
            f"Your heart rate during recoveries {direction} from {_fmt_hr(values[0])} "
            f"to {_fmt_hr(values[-1])} across the workout — a shift of {abs(total_change):.0f} bpm."
        ),
        pattern=f"{'+' if total_change >= 0 else ''}{total_change:.0f} bpm across recovery periods.",
        evidence=[
            {"label": f"Recovery {hrs[0][0]}", "value": _fmt_hr(values[0])},
            {"label": f"Recovery {hrs[mid_idx][0]}", "value": _fmt_hr(values[mid_idx])},
            {"label": f"Recovery {hrs[-1][0]}", "value": _fmt_hr(values[-1])},
        ],
        interpretation=(
            f"You started each interval with a {'higher' if total_change > 0 else 'lower'} heart rate "
            f"as the workout progressed. "
            f"{'This means your body had less time to recover between efforts.' if total_change > 0 else 'Your cardiovascular system recovered progressively better through the session.'}"
        ),
        why_this_matters=(
            "Starting each interval with a higher heart rate reduces how much cardiovascular capacity "
            "is available for that effort — which may explain why later intervals felt harder."
        ) if total_change > 5 else None,
    )


def detect_recovery_pace_trend(recovery: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    paces = [(iv.rep_number, iv.avg_pace) for iv in recovery if iv.avg_pace is not None]
    if len(paces) < 3:
        return None
    values = [p for _, p in paces]
    total_change = values[-1] - values[0]
    if abs(total_change) < 5:
        return None
    direction = "slowed down" if total_change > 0 else "sped up"
    mid_idx = len(paces) // 2
    return EvidenceItem(
        title="Recovery Pace Trend",
        category="recovery",
        question="How did my recoveries change through the workout?",
        importance=min(1.0, abs(total_change) / 40),
        confidence=min(1.0, len(paces) / 8),
        observation=f"Your recoveries gradually {direction} as the workout progressed.",
        pattern=f"Recovery pace {direction} by {abs(total_change):.0f}s/km from first to last.",
        evidence=[
            {"label": f"Recovery {paces[0][0]}", "value": _fmt_pace(values[0])},
            {"label": f"Recovery {paces[mid_idx][0]}", "value": _fmt_pace(values[mid_idx])},
            {"label": f"Recovery {paces[-1][0]}", "value": _fmt_pace(values[-1])},
        ],
        interpretation=(
            f"{'Recoveries slowing down across the session often reflects accumulating fatigue — the body naturally moves more slowly when recovering between hard efforts' if total_change > 0 else 'Recoveries speeding up across the session suggests increasing confidence and movement quality between intervals'}."
        ),
    )


def detect_heart_rate_stability(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    hrs = [iv.avg_hr for iv in hard if iv.avg_hr is not None]
    if len(hrs) < 3:
        return None
    avg = _mean(hrs)
    std = _std_dev(hrs)
    if std < 2:
        return None
    spread = max(hrs) - min(hrs)
    min_iv = min(hard, key=lambda iv: iv.avg_hr or float("inf"))
    max_iv = max(hard, key=lambda iv: iv.avg_hr or 0.0)
    return EvidenceItem(
        title="Heart Rate Across Intervals",
        category="heart_rate",
        question="Was my heart rate consistent across intervals?",
        importance=min(1.0, std / 10),
        confidence=min(1.0, len(hrs) / 8),
        observation=(
            f"Your heart rate during hard intervals ranged from {_fmt_hr(min(hrs))} (rep {min_iv.rep_number}) "
            f"to {_fmt_hr(max(hrs))} (rep {max_iv.rep_number}), a {spread:.0f} bpm spread."
        ),
        pattern=f"Heart rate varied by {spread:.0f} bpm across hard intervals.",
        evidence=[
            {"label": "Average HR", "value": _fmt_hr(avg)},
            {"label": f"Rep {min_iv.rep_number} (lowest)", "value": _fmt_hr(min(hrs))},
            {"label": f"Rep {max_iv.rep_number} (highest)", "value": _fmt_hr(max(hrs))},
        ],
        interpretation=(
            f"{'A consistent heart rate across intervals shows your cardiovascular system maintained a steady workload throughout' if spread < 10 else 'The variation in heart rate between intervals may reflect changes in pace, terrain, or the body working harder to maintain effort as fatigue accumulated'}."
        ),
    )


def detect_cadence_stability(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    cads = [iv.avg_cadence for iv in hard if iv.avg_cadence is not None]
    if len(cads) < 3:
        return None
    avg = _mean(cads)
    std = _std_dev(cads)
    if std < 1.5:
        return None
    return EvidenceItem(
        title="Cadence Consistency",
        category="cadence",
        question="Did my cadence stay consistent?",
        importance=min(1.0, std / avg * 10),
        confidence=min(1.0, len(cads) / 8),
        observation=f"Your cadence averaged {_fmt_cad(avg)} and stayed within ±{std:.1f} steps per minute across {len(cads)} intervals.",
        pattern=f"Cadence ranged from {_fmt_cad(min(cads))} to {_fmt_cad(max(cads))}.",
        evidence=[
            {"label": "Average cadence", "value": _fmt_cad(avg)},
            {"label": "Range", "value": f"{_fmt_cad(min(cads))} – {_fmt_cad(max(cads))}"},
        ],
        interpretation=(
            f"{'A consistent cadence throughout shows stable stride mechanics — your running form held across all intervals' if std < 3 else 'Cadence variation across intervals often reflects terrain changes, fatigue, or natural effort adjustments between reps'}."
        ),
    )


def detect_cadence_drop(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    cads = [iv.avg_cadence for iv in hard if iv.avg_cadence is not None]
    if len(cads) < 4:
        return None
    mid = len(cads) // 2
    first_avg = _mean(cads[:mid])
    second_avg = _mean(cads[mid:])
    drop = first_avg - second_avg
    if abs(drop) < 2:
        return None
    direction = "dropped" if drop > 0 else "increased"
    return EvidenceItem(
        title="Cadence Trend",
        category="cadence",
        question="Did my stride rate change through the workout?",
        importance=min(1.0, abs(drop) / 10),
        confidence=0.8,
        observation=(
            f"Your cadence {direction} from {_fmt_cad(first_avg)} in the first half "
            f"to {_fmt_cad(second_avg)} in the second half."
        ),
        pattern=f"Cadence {direction} by {abs(drop):.1f} steps per minute half-to-half.",
        evidence=[
            {"label": "First half average", "value": _fmt_cad(first_avg)},
            {"label": "Second half average", "value": _fmt_cad(second_avg)},
            {"label": "Change", "value": f"{'+' if -drop >= 0 else ''}{-drop:.1f} spm"},
        ],
        interpretation=(
            f"{'Stride rate declining in the second half is a common sign of neuromuscular fatigue — the legs taking slightly shorter steps under load' if drop > 0 else 'Stride rate increasing across the session suggests your running mechanics became more fluid as the workout developed'}."
        ),
    )


def detect_turning_point(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    """Find the first rep that was noticeably slower than the session average."""
    paces = [iv.avg_pace for iv in hard if iv.avg_pace is not None]
    if len(paces) < 5:
        return None
    avg = _mean(paces)
    std = _std_dev(paces)
    threshold = avg + std
    turning = None
    for iv in hard:
        if iv.avg_pace is not None and iv.avg_pace > threshold:
            turning = iv
            break
    if turning is None:
        return None
    rep_idx = next((i for i, iv in enumerate(hard) if iv.rep_number == turning.rep_number), None)
    if rep_idx is None:
        return None
    pct_through = round((rep_idx + 1) / len(hard) * 100)
    return EvidenceItem(
        title=f"Turning Point — Rep {turning.rep_number}",
        category="execution",
        question="When did the workout change?",
        importance=min(1.0, (1.0 - rep_idx / len(hard)) * 1.2),
        confidence=0.8,
        observation=(
            f"Rep {turning.rep_number} was the first interval noticeably slower than the rest of the workout "
            f"({_fmt_pace(turning.avg_pace)}, compared to a session average of {_fmt_pace(avg)})."
        ),
        pattern=f"First noticeable slowdown at rep {turning.rep_number} of {len(hard)} — {pct_through}% through the session.",
        evidence=[
            {"label": f"Rep {turning.rep_number} pace", "value": _fmt_pace(turning.avg_pace)},
            {"label": "Session average", "value": _fmt_pace(avg)},
            {"label": "Position in session", "value": f"Rep {turning.rep_number} of {len(hard)}"},
        ],
        interpretation=(
            f"The workout shifted at rep {turning.rep_number}. "
            f"{'This happened early — which may reflect terrain, accumulated fatigue, or a specific effort in that interval' if pct_through < 50 else 'The session held quality through the first half before this change'}."
        ),
        why_this_matters="This is the moment the session changed — everything before and after can be understood in context of this point.",
    )


def detect_strong_finish(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    if len(hard) < 5:
        return None
    paces = [iv.avg_pace for iv in hard if iv.avg_pace is not None]
    avg = _mean(paces)
    n_last = max(2, len(hard) // 4)
    last_paces = [iv.avg_pace for iv in hard[-n_last:] if iv.avg_pace is not None]
    if not last_paces:
        return None
    last_avg = _mean(last_paces)
    delta = avg - last_avg
    if delta < 3:
        return None
    return EvidenceItem(
        title="Strong Finish",
        category="execution",
        question="Did I have anything left at the end?",
        importance=min(1.0, delta / 15),
        confidence=0.75,
        observation=(
            f"Your final {n_last} intervals averaged {_fmt_pace(last_avg)}, "
            f"{delta:.0f}s/km faster than your session average of {_fmt_pace(avg)}."
        ),
        pattern=f"Finished {delta:.0f}s/km faster than the session average.",
        evidence=[
            {"label": "Session average", "value": _fmt_pace(avg)},
            {"label": f"Final {n_last} rep average", "value": _fmt_pace(last_avg)},
            {"label": "Difference", "value": f"{delta:.0f}s/km faster than average"},
        ],
        interpretation=f"Running the final intervals above your session average shows you had reserve capacity in the closing stages of the workout.",
    )


def detect_positive_negative_split(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    paces = [(iv.rep_number, iv.avg_pace) for iv in hard if iv.avg_pace is not None]
    if len(paces) < 4:
        return None
    mid = len(paces) // 2
    first_avg = _mean([p for _, p in paces[:mid]])
    second_avg = _mean([p for _, p in paces[mid:]])
    delta = second_avg - first_avg
    if abs(delta) < 3:
        return None
    split_type = "Positive split" if delta > 0 else "Negative split"
    return EvidenceItem(
        title=f"{split_type}",
        category="pacing",
        question="Was the second half harder than the first?",
        importance=min(1.0, abs(delta) / 20),
        confidence=0.9,
        observation=(
            f"The first half of your workout averaged {_fmt_pace(first_avg)}, "
            f"the second half averaged {_fmt_pace(second_avg)}."
        ),
        pattern=f"Second half was {abs(delta):.0f}s/km {'slower' if delta > 0 else 'faster'} than the first.",
        evidence=[
            {"label": "First half average", "value": _fmt_pace(first_avg)},
            {"label": "Second half average", "value": _fmt_pace(second_avg)},
            {"label": "Difference", "value": f"{abs(delta):.0f}s/km ({split_type.lower()})"},
        ],
        interpretation=(
            f"{'A positive split — slowing in the second half — is common when the early pace is slightly too ambitious or fatigue accumulates' if delta > 0 else 'A negative split — getting faster in the second half — shows strong pacing control or a deliberate build through the session'}."
        ),
    )


def detect_execution_consistency(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    paces = [iv.avg_pace for iv in hard if iv.avg_pace is not None]
    if len(paces) < 3:
        return None
    avg = _mean(paces)
    std = _std_dev(paces)
    cv = (std / avg) * 100 if avg > 0 else 0.0
    spread = max(paces) - min(paces)
    if cv < 1.5:
        return None
    consistency_desc = "highly consistent" if cv < 3 else "consistent" if cv < 5 else "variable"
    return EvidenceItem(
        title="Pacing Repeatability",
        category="execution",
        question="How repeatable were my efforts?",
        importance=min(1.0, cv / 8),
        confidence=min(1.0, len(paces) / 10),
        observation=(
            f"Your {len(paces)} intervals were {consistency_desc} — "
            f"the fastest and slowest were {spread:.0f}s/km apart around an average of {_fmt_pace(avg)}."
        ),
        pattern=f"Fastest and slowest intervals within {spread:.0f}s/km of each other.",
        evidence=[
            {"label": "Average pace", "value": _fmt_pace(avg)},
            {"label": "Fastest interval", "value": _fmt_pace(min(paces))},
            {"label": "Slowest interval", "value": _fmt_pace(max(paces))},
            {"label": "Total spread", "value": f"{spread:.0f}s/km"},
        ],
        interpretation=(
            f"{'Running {n} intervals within {s}s of each other shows strong pacing discipline — the effort level was controlled and repeatable throughout'.format(n=len(paces), s=int(spread)) if cv < 3 else 'Natural variation between intervals is normal — it reflects terrain, fatigue, and the reality of executing repeated hard efforts'}."
        ),
    )


def detect_workout_completion(all_intervals: List[ExecutedInterval], planned_reps: int) -> Optional[EvidenceItem]:
    hard = [iv for iv in all_intervals if iv.type.lower() == "interval"]
    actual = len(hard)
    if planned_reps <= 0:
        return None
    completion_pct = round((actual / planned_reps) * 100)
    missing = planned_reps - actual
    if missing <= 0:
        return EvidenceItem(
            title="Workout Completion",
            category="execution",
            question="Did I complete today's session?",
            importance=0.3,
            confidence=1.0,
            observation=f"You completed all {actual} planned intervals.",
            pattern=f"Full session — {actual} of {planned_reps} intervals completed.",
            evidence=[
                {"label": "Planned", "value": f"{planned_reps} reps"},
                {"label": "Completed", "value": f"{actual} reps"},
            ],
            interpretation="The full session was executed as planned.",
        )
    return EvidenceItem(
        title="Workout Completion",
        category="execution",
        question="Did I complete today's session?",
        importance=min(1.0, missing / planned_reps * 3),
        confidence=1.0,
        observation=f"You completed {actual} of {planned_reps} planned intervals.",
        pattern=f"{completion_pct}% of the session completed — {missing} interval{'s' if missing > 1 else ''} short.",
        evidence=[
            {"label": "Planned", "value": f"{planned_reps} reps"},
            {"label": "Completed", "value": f"{actual} reps"},
            {"label": "Remaining", "value": str(missing)},
        ],
        interpretation=f"The session ended {missing} interval{'s' if missing > 1 else ''} before the prescribed volume.",
    )


def detect_most_interesting_observation(hard: List[ExecutedInterval]) -> Optional[EvidenceItem]:
    """Interval with highest combined z-score across pace and HR."""
    with_both = [iv for iv in hard if iv.avg_pace is not None and iv.avg_hr is not None]
    if len(with_both) < 4:
        return None
    paces = [iv.avg_pace for iv in with_both]
    hrs = [iv.avg_hr for iv in with_both]
    pace_avg = _mean(paces)
    hr_avg = _mean(hrs)
    pace_std = _std_dev(paces)
    hr_std = _std_dev(hrs)
    if pace_std == 0 and hr_std == 0:
        return None
    scored = []
    for iv in with_both:
        pz = abs(iv.avg_pace - pace_avg) / pace_std if pace_std > 0 else 0
        hz = abs(iv.avg_hr - hr_avg) / hr_std if hr_std > 0 else 0
        scored.append((pz + hz, iv))
    total_score, iv = max(scored, key=lambda x: x[0])
    if total_score < 1.2:
        return None
    pace_diff = iv.avg_pace - pace_avg
    hr_diff = iv.avg_hr - hr_avg
    obs_parts = []
    if abs(pace_diff) > 5:
        obs_parts.append(f"pace was {abs(pace_diff):.0f}s/km {'slower' if pace_diff > 0 else 'faster'} than the session average")
    if abs(hr_diff) > 3:
        obs_parts.append(f"heart rate was {abs(hr_diff):.0f} bpm {'higher' if hr_diff > 0 else 'lower'} than average")
    if not obs_parts:
        return None
    evidence = [
        {"label": "Pace", "value": f"{_fmt_pace(iv.avg_pace)} (avg: {_fmt_pace(pace_avg)})"},
        {"label": "Heart rate", "value": f"{_fmt_hr(iv.avg_hr)} (avg: {_fmt_hr(hr_avg)})"},
    ]
    if iv.elevation_gain is not None and iv.elevation_gain > 0:
        evidence.append({"label": "Elevation gain", "value": f"+{iv.elevation_gain:.0f}m"})
    return EvidenceItem(
        title=f"Most Unusual Interval — Rep {iv.rep_number}",
        category="execution",
        question="Which interval stood out from the rest?",
        importance=min(1.0, total_score / 5),
        confidence=0.85,
        observation=f"Rep {iv.rep_number} stood out clearly from the rest of the session — {' and '.join(obs_parts)}.",
        pattern=f"Rep {iv.rep_number} differed more from average than any other interval.",
        evidence=evidence,
        interpretation=(
            f"Rep {iv.rep_number} was the interval where something was most different from the rest of the session. "
            f"This could reflect terrain, a tactical decision, fatigue, or an external event."
        ),
    )
