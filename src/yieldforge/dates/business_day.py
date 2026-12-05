"""Business-day predicate and date adjustment rules."""

from __future__ import annotations

from datetime import date, timedelta

from yieldforge.dates.calendar import Calendar
from yieldforge.domain.enums import BusinessDayConvention

_WEEKEND_WEEKDAYS = frozenset({5, 6})


def is_business_day(d: date, calendar: Calendar) -> bool:
    """Return True if d is a weekday (Mon-Fri) and not a calendar holiday.

    Args:
        d: Date to check.
        calendar: Holiday calendar.

    Returns:
        True when d is a business day.
    """
    return d.weekday() not in _WEEKEND_WEEKDAYS and d not in calendar.holidays


def _step_to_business_day(d: date, calendar: Calendar, step: int) -> date:
    """Step forward (+1) or backward (-1) until a business day is reached."""
    current = d
    delta = timedelta(days=step)
    while not is_business_day(current, calendar):
        current += delta
    return current


def adjust_date(
    d: date,
    convention: BusinessDayConvention,
    calendar: Calendar,
) -> date:
    """Adjust a date according to a BusinessDayConvention and Calendar.

    Args:
        d: Unadjusted date.
        convention: Business-day adjustment rule.
        calendar: Holiday calendar.

    Returns:
        Adjusted business date.
    """
    if convention == BusinessDayConvention.UNADJUSTED or is_business_day(d, calendar):
        return d
    if convention == BusinessDayConvention.FOLLOWING:
        return _step_to_business_day(d, calendar, 1)
    if convention == BusinessDayConvention.PRECEDING:
        return _step_to_business_day(d, calendar, -1)
    # MODIFIED_FOLLOWING: move forward unless crossing a month boundary, then precede.
    following = _step_to_business_day(d, calendar, 1)
    if following.month != d.month:
        return _step_to_business_day(d, calendar, -1)
    return following
