import unittest
from datetime import datetime, timedelta, timezone

from backend.analysis.interval_engine import IntervalEngine
from backend.models.activity import Activity, Sample, Sport


class IntervalEngineTests(unittest.TestCase):
    def test_assigns_samples_to_interval_and_recovery_using_elapsed_time(self):
        activity = Activity(id="a1", source="fit", sport=Sport.RUN)
        activity.samples = [
            Sample(timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc), distance=0.0),
            Sample(timestamp=datetime(2024, 1, 1, 0, 0, 10, tzinfo=timezone.utc), distance=100.0),
            Sample(timestamp=datetime(2024, 1, 1, 0, 0, 20, tzinfo=timezone.utc), distance=200.0),
            Sample(timestamp=datetime(2024, 1, 1, 0, 0, 22, tzinfo=timezone.utc), distance=250.0),
        ]
        activity.workout_steps = [
            {"message_index": 0, "duration_type": "distance", "duration_value": 200.0, "intensity": "active"},
            {"message_index": 1, "duration_type": "time", "duration_value": 2.0, "intensity": "rest"},
        ]

        intervals = IntervalEngine().execute(activity)

        self.assertEqual(len(intervals), 2)
        self.assertEqual(intervals[0].start_sample_index, 0)
        self.assertEqual(intervals[0].end_sample_index, 3)
        self.assertEqual(intervals[1].start_sample_index, 3)
        self.assertEqual(intervals[1].end_sample_index, 4)
        self.assertEqual(intervals[0].distance, 200.0)
        self.assertEqual(intervals[0].duration, 20.0)
        self.assertEqual(intervals[0].avg_speed, 10.0)
        self.assertEqual(intervals[0].avg_pace, 100.0)

    def test_detects_intervals_when_workout_steps_are_missing(self):
        activity = Activity(id="a3", source="fit", sport=Sport.RUN)
        activity.samples = []
        base_time = datetime(2024, 1, 1, tzinfo=timezone.utc)
        for index in range(40):
            timestamp = base_time + timedelta(seconds=index)
            if 6 <= index < 16:
                speed = 3.8
                heart_rate = 155.0
            elif 22 <= index < 32:
                speed = 3.6
                heart_rate = 150.0
            else:
                speed = 2.8
                heart_rate = 118.0
            activity.samples.append(Sample(timestamp=timestamp, speed=speed, heart_rate=heart_rate))

        intervals = IntervalEngine().execute(activity)

        self.assertTrue(intervals)
        self.assertTrue(any(interval.type == "Interval" for interval in intervals))
        self.assertTrue(any(interval.classification for interval in intervals))


if __name__ == "__main__":
    unittest.main()
