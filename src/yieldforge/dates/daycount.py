"""Day-count fraction calculations for all six supported conventions."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from yieldforge.domain.enums import DayCount, Frequency
from yieldforge.errors import ValidationError
from yieldforge.money import decimal_context

if TYPE_CHECKING:
    from yieldforge.domain.models import Period


def is_leap_year(year: int) -> bool:
    """Return True if year is a Gregorian leap year.

    Args:
        year: 4-digit calendar year.

    Returns:
        True for leap years, False otherwise.
    """
    return (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)


def _is_last_day_of_feb(d: date) -> bool:
    """Return True if d is Feb 28 (non-leap) or Feb 29 (leap)."""
    return d.month == 2 and (d.day == 29 or (d.day == 28 and not is_leap_year(d.year)))


def _thirty_360_us_days(start: date, end: date) -> int:
    """Compute 30/360 US-NASD numerator day count including February EOM rules."""
    d1 = start.day
    d2 = end.day
    start_feb_eom = _is_last_day_of_feb(start)
    end_feb_eom = _is_last_day_of_feb(end)
    if start_feb_eom and end_feb_eom:
        d2 = 30
    if start_feb_eom or d1 == 31:
        d1 = 30
    if d2 == 31 and d1 == 30:
        d2 = 30
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)


def _thirty_360_days(start: date, end: date, *, eurobond: bool) -> int:
    """Compute the 30/360 numerator day count for Bond Basis or 30E/360."""
    d1 = min(start.day, 30)
    d2 = min(end.day, 30) if eurobond else (30 if (end.day == 31 and d1 == 30) else end.day)
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)


def days_between(start: date, end: date, convention: DayCount) -> int:
    """Return the numerator day count between start and end for a convention.

    Args:
        start: Interval start date (must satisfy start <= end).
        end: Interval end date.
        convention: Day-count convention.

    Returns:
        Integer day count according to the convention.

    Raises:
        ValidationError: If start > end.
    """
    if start > end:
        raise ValidationError(
            code="INVALID_DATE_ORDER",
            message=f"Start date {start.isoformat()} must be <= end date {end.isoformat()}.",
        )
    if convention == DayCount.THIRTY_360_BOND:
        return _thirty_360_days(start, end, eurobond=False)
    if convention == DayCount.THIRTY_360_US:
        return _thirty_360_us_days(start, end)
    if convention == DayCount.THIRTY_E_30:
        return _thirty_360_days(start, end, eurobond=True)
    return (end - start).days


def _act_act_isda(start: date, end: date) -> Decimal:
    """Compute Actual/Actual ISDA year fraction across calendar years."""
    total = Decimal("0")
    for year in range(start.year, end.year + 1):
        yr_start = max(start, date(year, 1, 1))
        yr_end = min(end, date(year + 1, 1, 1))
        if yr_start < yr_end:
            denom = Decimal("366") if is_leap_year(year) else Decimal("365")
            total += Decimal((yr_end - yr_start).days) / denom
    return total


def _act_act_icma(
    start: date,
    end: date,
    frequency: Frequency,
    periods: Sequence[Period],
) -> Decimal:
    """Compute Actual/Actual ICMA year fraction by splitting across schedule periods.

    Splits [start, end] at every schedule period boundary and applies the single-period
    ICMA formula using each period's own quasi_periods (ADR-022).
    """
    freq_dec = Decimal(int(frequency))
    total = Decimal("0")
    covered_days = 0
    expected_days = (end - start).days

    for period in periods:
        if period.accrual_end <= start or period.accrual_start >= end:
            continue
        piece_start = max(start, period.accrual_start)
        piece_end = min(end, period.accrual_end)
        if piece_start >= piece_end:
            continue
        covered_days += (piece_end - piece_start).days
        for q_start, q_end in period.quasi_periods:
            ov_start = max(piece_start, q_start)
            ov_end = min(piece_end, q_end)
            if ov_start < ov_end:
                q_days = Decimal((q_end - q_start).days)
                ov_days = Decimal((ov_end - ov_start).days)
                total += ov_days / (freq_dec * q_days)

    if covered_days != expected_days:
        raise ValidationError(
            code="INVALID_DATE_ORDER",
            message=(
                f"Interval [{start.isoformat()}, {end.isoformat()}] is not fully covered "
                f"by the supplied schedule periods (covered {covered_days}/{expected_days} days)."
            ),
        )
    return total


def year_fraction(
    start: date,
    end: date,
    convention: DayCount,
    *,
    frequency: Frequency | None = None,
    periods: Sequence[Period] | None = None,
) -> Decimal:
    """Compute the exact Decimal year fraction between start and end.

    Args:
        start: Interval start date (must satisfy start <= end).
        end: Interval end date.
        convention: Day-count convention.
        frequency: Coupon frequency (required for ACT_ACT_ICMA).
        periods: Schedule periods covering [start, end] (required for ACT_ACT_ICMA).

    Returns:
        Day-count year fraction as an unrounded Decimal.

    Raises:
        ValidationError: If start > end or required ICMA metadata is missing.
    """
    if start > end:
        raise ValidationError(
            code="INVALID_DATE_ORDER",
            message=f"Start date {start.isoformat()} must be <= end date {end.isoformat()}.",
        )
    if start == end:
        return Decimal("0")

    with decimal_context():
        if convention == DayCount.ACT_365F:
            return Decimal((end - start).days) / Decimal("365")
        if convention in (
            DayCount.ACT_360,
            DayCount.THIRTY_360_BOND,
            DayCount.THIRTY_360_US,
            DayCount.THIRTY_E_30,
        ):
            return Decimal(days_between(start, end, convention)) / Decimal("360")
        if convention == DayCount.ACT_ACT_ISDA:
            return _act_act_isda(start, end)
        if convention == DayCount.ACT_ACT_ICMA:
            if frequency is None or periods is None:
                raise ValidationError(
                    code="UNSUPPORTED_CONVENTION",
                    message="ACT_ACT_ICMA requires frequency and schedule periods.",
                )
            return _act_act_icma(start, end, frequency, periods)
        raise ValidationError(
            code="UNSUPPORTED_CONVENTION",
            message=f"Unsupported day-count convention: {convention}",
        )
