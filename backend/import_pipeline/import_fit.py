"""CLI entry point for importing FIT files from a directory."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from backend.import_pipeline.file_discovery import discover_fit_files
from backend.import_pipeline.import_service import ImportService


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python3 -m backend.import_pipeline.import_fit <directory>")
        raise SystemExit(1)

    directory = Path(sys.argv[1]).expanduser().resolve()
    fit_files = discover_fit_files(directory)
    service = ImportService()
    imported = service.import_files(fit_files)

    print(f"Imported: {len(imported)} activities")
    print(f"Failed: {len(fit_files) - len(imported)}")


if __name__ == "__main__":
    main()
