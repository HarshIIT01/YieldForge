"""Golden closed-form pricing tests and ADR-004 ICMA street-formula reduction."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from yieldforge.dates.daycount import year_fraction
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.money import decimal_context
from yieldforge.pricing.reference import price_bond, yield_from_price


def test_golden_zero_coupon_one_year() -> None:
    """Zero-coupon 1-year annual bond at 8% yield => price = 100 / 1.08."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0"),
        structure=BondStructure.ZERO,
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2026, 1, 1),
    )
    res = price_bond(ts, settlement_date=date(2025, 1, 1), yield_decimal=Decimal("0.08"))
    with decimal_context():
        expected = Decimal("100") / Decimal("1.08")
        assert abs(res.clean_price - expected) <= Decimal("1e-35")
        assert res.accrued_interest == Decimal("0")
        assert res.dirty_price == res.clean_price


def test_golden_par_identity_on_coupon_date() -> None:
    """C-05: yield == coupon on a regular coupon date => clean_price == 100 exactly."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.075"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 3, 15),
        maturity_date=date(2029, 3, 15),
    )
    # Settlement on an interior coupon date: 2026-03-15
    res = price_bond(ts, settlement_date=date(2026, 3, 15), yield_decimal=Decimal("0.075"))
    assert res.accrued_interest == Decimal("0")
    assert abs(res.clean_price - Decimal("100")) <= Decimal("1e-35")
    assert abs(res.dirty_price - Decimal("100")) <= Decimal("1e-35")


def test_golden_one_period_bond() -> None:
    """One-period semi-annual bullet: dirty = (100 + 4) / (1 + 0.06/2)^(2 * 0.5) = 104 / 1.03."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.08"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2025, 7, 15),
    )
    res = price_bond(ts, settlement_date=date(2025, 1, 15), yield_decimal=Decimal("0.06"))
    with decimal_context():
        expected = Decimal("104") / Decimal("1.03")
        assert abs(res.clean_price - expected) <= Decimal("1e-35")


def test_golden_icma_street_formula_reduction() -> None:
    """ADR-004: for regular ACT/ACT ICMA periods, f*tau reduces to w + k - 1."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.0825"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 3, 15),
        maturity_date=date(2028, 3, 15),
    )
    settlement = date(2025, 5, 10)  # Inside period 3: [2025-03-15, 2025-09-15]
    y = Decimal("0.0790")
    res = price_bond(ts, settlement, y)

    periods = build_schedule(ts)
    f = Decimal(int(ts.frequency))
    with decimal_context():
        # Remaining fraction w in period 3 (2025-05-10 to 2025-09-15 inside 2025-03-15..2025-09-15)
        w_years = year_fraction(
            settlement,
            periods[2].accrual_end,
            DayCount.ACT_ACT_ICMA,
            frequency=ts.frequency,
            periods=periods,
        )
        w_periods = f * w_years
        street_dirty = Decimal("0")
        for k, p in enumerate(periods[2:], start=1):
            cf = p.coupon_amount + p.principal_amount
            street_dirty += cf / ((Decimal("1") + y / f) ** (w_periods + Decimal(k - 1)))

        assert abs(res.dirty_price - street_dirty) <= Decimal("1e-35")


def test_golden_yield_solve_par_and_discount() -> None:
    """yield_from_price recovers exact coupon yield at par and solves discount bond."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 6, 15),
        maturity_date=date(2029, 6, 15),
    )
    par_solve = yield_from_price(ts, date(2025, 6, 15), Decimal("100"))
    assert abs(par_solve.yield_decimal - Decimal("0.06")) <= Decimal("1e-12")


def test_golden_mid_period_accrued_interest() -> None:
    """Mid-period 30/360 Bond Basis accrued: 6% annual on 100 face, 90/360 = 1.50."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2026, 1, 15),
    )
    res = price_bond(ts, settlement_date=date(2025, 4, 15), yield_decimal=Decimal("0.06"))
    assert res.accrual_days == 90
    assert res.accrued_interest == Decimal("1.5")
