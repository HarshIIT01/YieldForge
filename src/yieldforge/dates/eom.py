"""End-of-month (EOM) and direct anchor-offset month arithmetic."""

from __future__ import annotations

import calendar
from datetime import date


def days_in_month(year: int, month: int) -> int:
    """Return the number of calendar days in (year, month).

    Args:
        year: 4-digit calendar year.
        month: Calendar month (1..12).

    Returns:
        Number of days in the month (28..31).
    """
    return calendar.monthrange(year, month)[1]


def is_last_day_of_month(d: date) -> bool:
    """Return True if d is the last calendar day of its month.

    Args:
        d: Input date.

    Returns:
        True when d.day equals the last day of d's month.
    """
    return d.day == days_in_month(d.year, d.month)


def add_months(anchor: date, months: int, end_of_month: bool = False) -> date:
    """Compute anchor + months directly without iterative stepping.

    Always computes target year/month directly from the anchor so repeated
    calls with anchor +/- i*m never drift across shorter months (ADR-022).
    If end_of_month is True and anchor is the last day of its month, the
    result snaps to the last day of the target month. Otherwise the day is
    clamped to the target month's length.

    Args:
        anchor: Reference anchor date.
        months: Signed integer month offset (positive or negative).
        end_of_month: Whether EOM snapping applies.

    Returns:
        Target date at anchor + months.
    """
    total_months = (anchor.year * 12 + (anchor.month - 1)) + months
    target_year, zero_based_month = divmod(total_months, 12)
    target_month = zero_based_month + 1
    max_day = days_in_month(target_year, target_month)
    if end_of_month and is_last_day_of_month(anchor):
        target_day = max_day
    else:
        target_day = min(anchor.day, max_day)
    return date(target_year, target_month, target_day)
