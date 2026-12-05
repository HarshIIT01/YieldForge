"""Property-based tests for dates and schedule generation using Hypothesis."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from yieldforge.dates.daycount import year_fraction
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet


@st.composite
def valid_term_sheets(draw: st.DrawFn) -> TermSheet:
    """Strategy generating valid TermSheets with bounded maturities."""
    issue = draw(st.dates(min_value=date(1990, 1, 1), max_value=date(2050, 12, 31)))
    days_len = draw(st.integers(min_value=1, max_value=365 * 15))
    maturity = issue + timedelta(days=days_len)
    freq = draw(st.sampled_from(list(Frequency)))
    dc = draw(st.sampled_from(list(DayCount)))
    bdc = draw(st.sampled_from(list(BusinessDayConvention)))
    stub = draw(st.sampled_from(list(StubRule)))
    eom = draw(st.booleans())
    return TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        structure=BondStructure.FIXED,
        frequency=freq,
        day_count=dc,
        business_day=bdc,
        issue_date=issue,
        maturity_date=maturity,
        stub=stub,
        end_of_month=eom,
    )


@settings(max_examples=200, derandomize=True)
@given(ts=valid_term_sheets())
def test_schedule_property_invariants(ts: TermSheet) -> None:
    """Every generated valid TermSheet produces a contiguous, positive-DCF schedule."""
    periods = build_schedule(ts)
    assert len(periods) >= 1
    assert periods[0].accrual_start == ts.issue_date
    assert periods[-1].accrual_end == ts.maturity_date
    for i, p in enumerate(periods):
        assert p.accrual_start < p.accrual_end
        assert p.dcf > Decimal("0")
        if i > 0:
            assert p.accrual_start == periods[i - 1].accrual_end


@settings(max_examples=200, derandomize=True)
@given(
    d1=st.dates(min_value=date(1990, 1, 1), max_value=date(2040, 12, 31)),
    offset=st.integers(min_value=0, max_value=3650),
    dc=st.sampled_from(
        [
            DayCount.ACT_365F,
            DayCount.ACT_360,
            DayCount.THIRTY_360_BOND,
            DayCount.THIRTY_E_30,
            DayCount.ACT_ACT_ISDA,
        ]
    ),
)
def test_daycount_monotonic_and_nonnegative(d1: date, offset: int, dc: DayCount) -> None:
    """Day-count fractions are non-negative and monotone in interval end date."""
    d2 = d1 + timedelta(days=offset)
    d3 = d2 + timedelta(days=1)
    f12 = year_fraction(d1, d2, dc)
    f13 = year_fraction(d1, d3, dc)
    assert f12 >= Decimal("0")
    assert f13 >= f12
