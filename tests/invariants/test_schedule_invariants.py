"""Schedule invariants (SUCCESS_CRITERIA C-02)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from yieldforge.dates.business_day import adjust_date
from yieldforge.dates.calendar import WEEKENDS_ONLY
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet


@pytest.mark.parametrize("day_count", list(DayCount))
@pytest.mark.parametrize("stub", list(StubRule))
@pytest.mark.parametrize("freq", list(Frequency))
def test_schedule_invariants_grid(
    day_count: DayCount,
    stub: StubRule,
    freq: Frequency,
) -> None:
    """Verify C-02 schedule invariants across the full DayCount x StubRule x Frequency grid."""
    ts = TermSheet(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.075"),
        structure=BondStructure.FIXED,
        frequency=freq,
        day_count=day_count,
        business_day=BusinessDayConvention.MODIFIED_FOLLOWING,
        issue_date=date(2024, 2, 10),
        maturity_date=date(2026, 8, 31),
        stub=stub,
        end_of_month=True,
        redemption_pct=Decimal("105"),
    )
    periods = build_schedule(ts, WEEKENDS_ONLY)
    assert len(periods) >= 1
    assert periods[0].accrual_start == ts.issue_date
    assert periods[-1].accrual_end == ts.maturity_date
    assert periods[-1].payment_date == adjust_date(ts.maturity_date, ts.business_day, WEEKENDS_ONLY)

    for i, p in enumerate(periods):
        assert p.index == i + 1
        assert p.accrual_start < p.accrual_end
        assert p.dcf > Decimal("0")
        if i > 0:
            assert p.accrual_start == periods[i - 1].accrual_end
            assert p.payment_date > periods[i - 1].payment_date

    total_principal = sum((p.principal_amount for p in periods), Decimal("0"))
    expected_principal = ts.face_value * (ts.redemption_pct / Decimal("100"))
    assert total_principal == expected_principal
