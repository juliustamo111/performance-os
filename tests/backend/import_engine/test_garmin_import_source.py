from pathlib import Path

from backend.import_engine.garmin import GarminImportSource


def test_garmin_import_source_uses_local_output_directory(tmp_path):
    source = GarminImportSource(output_dir=tmp_path)

    assert source.output_dir == tmp_path
    assert Path(source.output_dir).exists()
    assert Path(source.activities_dir).exists()


def test_list_activities_uses_supported_garmin_search_endpoint(tmp_path):
    source = GarminImportSource(output_dir=tmp_path)
    seen = {}

    class DummyClient:
        def connectapi(self, path):
            seen["path"] = path
            return [
                {
                    "activityId": 123,
                    "activityName": "Morning Run",
                    "startTimeGMT": "2026-01-01 00:00:00",
                    "activityType": {"typeKey": "running"},
                    "distance": 5.0,
                    "duration": 30.0,
                }
            ]

        def download(self, path):
            raise AssertionError("download should not be called during listing")

    source.client = DummyClient()

    metadata = list(source.list_activities())

    assert seen["path"] == "activitylist-service/activities/search/activities?start=0&limit=20"
    assert len(metadata) == 1
    assert metadata[0].activity_id == "123"
    assert metadata[0].activity_name == "Morning Run"
    assert metadata[0].sport == "running"


def test_download_activity_writes_metadata_and_fit_bytes(tmp_path):
    source = GarminImportSource(output_dir=tmp_path)
    seen = {}

    class DummyClient:
        def connectapi(self, path):
            seen["metadata_path"] = path
            return {"activityId": 123, "activityName": "Morning Run"}

        def download(self, path):
            seen["fit_path"] = path
            return b"FIT\x00\x01"

    source.client = DummyClient()

    result = source.download_activity("123")

    assert result["skipped"] is False
    assert seen["metadata_path"] == "activity-service/activity/123"
    assert seen["fit_path"] == "activity-service/activity/123?download=true&format=fit"
    assert (tmp_path / "activities" / "123.json").read_text(encoding="utf-8")
    assert (tmp_path / "activities" / "123.fit").read_bytes() == b"FIT\x00\x01"
