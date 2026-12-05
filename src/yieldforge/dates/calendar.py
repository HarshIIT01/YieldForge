"""Holiday calendar representation and CSV loader."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from yieldforge.errors import ValidationError


@dataclass(frozen=True, slots=True)
class Calendar:
    """Immutable business-day calendar (weekends + explicit holiday dates).

    Attributes:
        name: Calendar identifier (e.g. 'WEEKENDS', 'SAMPLE_US').
        holidays: Frozen set of holiday dates.
        is_sample: True if calendar is synthetic/sample data.
    """

    name: str
    holidays: frozenset[date] = frozenset()
    is_sample: bool = False


WEEKENDS_ONLY = Calendar(name="WEEKENDS", holidays=frozenset(), is_sample=False)


def load_calendar_csv(path: Path, name: str, is_sample: bool = False) -> Calendar:
    """Load a holiday calendar from a CSV file with columns (date, description).

    Args:
        path: Filesystem path to the UTF-8 CSV file.
        name: Calendar identifier to assign.
        is_sample: Whether the calendar is marked as synthetic/sample.

    Returns:
        Immutable Calendar instance.

    Raises:
        ValidationError: If the CSV is malformed or contains invalid ISO dates.
    """
    holidays: set[date] = set()
    try:
        with path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(line for line in fh if not line.lstrip().startswith("#"))
            if reader.fieldnames is None or "date" not in reader.fieldnames:
                raise ValidationError(
                    code="INVALID_CALENDAR",
                    message=f"Calendar CSV '{path.name}' must contain a 'date' column.",
                )
            for row in reader:
                raw_date = (row.get("date") or "").strip()
                if not raw_date:
                    continue
                try:
                    holidays.add(date.fromisoformat(raw_date))
                except ValueError as exc:
                    raise ValidationError(
                        code="INVALID_CALENDAR",
                        message=f"Invalid ISO date '{raw_date}' in calendar '{name}'.",
                    ) from exc
    except OSError as exc:
        raise ValidationError(
            code="INVALID_CALENDAR",
            message=f"Unable to read calendar file '{path.name}'.",
        ) from exc

    return Calendar(name=name, holidays=frozenset(holidays), is_sample=is_sample)
