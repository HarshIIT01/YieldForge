"""Pricing invariants (C-03, C-04, C-06, C-07) and 10,000-bond round-trip gate."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import random

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet
from yieldforge.money import decimal_context
from yieldforge.pricing.reference import price_bond, yield_from_price


def test_pricing_identities_and_monotonicity() -> None:
    """C-04 & C-06: dirty = clean + accrued, dirty = sum(PV), monotone in yield, convexity > 0."""
    ts = TermSheet(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.MODIFIED_FOLLOWING,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
    )
    settlement = date(2025, 4, 10)
    yields = [Decimal("0.01"), Decimal("0.05"), Decimal("0.09"), Decimal("0.15")]
    prices: list[Decimal] = []

    with decimal_context():
        for y in yields:
            res = price_bond(ts, settlement, y)
            assert res.dirty_price == res.clean_price + res.accrued_interest
            pv_sum = sum((row.pv for row in res.pv_table), Decimal("0"))
            assert abs(res.dirty_price - pv_sum) <= Decimal("1e-34")
            assert res.risk.convexity > Decimal("0")
            assert res.risk.macaulay_duration > Decimal("0")
            assert res.risk.modified_duration > Decimal("0")
            assert res.risk.dv01 > Decimal("0")
            prices.append(res.clean_price)

    for i in range(len(prices) - 1):
        assert prices[i] > prices[i + 1]


def test_risk_matches_central_finite_differences() -> None:
    """C-07: analytic modified duration, convexity, and DV01 match finite differences."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.065"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 3, 15),
        maturity_date=date(2030, 3, 15),
    )
    settlement = date(2025, 5, 20)
    y = Decimal("0.058")
    dy = Decimal("1e-6")

    with decimal_context():
        p0 = price_bond(ts, settlement, y)
        p_up = price_bond(ts, settlement, y + dy).dirty_price
        p_dn = price_bond(ts, settlement, y - dy).dirty_price

        fd_mod_dur = -(p_up - p_dn) / (Decimal("2") * dy * p0.dirty_price)
        fd_convexity = (p_up - Decimal("2") * p0.dirty_price + p_dn) / (dy * dy * p0.dirty_price)
        fd_dv01 = p0.dirty_price * fd_mod_dur * Decimal("0.0001")

        assert abs(p0.risk.modified_duration - fd_mod_dur) <= Decimal("1e-8")
        assert abs(p0.risk.convexity - fd_convexity) <= Decimal("1e-5")
        assert abs(p0.risk.dv01 - fd_dv01) <= Decimal("1e-10")


def test_round_trip_10000_generated_bonds() -> None:
    """C-03 & Phase 2 Gate: price(yield(P)) == P within 1e-10 per 100 face for 10,000 bonds."""
    rng = random.Random(42)
    day_counts = list(DayCount)
    freqs = list(Frequency)
    stubs = list(StubRule)
    base_issue = date(2022, 1, 1)

    for _ in range(10_000):
        months_len = rng.randint(6, 120)
        issue = base_issue + timedelta(days=rng.randint(0, 730))
        maturity = issue + timedelta(days=months_len * 30 + rng.randint(1, 25))
        settle_offset = rng.randint(0, (maturity - issue).days - 1)
        settlement = issue + timedelta(days=settle_offset)
        is_zero = rng.random() < 0.15
        coupon = Decimal("0") if is_zero else Decimal(str(round(rng.uniform(0.01, 0.12), 4)))
        ts = TermSheet(
            face_value=Decimal("100"),
            coupon_rate=coupon,
            structure=BondStructure.ZERO if is_zero else BondStructure.FIXED,
            frequency=rng.choice(freqs),
            day_count=rng.choice(day_counts),
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=issue,
            maturity_date=maturity,
            stub=rng.choice(stubs),
        )
        true_y = Decimal(str(round(rng.uniform(-0.02, 0.20), 6)))
        priced = price_bond(ts, settlement, true_y)
        if priced.clean_price <= Decimal("0"):
            continue
        solved = yield_from_price(ts, settlement, priced.clean_price)
        assert abs(solved.price_check - priced.clean_price) <= Decimal("1e-10")
