"""Immutable domain dataclasses and validation for bonds, schedules, and cash flows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.errors import ValidationError

MIN_DATE_YEAR = 1900
MAX_DATE_YEAR = 2200


def validate_date_bounds(value: date, field_name: str) -> None:
    """Validate that a date lies within [1900-01-01, 2200-12-31].

    Args:
        value: Date to validate.
        field_name: Field name for error context.

    Raises:
        ValidationError: If year is outside [1900, 2200].
    """
    if not (MIN_DATE_YEAR <= value.year <= MAX_DATE_YEAR):
        raise ValidationError(
            code="INVALID_DATE_ORDER",
            message=(
                f"Date '{field_name}' ({value.isoformat()}) outside supported "
                f"range [{MIN_DATE_YEAR}, {MAX_DATE_YEAR}]."
            ),
        )


@dataclass(frozen=True, slots=True)
class StepCoupon:
    """Step-up or step-down coupon rate effective from a given date.

    Attributes:
        effective_from: Inclusive date from which the new annual coupon rate applies.
        rate: Annual coupon rate as a decimal fraction (e.g., Decimal('0.09') = 9%).
    """

    effective_from: date
    rate: Decimal


@dataclass(frozen=True, slots=True)
class AmortizationItem:
    """Scheduled principal amortization event.

    Attributes:
        payment_date: Unadjusted date on which principal percentage is repaid.
        principal_pct: Percentage of face value repaid (e.g., Decimal('25') = 25%).
    """

    payment_date: date
    principal_pct: Decimal


@dataclass(frozen=True, slots=True)
class TermSheet:
    """Immutable bond term sheet with domain validation.

    Attributes:
        face_value: Par face value (> 0, currency units).
        coupon_rate: Annual coupon rate as a decimal fraction (0 <= r < 1).
        structure: Bond structure (FIXED, ZERO, STEPPED, AMORTIZING).
        frequency: Coupon frequency in payments per year (1, 2, 4, 12).
        day_count: Day-count convention.
        business_day: Business-day adjustment convention for payment dates.
        issue_date: Bond issue / initial accrual start date.
        maturity_date: Unadjusted bond maturity date.
        calendar: Calendar identifier ('WEEKENDS' or named calendar).
        end_of_month: Whether EOM date-rolling applies.
        first_coupon_date: Optional explicit unadjusted first coupon date.
        stub: Stub placement rule (default SHORT_FIRST).
        redemption_pct: Final redemption percentage of face value (> 0, default 100).
        external_ref: Optional caller reference string.
        step_schedule: Optional tuple of StepCoupon entries (STEPPED only).
        amortization: Optional tuple of AmortizationItem entries (AMORTIZING only).
    """

    face_value: Decimal
    coupon_rate: Decimal
    structure: BondStructure
    frequency: Frequency
    day_count: DayCount
    business_day: BusinessDayConvention
    issue_date: date
    maturity_date: date
    calendar: str = "WEEKENDS"
    end_of_month: bool = False
    first_coupon_date: date | None = None
    stub: StubRule = StubRule.SHORT_FIRST
    redemption_pct: Decimal = Decimal("100")
    ex_coupon_days: int = 0
    external_ref: str | None = None
    step_schedule: tuple[StepCoupon, ...] = ()
    amortization: tuple[AmortizationItem, ...] = ()

    def __post_init__(self) -> None:
        """Validate term-sheet invariants upon construction."""
        if self.ex_coupon_days < 0:
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message="ex_coupon_days must be >= 0.",
            )
        if self.face_value <= Decimal("0"):
            raise ValidationError(
                code="NEGATIVE_OR_ZERO_FACE",
                message="face_value must be strictly positive.",
            )
        if self.redemption_pct <= Decimal("0"):
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message="redemption_pct must be strictly positive.",
            )
        if not (Decimal("0") <= self.coupon_rate < Decimal("1")):
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message="coupon_rate must satisfy 0 <= coupon_rate < 1.",
            )
        if self.structure == BondStructure.ZERO and self.coupon_rate != Decimal("0"):
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message="ZERO structure requires coupon_rate == 0.",
            )
        validate_date_bounds(self.issue_date, "issue_date")
        validate_date_bounds(self.maturity_date, "maturity_date")
        if self.issue_date >= self.maturity_date:
            raise ValidationError(
                code="INVALID_DATE_ORDER",
                message="issue_date must be strictly before maturity_date.",
            )
        if self.first_coupon_date is not None:
            validate_date_bounds(self.first_coupon_date, "first_coupon_date")
            if not (self.issue_date < self.first_coupon_date < self.maturity_date):
                raise ValidationError(
                    code="INVALID_DATE_ORDER",
                    message=(
                        "first_coupon_date must satisfy "
                        "issue_date < first_coupon_date < maturity_date."
                    ),
                )
        self._validate_schedules()

    def _validate_schedules(self) -> None:
        """Validate step_schedule and amortization schedules if present."""
        if self.step_schedule:
            if self.structure != BondStructure.STEPPED:
                raise ValidationError(
                    code="INVALID_TERM_SHEET",
                    message="step_schedule is only valid for STEPPED structure.",
                )
            dates = [s.effective_from for s in self.step_schedule]
            if dates != sorted(dates) or len(dates) != len(set(dates)):
                raise ValidationError(
                    code="INVALID_TERM_SHEET",
                    message="step_schedule dates must be strictly increasing.",
                )
            for s in self.step_schedule:
                if not (Decimal("0") <= s.rate < Decimal("1")):
                    raise ValidationError(
                        code="INVALID_TERM_SHEET",
                        message="step_schedule rates must satisfy 0 <= rate < 1.",
                    )
        if self.amortization:
            if self.structure != BondStructure.AMORTIZING:
                raise ValidationError(
                    code="INVALID_TERM_SHEET",
                    message="amortization is only valid for AMORTIZING structure.",
                )
            dates = [a.payment_date for a in self.amortization]
            if dates != sorted(dates) or len(dates) != len(set(dates)):
                raise ValidationError(
                    code="INVALID_TERM_SHEET",
                    message="amortization dates must be strictly increasing.",
                )
            total_pct = sum((a.principal_pct for a in self.amortization), Decimal("0"))
            if total_pct != self.redemption_pct:
                raise ValidationError(
                    code="INVALID_TERM_SHEET",
                    message="Sum of amortization principal_pct must equal redemption_pct.",
                )


@dataclass(frozen=True, slots=True)
class Period:
    """Single accrual/payment period in a bond schedule.

    Attributes:
        index: 1-based period index.
        accrual_start: Unadjusted period start date.
        accrual_end: Unadjusted period end date.
        payment_date: Business-day-adjusted payment date.
        dcf: Day-count fraction for the full period.
        coupon_rate: Annual coupon rate in force for this period (decimal fraction).
        outstanding_before: Outstanding principal before this period's principal payment.
        principal_amount: Principal repaid at the end of this period.
        coupon_amount: Coupon cash flow paid at the end of this period.
        is_stub: True if this period is a stub period (decided by schedule generator).
        quasi_periods: Unadjusted quasi-coupon reference periods [(q_i, q_{i+1}), ...].
    """

    index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    dcf: Decimal
    coupon_rate: Decimal
    outstanding_before: Decimal
    principal_amount: Decimal
    coupon_amount: Decimal
    is_stub: bool
    quasi_periods: tuple[tuple[date, date], ...]


@dataclass(frozen=True, slots=True)
class CashFlow:
    """Single scheduled cash-flow event.

    Attributes:
        payment_date: Business-day-adjusted payment date.
        accrual_start: Unadjusted accrual start date of the generating period.
        accrual_end: Unadjusted accrual end date of the generating period.
        coupon: Coupon amount in currency units.
        principal: Principal repayment amount in currency units.
        period_index: 1-based index of the generating period.
    """

    payment_date: date
    accrual_start: date
    accrual_end: date
    coupon: Decimal
    principal: Decimal
    period_index: int

    @property
    def total(self) -> Decimal:
        """Total cash flow (coupon + principal)."""
        return self.coupon + self.principal
