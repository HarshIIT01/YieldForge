"""Periodic-compounding Decimal discounting per ADR-004."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.dates.daycount import year_fraction
from yieldforge.domain.models import CashFlow, Period, TermSheet
from yieldforge.errors import ValidationError
from yieldforge.money import decimal_context
from yieldforge.pricing.accrued import compute_accrued_interest


@dataclass(frozen=True, slots=True)
class PVRow:
    """Single discounted cash-flow row in the auditable PV table.

    Attributes:
        payment_date: Cash-flow payment date.
        accrual_end: Unadjusted period end date used for time-to-cashflow.
        amount: Undiscounted total cash flow (coupon + principal).
        t_years: Day-count year fraction tau from settlement_date to accrual_end.
        df: Discount factor (1 + y/f)^(-f * tau).
        pv: Present value amount * df.
    """

    payment_date: date
    accrual_end: date
    amount: Decimal
    t_years: Decimal
    df: Decimal
    pv: Decimal


def discount_from_yield(
    term_sheet: TermSheet,
    periods: Sequence[Period],
    cashflows: Sequence[CashFlow],
    settlement_date: date,
    yield_decimal: Decimal,
) -> tuple[Decimal, Decimal, Decimal, int, tuple[PVRow, ...]]:
    """Compute clean price, dirty price, accrued interest, and PV table from yield.

    Uses periodic compounding at coupon frequency f with exponent f * tau, where
    tau = year_fraction(settlement_date, cf.accrual_end) (ADR-004).

    Args:
        term_sheet: Bond term sheet.
        periods: Schedule periods.
        cashflows: Cash flows derived from periods.
        settlement_date: Valuation settlement date.
        yield_decimal: Annual yield as a decimal fraction (> -frequency).

    Returns:
        Tuple (clean_price, dirty_price, accrued_interest, accrual_days, pv_table).

    Raises:
        ValidationError: If yield_decimal <= -frequency or settlement_date is invalid.
    """
    freq = int(term_sheet.frequency)
    freq_dec = Decimal(freq)
    if yield_decimal <= -freq_dec:
        raise ValidationError(
            code="YIELD_OUT_OF_BOUNDS",
            message=f"yield ({yield_decimal}) must be > -frequency (-{freq}).",
        )

    accrued, accrual_days = compute_accrued_interest(term_sheet, periods, settlement_date)

    with decimal_context():
        base = Decimal("1") + yield_decimal / freq_dec
        pv_rows: list[PVRow] = []
        dirty = Decimal("0")

        for cf in cashflows:
            if cf.accrual_end <= settlement_date:
                continue
            is_ex_coupon = (
                term_sheet.ex_coupon_days > 0
                and (cf.payment_date - settlement_date).days <= term_sheet.ex_coupon_days
            )
            amount = cf.principal if is_ex_coupon else cf.total
            if amount == Decimal("0"):
                continue
            tau = year_fraction(
                settlement_date,
                cf.accrual_end,
                term_sheet.day_count,
                frequency=term_sheet.frequency,
                periods=periods,
            )
            df = base ** (-(freq_dec * tau))
            pv = amount * df
            dirty += pv
            pv_rows.append(
                PVRow(
                    payment_date=cf.payment_date,
                    accrual_end=cf.accrual_end,
                    amount=amount,
                    t_years=tau,
                    df=df,
                    pv=pv,
                )
            )

        clean = dirty - accrued
        return clean, dirty, accrued, accrual_days, tuple(pv_rows)
