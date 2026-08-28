"""Utilities for discovering FIT files from a directory tree."""

from pathlib import Path
from typing import List, Union


def discover_fit_files(directory: Union[Path, str]) -> List[Path]:
    """Return all .fit files found recursively beneath a directory."""
    root = Path(directory)
    if not root.exists():
        raise FileNotFoundError(f"Directory does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    return sorted(path for path in root.rglob("*.fit") if path.is_file())
