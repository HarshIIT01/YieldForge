"""Zero-rate curve domain model and validation (ADR-010, ADR-012, ADR-017)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.domain.enums import Interpolation
from yieldforge.errors import CurveError


@dataclass(frozen=True, slots=True)
class CurvePoint:
    """Single zero-curve pillar point.

    Attributes:
        tenor_years: Positive ACT/365F tenor in years from curve as_of date.
        zero_rate: Continuously compounded annual zero rate (decimal fraction).
    """

    tenor_years: Decimal
    zero_rate: Decimal


@dataclass(frozen=True, slots=True)
class ZeroCurve:
    """Continuously compounded zero-rate curve with interpolation and extrapolation policy.

    Attributes:
        as_of: Curve valuation anchor date.
        points: Sorted tuple of >= 2 CurvePoint pillars with strictly increasing tenors.
        interpolation: Interpolation method (LINEAR_ZERO or LOGLINEAR_DF).
        flat_extrapolation: If False, out-of-range tenors raise CURVE_EXTRAPOLATION_LIMIT.
        name: Optional curve name.
        is_sample: True if synthetic/sample curve.
    """

    as_of: date
    points: tuple[CurvePoint, ...]
    interpolation: Interpolation = Interpolation.LINEAR_ZERO
    flat_extrapolation: bool = False
    name: str = "unnamed"
    is_sample: bool = False

    def __post_init__(self) -> None:
        """Validate curve pillar monotonicity, count, and rate bounds."""
        if len(self.points) < 2:
            raise CurveError(
                code="CURVE_INVALID",
                message="ZeroCurve requires at least 2 pillar points.",
            )
        prev_t = Decimal("0")
        for idx, pt in enumerate(self.points):
            if pt.tenor_years <= Decimal("0"):
                raise CurveError(
                    code="CURVE_INVALID",
                    message=f"Curve pillar {idx} tenor must be > 0, got {pt.tenor_years}.",
                )
            if idx > 0 and pt.tenor_years <= prev_t:
                raise CurveError(
                    code="CURVE_INVALID",
                    message="Curve tenors must be strictly increasing.",
                )
            if not (Decimal("-0.05") <= pt.zero_rate <= Decimal("1.0")):
                raise CurveError(
                    code="CURVE_INVALID",
                    message=f"Curve zero_rate {pt.zero_rate} outside bounds [-0.05, 1.0].",
                )
            prev_t = pt.tenor_years
