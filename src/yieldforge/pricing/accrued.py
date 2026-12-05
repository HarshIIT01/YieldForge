"""Accrued interest calculation in Decimal arithmetic (ADR-004, ADR-018)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from yieldforge.dates.daycount import days_between, year_fraction
from yieldforge.domain.enums import BondStructure
from yieldforge.domain.models import Period, TermSheet
from yieldforge.errors import ValidationError
from yieldforge.money import decimal_context


def validate_settlement_date(term_sheet: TermSheet, settlement_date: date) -> None:
    """Validate that issue_date <= settlement_date < maturity_date.

    Args:
        term_sheet: Bond term sheet.
        settlement_date: Valuation/settlement date.

    Raises:
        ValidationError: SETTLEMENT_BEFORE_ISSUE or SETTLEMENT_AFTER_MATURITY.
    """
    if settlement_date < term_sheet.issue_date:
        raise ValidationError(
            code="SETTLEMENT_BEFORE_ISSUE",
            message=(
                f"settlement_date ({settlement_date.isoformat()}) is before "
                f"issue_date ({term_sheet.issue_date.isoformat()})."
            ),
        )
    if settlement_date >= term_sheet.maturity_date:
        raise ValidationError(
            code="SETTLEMENT_AFTER_MATURITY",
            message=(
                f"settlement_date ({settlement_date.isoformat()}) must be strictly before "
                f"maturity_date ({term_sheet.maturity_date.isoformat()})."
            ),
        )


def compute_accrued_interest(
    term_sheet: TermSheet,
    periods: Sequence[Period],
    settlement_date: date,
) -> tuple[Decimal, int]:
    """Compute unrounded accrued interest and accrual days at settlement_date.

    Per ADR-018:
    - ZERO structure always has accrued = 0, accrual_days = 0.
    - Settlement on a coupon/issue boundary has accrued = 0, accrual_days = 0.
    - Otherwise, accrued = outstanding_before * coupon_rate * DCF(accrual_start, settlement).

    Args:
        term_sheet: Bond term sheet.
        periods: Generated schedule periods.
        settlement_date: Settlement date (issue_date <= settlement_date < maturity_date).

    Returns:
        Tuple (accrued_interest, accrual_days).
    """
    validate_settlement_date(term_sheet, settlement_date)

    if term_sheet.structure == BondStructure.ZERO:
        return Decimal("0"), 0

    for period in periods:
        if settlement_date == period.accrual_start or settlement_date == period.accrual_end:
            return Decimal("0"), 0
        if period.accrual_start < settlement_date < period.accrual_end:
            with decimal_context():
                is_ex_coupon = (
                    term_sheet.ex_coupon_days > 0
                    and (period.payment_date - settlement_date).days <= term_sheet.ex_coupon_days
                )
                if is_ex_coupon:
                    dcf = year_fraction(
                        settlement_date,
                        period.accrual_end,
                        term_sheet.day_count,
                        frequency=term_sheet.frequency,
                        periods=periods,
                    )
                    accrued = -(period.outstanding_before * period.coupon_rate * dcf)
                    acc_days = -days_between(
                        settlement_date, period.accrual_end, term_sheet.day_count
                    )
                    return accrued, acc_days
                dcf = year_fraction(
                    period.accrual_start,
                    settlement_date,
                    term_sheet.day_count,
                    frequency=term_sheet.frequency,
                    periods=periods,
                )
                accrued = period.outstanding_before * period.coupon_rate * dcf
                acc_days = days_between(period.accrual_start, settlement_date, term_sheet.day_count)
                return accrued, acc_days

    raise ValidationError(
        code="SETTLEMENT_AFTER_MATURITY",
        message="Settlement date does not fall within any schedule period.",
    )
