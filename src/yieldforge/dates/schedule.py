"""Deterministic bond schedule generation per ADR-022."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from yieldforge.dates.business_day import adjust_date
from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.dates.daycount import year_fraction
from yieldforge.dates.eom import add_months
from yieldforge.domain.enums import BondStructure, DayCount, StubRule
from yieldforge.domain.models import Period, TermSheet
from yieldforge.errors import ValidationError
from yieldforge.money import decimal_context

DEFAULT_MAX_PERIODS = 1_200


def _backward_quasi_periods(
    p_start: date,
    p_end: date,
    months_per_period: int,
    eom: bool,
) -> tuple[tuple[date, date], ...]:
    """Generate unadjusted quasi-coupon periods backward from anchor = p_end."""
    boundaries: list[date] = [p_end]
    i = 1
    while boundaries[-1] > p_start:
        boundaries.append(add_months(p_end, -i * months_per_period, eom))
        i += 1
    boundaries.reverse()
    return tuple((boundaries[j], boundaries[j + 1]) for j in range(len(boundaries) - 1))


def _forward_quasi_periods(
    p_start: date,
    p_end: date,
    months_per_period: int,
    eom: bool,
) -> tuple[tuple[date, date], ...]:
    """Generate unadjusted quasi-coupon periods forward from anchor = p_start."""
    boundaries: list[date] = [p_start]
    i = 1
    while boundaries[-1] < p_end:
        boundaries.append(add_months(p_start, i * months_per_period, eom))
        i += 1
    return tuple((boundaries[j], boundaries[j + 1]) for j in range(len(boundaries) - 1))


def _regular_periods_from_grid(
    grid: list[date],
    start_idx: int = 0,
    end_idx: int | None = None,
) -> list[tuple[date, date, bool, tuple[tuple[date, date], ...]]]:
    """Convert consecutive grid dates into regular period tuples."""
    stop = len(grid) - 1 if end_idx is None else end_idx
    return [
        (grid[idx], grid[idx + 1], False, ((grid[idx], grid[idx + 1]),))
        for idx in range(start_idx, stop)
    ]


def _build_explicit_fc_prefix(
    issue: date,
    fc: date,
    months_per_period: int,
    eom: bool,
) -> tuple[date, date, bool, tuple[tuple[date, date], ...]]:
    """Build the initial [issue, first_coupon_date] period tuple."""
    fc_expected_prev = add_months(fc, -months_per_period, eom)
    if issue == fc_expected_prev:
        return (issue, fc, False, ((issue, fc),))
    return (issue, fc, True, _backward_quasi_periods(issue, fc, months_per_period, eom))


def _build_first_stub_grid(
    term_sheet: TermSheet,
    months_per_period: int,
    max_periods: int,
) -> list[tuple[date, date, bool, tuple[tuple[date, date], ...]]]:
    """Build unadjusted period tuples for SHORT_FIRST / LONG_FIRST (anchor = maturity_date)."""
    eom = term_sheet.end_of_month
    maturity = term_sheet.maturity_date
    issue = term_sheet.issue_date
    fc = term_sheet.first_coupon_date
    target_start = fc if fc is not None else issue

    grid: list[date] = [maturity]
    i = 1
    while grid[-1] > target_start:
        if len(grid) > max_periods + 2:
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message=f"Schedule exceeds maximum allowed periods ({max_periods}).",
            )
        grid.append(add_months(maturity, -i * months_per_period, eom))
        i += 1
    grid.reverse()

    if fc is not None:
        raw_periods = [_build_explicit_fc_prefix(issue, fc, months_per_period, eom)]
        if grid[0] == fc:
            return raw_periods + _regular_periods_from_grid(grid)
        raw_periods.append((fc, grid[1], True, ((grid[0], grid[1]),)))
        return raw_periods + _regular_periods_from_grid(grid, start_idx=1)

    if grid[0] == issue:
        return _regular_periods_from_grid(grid)

    if term_sheet.stub == StubRule.LONG_FIRST and len(grid) >= 3:
        first_long = (issue, grid[2], True, ((grid[0], grid[1]), (grid[1], grid[2])))
        return [first_long, *_regular_periods_from_grid(grid, start_idx=2)]

    first_short = (issue, grid[1], True, ((grid[0], grid[1]),))
    return [first_short, *_regular_periods_from_grid(grid, start_idx=1)]


def _build_last_stub_grid(
    term_sheet: TermSheet,
    months_per_period: int,
    max_periods: int,
) -> list[tuple[date, date, bool, tuple[tuple[date, date], ...]]]:
    """Build unadjusted period tuples for SHORT_LAST / LONG_LAST."""
    eom = term_sheet.end_of_month
    maturity = term_sheet.maturity_date
    issue = term_sheet.issue_date
    fc = term_sheet.first_coupon_date
    anchor = fc if fc is not None else issue

    raw_periods: list[tuple[date, date, bool, tuple[tuple[date, date], ...]]] = []
    if fc is not None:
        fc_expected_prev = add_months(fc, -months_per_period, eom)
        if issue == fc_expected_prev:
            raw_periods.append((issue, fc, False, ((issue, fc),)))
        else:
            q_first = _backward_quasi_periods(issue, fc, months_per_period, eom)
            raw_periods.append((issue, fc, True, q_first))

    grid: list[date] = [anchor]
    i = 1
    while grid[-1] < maturity:
        if len(grid) + len(raw_periods) > max_periods + 2:
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message=f"Schedule exceeds maximum allowed periods ({max_periods}).",
            )
        grid.append(add_months(anchor, i * months_per_period, eom))
        i += 1
    # grid[0] == anchor < ... < grid[-2] < maturity <= grid[-1]
    if grid[-1] == maturity:
        for idx in range(len(grid) - 1):
            raw_periods.append((grid[idx], grid[idx + 1], False, ((grid[idx], grid[idx + 1]),)))
        return raw_periods

    if term_sheet.stub == StubRule.LONG_LAST and len(grid) >= 3:
        end_idx = len(grid) - 3
        for idx in range(end_idx):
            raw_periods.append((grid[idx], grid[idx + 1], False, ((grid[idx], grid[idx + 1]),)))
        q_long = ((grid[-3], grid[-2]), (grid[-2], grid[-1]))
        raw_periods.append((grid[-3], maturity, True, q_long))
    else:
        end_idx = len(grid) - 2
        for idx in range(end_idx):
            raw_periods.append((grid[idx], grid[idx + 1], False, ((grid[idx], grid[idx + 1]),)))
        q_short = ((grid[-2], grid[-1]),)
        raw_periods.append((grid[-2], maturity, True, q_short))
    return raw_periods


def _coupon_rate_for_period(term_sheet: TermSheet, accrual_start: date) -> Decimal:
    """Return the annual coupon rate in force for a period starting at accrual_start."""
    if term_sheet.structure == BondStructure.ZERO:
        return Decimal("0")
    if term_sheet.structure != BondStructure.STEPPED or not term_sheet.step_schedule:
        return term_sheet.coupon_rate
    rate = term_sheet.coupon_rate
    for step in term_sheet.step_schedule:
        if step.effective_from <= accrual_start:
            rate = step.rate
        else:
            break
    return rate


def _principal_for_period(
    term_sheet: TermSheet,
    accrual_start: date,
    accrual_end: date,
    is_last: bool,
    outstanding: Decimal,
) -> Decimal:
    """Return the principal repayment amount for a period."""
    if term_sheet.structure != BondStructure.AMORTIZING or not term_sheet.amortization:
        if is_last:
            return term_sheet.face_value * (term_sheet.redemption_pct / Decimal("100"))
        return Decimal("0")
    total_repaid = Decimal("0")
    for item in term_sheet.amortization:
        if accrual_start < item.payment_date <= accrual_end:
            total_repaid += term_sheet.face_value * (item.principal_pct / Decimal("100"))
    return min(total_repaid, outstanding) if not is_last else total_repaid


def build_schedule(
    term_sheet: TermSheet,
    calendar: Calendar = WEEKENDS_ONLY,
    max_periods: int = DEFAULT_MAX_PERIODS,
) -> tuple[Period, ...]:
    """Generate the full ordered schedule of accrual/payment periods for a TermSheet.

    Args:
        term_sheet: Validated bond term sheet.
        calendar: Holiday calendar for business-day payment adjustment.
        max_periods: Maximum permitted periods (schedule explosion guard).

    Returns:
        Tuple of Period dataclasses in strictly chronological order.

    Raises:
        ValidationError: If the schedule exceeds max_periods.
    """
    months_per_period = 12 // int(term_sheet.frequency)
    if term_sheet.stub in (StubRule.SHORT_FIRST, StubRule.LONG_FIRST):
        raw_grid = _build_first_stub_grid(term_sheet, months_per_period, max_periods)
    else:
        raw_grid = _build_last_stub_grid(term_sheet, months_per_period, max_periods)

    if len(raw_grid) > max_periods:
        raise ValidationError(
            code="INVALID_TERM_SHEET",
            message=f"Schedule has {len(raw_grid)} periods, exceeding max_periods ({max_periods}).",
        )

    with decimal_context():
        periods: list[Period] = []
        outstanding = term_sheet.face_value
        n_periods = len(raw_grid)

        for idx, (p_start, p_end, is_stub, quasi) in enumerate(raw_grid, start=1):
            pay_date = adjust_date(p_end, term_sheet.business_day, calendar)
            # Construct temporary single-period list for ACT_ACT_ICMA DCF evaluation
            temp_period = Period(
                index=idx,
                accrual_start=p_start,
                accrual_end=p_end,
                payment_date=pay_date,
                dcf=Decimal("0"),
                coupon_rate=Decimal("0"),
                outstanding_before=outstanding,
                principal_amount=Decimal("0"),
                coupon_amount=Decimal("0"),
                is_stub=is_stub,
                quasi_periods=quasi,
            )
            dcf = year_fraction(
                p_start,
                p_end,
                term_sheet.day_count,
                frequency=term_sheet.frequency,
                periods=(temp_period,) if term_sheet.day_count == DayCount.ACT_ACT_ICMA else None,
            )
            c_rate = _coupon_rate_for_period(term_sheet, p_start)
            principal_amt = _principal_for_period(
                term_sheet, p_start, p_end, is_last=(idx == n_periods), outstanding=outstanding
            )
            coupon_amt = outstanding * c_rate * dcf
            periods.append(
                Period(
                    index=idx,
                    accrual_start=p_start,
                    accrual_end=p_end,
                    payment_date=pay_date,
                    dcf=dcf,
                    coupon_rate=c_rate,
                    outstanding_before=outstanding,
                    principal_amount=principal_amt,
                    coupon_amount=coupon_amt,
                    is_stub=is_stub,
                    quasi_periods=quasi,
                )
            )
            outstanding -= principal_amt

    return tuple(periods[:-1])  # MUTATION 2: off-by-one period count
