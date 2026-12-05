"""Golden and invariant tests for zero curves, z-spread, and batch curve mode (C-08, C-09)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from yieldforge.curves.interpolation import discount_factor_at, zero_rate_at
from yieldforge.curves.spread import price_from_curve, z_spread_from_price
from yieldforge.curves.zero_curve import CurvePoint, ZeroCurve
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    EngineType,
    Frequency,
    Interpolation,
)
from yieldforge.domain.models import TermSheet
from yieldforge.errors import CurveError
from yieldforge.money import decimal_context
from yieldforge.pricing.reference import price_bond
from yieldforge.services.batch_service import BatchItem, run_batch


def _sample_curve(
    interp: Interpolation = Interpolation.LINEAR_ZERO,
    flat_extrap: bool = False,
) -> ZeroCurve:
    return ZeroCurve(
        as_of=date(2025, 1, 15),
        points=(
            CurvePoint(Decimal("0.5"), Decimal("0.05")),
            CurvePoint(Decimal("2.0"), Decimal("0.06")),
            CurvePoint(Decimal("5.0"), Decimal("0.07")),
        ),
        interpolation=interp,
        flat_extrapolation=flat_extrap,
    )


def test_curve_df0_and_pillar_exactness() -> None:
    """C-08: DF(0)=1, DF non-increasing for non-negative rates, pillar points exact."""
    for interp in (Interpolation.LINEAR_ZERO, Interpolation.LOGLINEAR_DF):
        curve = _sample_curve(interp=interp)
        assert discount_factor_at(curve, Decimal("0")) == Decimal("1")
        with decimal_context():
            for pt in curve.points:
                assert abs(zero_rate_at(curve, pt.tenor_years) - pt.zero_rate) <= Decimal("1e-35")
                expected_df = (-pt.zero_rate * pt.tenor_years).exp()
                assert abs(discount_factor_at(curve, pt.tenor_years) - expected_df) <= Decimal(
                    "1e-35"
                )
            df1 = discount_factor_at(curve, Decimal("1.0"))
            df2 = discount_factor_at(curve, Decimal("2.0"))
            df3 = discount_factor_at(curve, Decimal("3.5"))
            assert Decimal("1") > df1 > df2 > df3 > Decimal("0")


def test_curve_extrapolation_policy() -> None:
    """ADR-012: out-of-range raises CURVE_EXTRAPOLATION_LIMIT unless flat_extrapolation=True."""
    strict_curve = _sample_curve(flat_extrap=False)
    with pytest.raises(CurveError) as e_lo:
        zero_rate_at(strict_curve, Decimal("0.25"))
    assert e_lo.value.code == "CURVE_EXTRAPOLATION_LIMIT"

    with pytest.raises(CurveError) as e_hi:
        zero_rate_at(strict_curve, Decimal("10.0"))
    assert e_hi.value.code == "CURVE_EXTRAPOLATION_LIMIT"

    flat_curve = _sample_curve(flat_extrap=True)
    assert zero_rate_at(flat_curve, Decimal("0.25")) == Decimal("0.05")
    assert zero_rate_at(flat_curve, Decimal("10.0")) == Decimal("0.07")


def test_flat_curve_equivalence_to_periodic_yield() -> None:
    """Phase 3 Gate: flat continuous rate r matches periodic yield y = f * (exp(r/f) - 1)."""
    r = Decimal("0.06")
    curve = ZeroCurve(
        as_of=date(2025, 1, 15),
        points=(CurvePoint(Decimal("0.5"), r), CurvePoint(Decimal("10.0"), r)),
        flat_extrapolation=True,
    )
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.07"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2028, 1, 15),
    )
    settlement = date(2025, 4, 10)
    with decimal_context():
        f = Decimal(int(ts.frequency))
        y_equiv = f * ((r / f).exp() - Decimal("1"))
        p_curve = price_from_curve(ts, settlement, curve)
        p_yield = price_bond(ts, settlement, y_equiv)
        assert abs(p_curve.clean_price - p_yield.clean_price) <= Decimal("1e-30")
        assert abs(p_curve.dirty_price - p_yield.dirty_price) <= Decimal("1e-30")


def test_z_spread_round_trip() -> None:
    """C-09: z-spread round-trip within 1e-10 price units."""
    curve = _sample_curve(flat_extrap=True)
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.065"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2029, 1, 15),
    )
    settlement = date(2025, 6, 1)
    true_z = Decimal("0.0125")
    priced = price_from_curve(ts, settlement, curve, z_spread=true_z)
    solved = z_spread_from_price(ts, settlement, curve, priced.clean_price)
    assert abs(solved.z_spread - true_z) <= Decimal("1e-10")
    re_priced = price_from_curve(ts, settlement, curve, z_spread=solved.z_spread)
    assert abs(re_priced.clean_price - priced.clean_price) <= Decimal("1e-10")


def test_batch_curve_mode() -> None:
    """ADR-020: run_batch supports curve + z_spread and clean_price -> z_spread."""
    curve = _sample_curve(flat_extrap=True)
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2028, 1, 15),
    )
    settlement = date(2025, 6, 1)
    direct = price_from_curve(ts, settlement, curve, z_spread=Decimal("0.005"))
    res = run_batch(
        [
            BatchItem(ts, settlement),
            BatchItem(ts, settlement, clean_price=direct.clean_price),
        ],
        engine=EngineType.FAST,
        workers=1,
        curve=curve,
        z_spread=Decimal("0.005"),
    )
    assert res.status == "completed"
    assert res.results[0].z_spread == Decimal("0.005000000000")
    assert res.results[1].z_spread is not None
    assert abs(res.results[1].z_spread - Decimal("0.005")) <= Decimal("1e-9")
