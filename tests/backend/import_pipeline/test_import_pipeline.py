from pathlib import Path

from backend.import_pipeline.file_discovery import discover_fit_files
from backend.import_pipeline.import_service import ImportService
from backend.models.activity import Activity, Sport


def test_discover_fit_files_recursively(tmp_path):
    nested_dir = tmp_path / "nested"
    nested_dir.mkdir()

    fit_one = tmp_path / "activity.fit"
    fit_one.write_bytes(b"fit")
    fit_two = nested_dir / "another.fit"
    fit_two.write_bytes(b"fit")
    ignored = tmp_path / "notes.txt"
    ignored.write_text("ignore me", encoding="utf-8")

    discovered = discover_fit_files(tmp_path)

    assert discovered == [fit_one, fit_two]


def test_import_service_returns_only_valid_activities(tmp_path):
    fit_one = tmp_path / "one.fit"
    fit_one.write_bytes(b"fit")
    fit_two = tmp_path / "two.fit"
    fit_two.write_bytes(b"fit")

    class StubParser:
        def parse(self, path: Path) -> Activity:
            if path.name == "one.fit":
                return Activity(id="one", source="test", sport=Sport.RUN)
            raise ValueError("bad fit")

    service = ImportService(parser=StubParser())

    imported = service.import_files([fit_one, fit_two])

    assert [activity.id for activity in imported] == ["one"]
