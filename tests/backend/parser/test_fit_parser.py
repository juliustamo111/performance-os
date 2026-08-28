from pathlib import Path

import pytest

from backend.parser.fit_parser import FitParser


def test_parse_raises_meaningful_error_for_invalid_fit_file(tmp_path):
    invalid_path = tmp_path / "invalid.fit"
    invalid_path.write_text("not a fit file", encoding="utf-8")

    parser = FitParser()

    with pytest.raises(ValueError, match="Unable to parse FIT file"):
        parser.parse(invalid_path)


def test_parse_populates_sample_metrics_from_record_frames():
    fit_path = Path("data/test/23844981214_ACTIVITY.fit")
    activity = FitParser().parse(fit_path)

    assert activity.samples
    assert any(sample.heart_rate is not None for sample in activity.samples)
    assert any(sample.cadence is not None for sample in activity.samples)


def test_parse_maps_cycling_fit_to_ride_sport():
    fit_path = Path("data/test/cycling_activity.fit")
    activity = FitParser().parse(fit_path)

    assert activity.sport == "ride"
    assert activity.samples
    assert activity.laps
