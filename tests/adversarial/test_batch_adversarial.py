"""Adversarial batch tests: per-row error isolation (C-12)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    EngineType,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.errors import ValidationError
from yieldforge.services.batch_service import BatchItem, run_batch


def test_batch_error_isolation() -> None:
    """C-12: batch with injected bad rows returns all good rows + structured errors."""
    good_ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2027, 1, 15),
    )
    items: list[BatchItem | Exception] = [
        BatchItem(good_ts, date(2025, 1, 15), yield_decimal=Decimal("0.06")),
        ValidationError("INVALID_TERM_SHEET", "Simulated CSV parse failure"),
        BatchItem(good_ts, date(2028, 1, 15), yield_decimal=Decimal("0.06")),
        BatchItem(good_ts, date(2025, 1, 15), yield_decimal=Decimal("-5")),
        BatchItem(good_ts, date(2025, 1, 15), clean_price=Decimal("99.5")),
        BatchItem(good_ts, date(2025, 1, 15), clean_price=Decimal("1e60")),
    ]
    res = run_batch(items, engine=EngineType.FAST, workers=2)
    assert res.status == "completed_with_errors"
    assert res.n_items == 6
    assert res.n_errors == 4
    assert [r.index for r in res.results] == [0, 4]
    assert [e.index for e in res.errors] == [1, 2, 3, 5]
    assert res.errors[0].code == "INVALID_TERM_SHEET"
    assert res.errors[1].code == "SETTLEMENT_AFTER_MATURITY"
    assert res.errors[2].code == "YIELD_OUT_OF_BOUNDS"
    assert res.errors[3].code == "SOLVER_NO_BRACKET"
