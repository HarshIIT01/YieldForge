"""Zero-curve interpolation and continuous-compounding discount factors."""

from __future__ import annotations

from decimal import Decimal

from yieldforge.curves.zero_curve import ZeroCurve
from yieldforge.domain.enums import Interpolation
from yieldforge.errors import CurveError
from yieldforge.money import decimal_context


def _interpolate_segment(
    p0_t: Decimal,
    p0_r: Decimal,
    p1_t: Decimal,
    p1_r: Decimal,
    t: Decimal,
    method: Interpolation,
) -> Decimal:
    """Interpolate zero rate on a single bracketing segment [p0_t, p1_t]."""
    w = (t - p0_t) / (p1_t - p0_t)
    if method == Interpolation.LINEAR_ZERO:
        return p0_r + w * (p1_r - p0_r)
    neg_rt0 = -p0_r * p0_t
    neg_rt1 = -p1_r * p1_t
    neg_rt = neg_rt0 + w * (neg_rt1 - neg_rt0)
    return -neg_rt / t


def zero_rate_at(curve: ZeroCurve, t: Decimal) -> Decimal:
    """Evaluate continuously compounded zero rate at tenor t (years).

    Args:
        curve: Validated ZeroCurve.
        t: Tenor in years (>= 0).

    Returns:
        Continuously compounded zero rate at tenor t.

    Raises:
        CurveError: CURVE_INVALID if t < 0, or CURVE_EXTRAPOLATION_LIMIT if out of range.
    """
    if t < Decimal("0"):
        raise CurveError(code="CURVE_INVALID", message="Tenor t must be >= 0.")

    pts = curve.points
    if t == Decimal("0"):
        return pts[0].zero_rate

    if t < pts[0].tenor_years:
        if not curve.flat_extrapolation:
            raise CurveError(
                code="CURVE_EXTRAPOLATION_LIMIT",
                message=f"Tenor {t} is below minimum pillar {pts[0].tenor_years}.",
            )
        return pts[0].zero_rate

    if t > pts[-1].tenor_years:
        if not curve.flat_extrapolation:
            raise CurveError(
                code="CURVE_EXTRAPOLATION_LIMIT",
                message=f"Tenor {t} exceeds maximum pillar {pts[-1].tenor_years}.",
            )
        return pts[-1].zero_rate

    with decimal_context():
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            if t == p0.tenor_years:
                return p0.zero_rate
            if p0.tenor_years < t < p1.tenor_years:
                return _interpolate_segment(
                    p0.tenor_years,
                    p0.zero_rate,
                    p1.tenor_years,
                    p1.zero_rate,
                    t,
                    curve.interpolation,
                )

    return pts[-1].zero_rate


def discount_factor_at(curve: ZeroCurve, t: Decimal) -> Decimal:
    """Compute continuously compounded discount factor DF(t) = exp(-r(t) * t).

    Guarantees DF(0) = 1 exactly (C-08).

    Args:
        curve: Validated ZeroCurve.
        t: Tenor in years (>= 0).

    Returns:
        Discount factor Decimal.
    """
    if t < Decimal("0"):
        raise CurveError(code="CURVE_INVALID", message="Tenor t must be >= 0.")
    if t == Decimal("0"):
        return Decimal("1")

    with decimal_context():
        rate = zero_rate_at(curve, t)
        return (-rate * t).exp()
