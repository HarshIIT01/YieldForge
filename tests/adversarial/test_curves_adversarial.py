"""Adversarial tests for ZeroCurve validation, interpolation bounds, and z-spread errors."""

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
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.errors import CurveError, ValidationError


def test_zero_curve_invalid_pillars() -> None:
    """ZeroCurve rejects <2 points, non-positive tenor, non-monotone tenor, and OOB rates."""
    with pytest.raises(CurveError) as e1:
        ZeroCurve(as_of=date(2025, 1, 1), points=(CurvePoint(Decimal("1"), Decimal("0.05")),))
    assert e1.value.code == "CURVE_INVALID"

    with pytest.raises(CurveError):
        ZeroCurve(
            as_of=date(2025, 1, 1),
            points=(
                CurvePoint(Decimal("0"), Decimal("0.05")),
                CurvePoint(Decimal("1"), Decimal("0.05")),
            ),
        )

    with pytest.raises(CurveError):
        ZeroCurve(
            as_of=date(2025, 1, 1),
            points=(
                CurvePoint(Decimal("2"), Decimal("0.05")),
                CurvePoint(Decimal("1"), Decimal("0.06")),
            ),
        )

    with pytest.raises(CurveError):
        ZeroCurve(
            as_of=date(2025, 1, 1),
            points=(
                CurvePoint(Decimal("1"), Decimal("-0.10")),
                CurvePoint(Decimal("2"), Decimal("0.05")),
            ),
        )


def test_curve_negative_tenor_and_as_of_after_settlement() -> None:
    """Negative tenors, as_of > settlement_date, and clean_price <= 0 raise typed errors."""
    curve = ZeroCurve(
        as_of=date(2025, 6, 1),
        points=(
            CurvePoint(Decimal("0.5"), Decimal("0.05")),
            CurvePoint(Decimal("5.0"), Decimal("0.07")),
        ),
        flat_extrapolation=True,
    )
    with pytest.raises(CurveError):
        zero_rate_at(curve, Decimal("-0.1"))
    with pytest.raises(CurveError):
        discount_factor_at(curve, Decimal("-0.1"))

    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2028, 1, 1),
    )
    with pytest.raises(CurveError) as e_asof:
        price_from_curve(ts, date(2025, 5, 1), curve)
    assert e_asof.value.code == "CURVE_INVALID"

    with pytest.raises(ValidationError):
        z_spread_from_price(ts, date(2025, 7, 1), curve, Decimal("0"))
