from datetime import datetime

from backend.analysis.segmenter import Segmenter
from backend.models.activity import Activity, Lap, SegmentType, Sport


def test_segmenter_uses_laps_when_no_structured_segments_exist():
    activity = Activity(
        id="demo",
        source="fit",
        sport=Sport.RUN,
        duration=3600.0,
        distance=10000.0,
    )
    activity.laps = [
        Lap(lap_number=1, duration=600.0, distance=2500.0),
        Lap(lap_number=2, duration=600.0, distance=2500.0),
        Lap(lap_number=3, duration=600.0, distance=2500.0),
        Lap(lap_number=4, duration=600.0, distance=2500.0),
    ]

    segmented = Segmenter().segment(activity)

    assert [segment.type for segment in segmented.segments] == [
        SegmentType.WARMUP,
        SegmentType.INTERVAL,
        SegmentType.RECOVERY,
        SegmentType.COOLDOWN,
    ]


def test_segmenter_falls_back_to_single_steady_segment():
    activity = Activity(id="demo", source="fit", sport=Sport.RUN)

    segmented = Segmenter().segment(activity)

    assert len(segmented.segments) == 1
    assert segmented.segments[0].type == SegmentType.STEADY


def test_segmenter_prints_workout_structure():
    activity = Activity(id="demo", source="fit", sport=Sport.RUN, duration=3600.0)
    activity.laps = [
        Lap(lap_number=1, duration=600.0, distance=2500.0),
        Lap(lap_number=2, duration=600.0, distance=2500.0),
        Lap(lap_number=3, duration=600.0, distance=2500.0),
        Lap(lap_number=4, duration=600.0, distance=2500.0),
    ]

    segmented = Segmenter().segment(activity)

    print("Workout")
    for segment in segmented.segments:
        name = segment.type.value.replace("warmup", "Warm-up")
        name = name.replace("interval", "Interval 1") if segment.type == SegmentType.INTERVAL else name
        name = name.replace("recovery", "Recovery 1") if segment.type == SegmentType.RECOVERY else name
        name = name.replace("cooldown", "Cooldown") if segment.type == SegmentType.COOLDOWN else name
        print(name.title())
