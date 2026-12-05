"""Adversarial pricing and Brent solver tests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.errors import SolverError, ValidationError
from yieldforge.pricing.reference import price_bond, yield_from_price


def _sample_sheet() -> TermSheet:
    return TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2027, 1, 15),
    )


def test_settlement_boundary_errors() -> None:
    """Settlement before issue, on maturity, or after maturity raises ValidationError."""
    ts = _sample_sheet()
    with pytest.raises(ValidationError) as e_before:
        price_bond(ts, date(2024, 1, 14), Decimal("0.05"))
    assert e_before.value.code == "SETTLEMENT_BEFORE_ISSUE"

    with pytest.raises(ValidationError) as e_mat:
        price_bond(ts, date(2027, 1, 15), Decimal("0.05"))
    assert e_mat.value.code == "SETTLEMENT_AFTER_MATURITY"

    with pytest.raises(ValidationError) as e_after:
        price_bond(ts, date(2027, 1, 16), Decimal("0.05"))
    assert e_after.value.code == "SETTLEMENT_AFTER_MATURITY"


def test_settlement_on_issue_and_maturity_minus_1_day() -> None:
    """Settlement on issue_date has accrued=0; maturity-1 day prices final cash flow."""
    ts = _sample_sheet()
    on_issue = price_bond(ts, ts.issue_date, Decimal("0.06"))
    assert on_issue.accrued_interest == Decimal("0")

    mat_minus_1 = price_bond(ts, date(2027, 1, 14), Decimal("0.06"))
    assert len(mat_minus_1.pv_table) == 1
    assert mat_minus_1.dirty_price > Decimal("100")


def test_yield_bounds_and_extreme_yields() -> None:
    """Yield <= -frequency raises YIELD_OUT_OF_BOUNDS; negative > -f and 1000% succeed."""
    ts = _sample_sheet()
    with pytest.raises(ValidationError) as e_oob:
        price_bond(ts, date(2025, 1, 15), Decimal("-2"))
    assert e_oob.value.code == "YIELD_OUT_OF_BOUNDS"

    neg_ok = price_bond(ts, date(2025, 1, 15), Decimal("-0.5"))
    assert neg_ok.dirty_price > Decimal("100")

    huge_ok = price_bond(ts, date(2025, 1, 15), Decimal("10"))
    assert huge_ok.dirty_price > Decimal("0")


def test_solver_errors_on_impossible_prices() -> None:
    """Non-positive clean price raises ValidationError; unreachable raises SOLVER_NO_BRACKET."""
    ts = _sample_sheet()
    with pytest.raises(ValidationError):
        yield_from_price(ts, date(2025, 1, 15), Decimal("0"))

    with pytest.raises(SolverError) as e_nb:
        yield_from_price(ts, date(2025, 1, 15), Decimal("1e60"))
    assert e_nb.value.code == "SOLVER_NO_BRACKET"

    from yieldforge.config import EngineConfig

    with pytest.raises(SolverError) as e_nc:
        yield_from_price(
            ts,
            date(2025, 1, 15),
            Decimal("95"),
            config=EngineConfig(solver_max_iter=1),
        )
    assert e_nc.value.code == "SOLVER_NO_CONVERGENCE"
