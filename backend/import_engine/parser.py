"""Parser placeholder for the import engine."""

from typing import Any, Iterable


class Parser:
    """Placeholder parser for future import normalization steps."""

    def parse(self, raw_data: Iterable[Any]) -> Iterable[Any]:
        """Parse raw import data into normalized objects."""
        raise NotImplementedError
