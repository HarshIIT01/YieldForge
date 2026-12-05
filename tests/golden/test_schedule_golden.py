"""Golden schedule tests (>= 15 hand-derived schedules)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from yieldforge.dates.calendar import Calendar
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet


def _sheet(
    issue: date,
    maturity: date,
    freq: Frequency = Frequency.SEMI_ANNUAL,
    bdc: BusinessDayConvention = BusinessDayConvention.UNADJUSTED,
    stub: StubRule = StubRule.SHORT_FIRST,
    first_coupon: date | None = None,
    eom: bool = False,
) -> TermSheet:
    return TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=freq,
        day_count=DayCount.ACT_365F,
        business_day=bdc,
        issue_date=issue,
        first_coupon_date=first_coupon,
        maturity_date=maturity,
        stub=stub,
        end_of_month=eom,
    )


def test_schedule_golden_01_regular_semiannual() -> None:
    """1. Regular semi-annual 2-year bullet."""
    periods = build_schedule(_sheet(date(2024, 3, 15), date(2026, 3, 15)))
    assert [(p.accrual_start, p.accrual_end) for p in periods] == [
        (date(2024, 3, 15), date(2024, 9, 15)),
        (date(2024, 9, 15), date(2025, 3, 15)),
        (date(2025, 3, 15), date(2025, 9, 15)),
        (date(2025, 9, 15), date(2026, 3, 15)),
    ]


def test_schedule_golden_02_regular_annual() -> None:
    """2. Regular annual 3-year bullet."""
    periods = build_schedule(_sheet(date(2023, 6, 1), date(2026, 6, 1), freq=Frequency.ANNUAL))
    assert len(periods) == 3
    assert periods[0].accrual_start == date(2023, 6, 1)
    assert periods[-1].accrual_end == date(2026, 6, 1)


def test_schedule_golden_03_regular_quarterly() -> None:
    """3. Regular quarterly 1-year bullet."""
    periods = build_schedule(_sheet(date(2025, 1, 15), date(2026, 1, 15), freq=Frequency.QUARTERLY))
    assert [(p.accrual_start, p.accrual_end) for p in periods] == [
        (date(2025, 1, 15), date(2025, 4, 15)),
        (date(2025, 4, 15), date(2025, 7, 15)),
        (date(2025, 7, 15), date(2025, 10, 15)),
        (date(2025, 10, 15), date(2026, 1, 15)),
    ]


def test_schedule_golden_04_regular_monthly() -> None:
    """4. Regular monthly 3-month bullet."""
    periods = build_schedule(_sheet(date(2025, 1, 10), date(2025, 4, 10), freq=Frequency.MONTHLY))
    assert len(periods) == 3


def test_schedule_golden_05_short_first_stub() -> None:
    """5. Short first stub backward from maturity."""
    periods = build_schedule(_sheet(date(2025, 5, 1), date(2026, 3, 15), stub=StubRule.SHORT_FIRST))
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in periods] == [
        (date(2025, 5, 1), date(2025, 9, 15), True),
        (date(2025, 9, 15), date(2026, 3, 15), False),
    ]


def test_schedule_golden_06_long_first_stub() -> None:
    """6. Long first stub backward from maturity."""
    periods = build_schedule(_sheet(date(2024, 11, 1), date(2026, 3, 15), stub=StubRule.LONG_FIRST))
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in periods] == [
        (date(2024, 11, 1), date(2025, 9, 15), True),
        (date(2025, 9, 15), date(2026, 3, 15), False),
    ]


def test_schedule_golden_07_short_last_stub() -> None:
    """7. Short last stub forward from issue."""
    periods = build_schedule(_sheet(date(2025, 3, 15), date(2025, 11, 1), stub=StubRule.SHORT_LAST))
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in periods] == [
        (date(2025, 3, 15), date(2025, 9, 15), False),
        (date(2025, 9, 15), date(2025, 11, 1), True),
    ]


def test_schedule_golden_08_long_last_stub() -> None:
    """8. Long last stub forward from issue."""
    periods = build_schedule(_sheet(date(2025, 3, 15), date(2026, 5, 1), stub=StubRule.LONG_LAST))
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in periods] == [
        (date(2025, 3, 15), date(2025, 9, 15), False),
        (date(2025, 9, 15), date(2026, 5, 1), True),
    ]


def test_schedule_golden_09_explicit_first_coupon_and_last_stub() -> None:
    """9. Explicit first_coupon_date anchors forward generation for LAST stub."""
    periods = build_schedule(
        _sheet(
            date(2025, 1, 10),
            date(2026, 4, 20),
            first_coupon=date(2025, 6, 15),
            stub=StubRule.SHORT_LAST,
        )
    )
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in periods] == [
        (date(2025, 1, 10), date(2025, 6, 15), True),
        (date(2025, 6, 15), date(2025, 12, 15), False),
        (date(2025, 12, 15), date(2026, 4, 20), True),
    ]


def test_schedule_golden_10_eom_aug31() -> None:
    """10. Aug-31 EOM snaps Feb to Feb 28/29."""
    periods = build_schedule(_sheet(date(2024, 2, 29), date(2025, 8, 31), eom=True))
    assert [(p.accrual_start, p.accrual_end) for p in periods] == [
        (date(2024, 2, 29), date(2024, 8, 31)),
        (date(2024, 8, 31), date(2025, 2, 28)),
        (date(2025, 2, 28), date(2025, 8, 31)),
    ]


def test_schedule_golden_11_no_eom_day_31_clamping() -> None:
    """11. Anchor 31st without EOM clamps Apr/Jun to 30 but returns to 31 (no drift)."""
    periods = build_schedule(
        _sheet(date(2025, 3, 31), date(2025, 12, 31), freq=Frequency.QUARTERLY, eom=False)
    )
    assert [(p.accrual_start, p.accrual_end) for p in periods] == [
        (date(2025, 3, 31), date(2025, 6, 30)),
        (date(2025, 6, 30), date(2025, 9, 30)),
        (date(2025, 9, 30), date(2025, 12, 31)),
    ]


def test_schedule_golden_12_bdc_following_weekend() -> None:
    """12. Saturday 2025-03-15 adjusts to Monday 2025-03-17 under FOLLOWING."""
    periods = build_schedule(
        _sheet(
            date(2024, 9, 15),
            date(2025, 3, 15),
            bdc=BusinessDayConvention.FOLLOWING,
        )
    )
    assert periods[0].payment_date == date(2025, 3, 17)


def test_schedule_golden_13_bdc_modified_following_cross_month() -> None:
    """13. Sunday 2025-11-30 crosses into Dec under FOLLOWING -> precedes to Fri 2025-11-28."""
    periods = build_schedule(
        _sheet(
            date(2025, 5, 30),
            date(2025, 11, 30),
            bdc=BusinessDayConvention.MODIFIED_FOLLOWING,
        )
    )
    assert periods[0].payment_date == date(2025, 11, 28)


def test_schedule_golden_14_bdc_preceding_with_holiday() -> None:
    """14. Holiday on Friday 2025-05-02 + Sunday 2025-05-04 -> PRECEDING lands on Thu 2025-05-01."""
    cal = Calendar(name="TEST", holidays=frozenset({date(2025, 5, 2)}))
    periods = build_schedule(
        _sheet(date(2024, 11, 4), date(2025, 5, 4), bdc=BusinessDayConvention.PRECEDING),
        calendar=cal,
    )
    assert periods[0].payment_date == date(2025, 5, 1)


def test_schedule_golden_15_feb29_leap_maturity() -> None:
    """15. Feb-29 maturity with annual frequency (4 years)."""
    periods = build_schedule(
        _sheet(date(2020, 2, 29), date(2024, 2, 29), freq=Frequency.ANNUAL, eom=False)
    )
    assert len(periods) == 4
    assert periods[-1].accrual_end == date(2024, 2, 29)


def test_schedule_golden_16_explicit_fc_first_stub_aligned() -> None:
    """16. Explicit first_coupon_date aligned with backward maturity grid."""
    periods = build_schedule(
        _sheet(
            date(2024, 5, 1),
            date(2026, 3, 15),
            first_coupon=date(2024, 9, 15),
            stub=StubRule.SHORT_FIRST,
        )
    )
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in periods] == [
        (date(2024, 5, 1), date(2024, 9, 15), True),
        (date(2024, 9, 15), date(2025, 3, 15), False),
        (date(2025, 3, 15), date(2025, 9, 15), False),
        (date(2025, 9, 15), date(2026, 3, 15), False),
    ]


def test_schedule_golden_17_zero_stepped_amortizing() -> None:
    """17. ZERO, STEPPED, and AMORTIZING schedules produce expected coupons/principals."""
    zero = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0"),
        structure=BondStructure.ZERO,
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2027, 1, 1),
    )
    zp = build_schedule(zero)
    assert all(p.coupon_amount == Decimal("0") for p in zp)
    assert zp[-1].principal_amount == Decimal("100")

    from yieldforge.domain.models import AmortizationItem, StepCoupon

    stepped = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.04"),
        structure=BondStructure.STEPPED,
        frequency=Frequency.ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2027, 1, 1),
        step_schedule=(StepCoupon(date(2026, 1, 1), Decimal("0.06")),),
    )
    sp = build_schedule(stepped)
    assert [p.coupon_rate for p in sp] == [Decimal("0.04"), Decimal("0.06")]

    amort = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        structure=BondStructure.AMORTIZING,
        frequency=Frequency.ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2027, 1, 1),
        amortization=(
            AmortizationItem(date(2026, 1, 1), Decimal("40")),
            AmortizationItem(date(2027, 1, 1), Decimal("60")),
        ),
    )
    ap = build_schedule(amort)
    assert [p.principal_amount for p in ap] == [Decimal("40"), Decimal("60")]
    assert [p.outstanding_before for p in ap] == [Decimal("100"), Decimal("60")]
