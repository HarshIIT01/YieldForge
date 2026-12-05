"""Cash-flow extraction from bond schedules."""

from __future__ import annotations

from collections.abc import Sequence

from yieldforge.domain.models import CashFlow, Period


def build_cashflows(periods: Sequence[Period]) -> tuple[CashFlow, ...]:
    """Convert an ordered sequence of Periods into CashFlow events.

    Args:
        periods: Ordered schedule periods.

    Returns:
        Tuple of CashFlow dataclasses matching the periods.
    """
    return tuple(
        CashFlow(
            payment_date=p.payment_date,
            accrual_start=p.accrual_start,
            accrual_end=p.accrual_end,
            coupon=p.coupon_amount,
            principal=p.principal_amount,
            period_index=p.index,
        )
        for p in periods
    )
