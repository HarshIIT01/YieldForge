"""Unit tests for THIRTY_360_US Feb EOM, ex-coupon pricing/parity, and SQLite run store."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from yieldforge.dates.daycount import days_between, year_fraction
from yieldforge.domain.enums import BondStructure, BusinessDayConvention, DayCount, Frequency
from yieldforge.domain.models import TermSheet
from yieldforge.errors import ValidationError
from yieldforge.fast.parity import verify_parity_yield
from yieldforge.money import decimal_context
from yieldforge.pricing.reference import price_bond
from yieldforge.storage.sqlite_store import get_run, list_runs, record_run


def test_thirty_360_us_feb_eom_rules() -> None:
    """Verify US-NASD 30/360 February EOM day-count adjustments."""
    assert days_between(date(2024, 2, 29), date(2025, 2, 28), DayCount.THIRTY_360_US) == 360
    assert days_between(date(2025, 2, 28), date(2025, 3, 31), DayCount.THIRTY_360_US) == 30
    with decimal_context():
        expected = Decimal("30") / Decimal("360")
    assert year_fraction(date(2025, 2, 28), date(2025, 3, 31), DayCount.THIRTY_360_US) == expected


def test_ex_coupon_negative_accrued_and_fast_parity() -> None:
    """Ex-coupon settlement produces negative accrued interest and matches fast engine."""
    ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2027, 1, 15),
        ex_coupon_days=7,
    )
    settle = date(2025, 7, 10)  # 5 days before 2025-07-15 coupon
    res = price_bond(ts, settle, Decimal("0.05"))
    assert res.accrued_interest < Decimal("0")
    assert res.accrual_days == -5

    parity = verify_parity_yield(
        [(ts, settle, Decimal("0.05"))],
        ref_clean_pricer=lambda term, s, y: price_bond(term, s, y).clean_price,
    )
    assert parity.passed is True


def test_ex_coupon_days_negative_rejected() -> None:
    """Negative ex_coupon_days is rejected at TermSheet construction."""
    with pytest.raises(ValidationError) as exc_info:
        TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05"),
            structure=BondStructure.FIXED,
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
            business_day=BusinessDayConvention.FOLLOWING,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2026, 1, 1),
            ex_coupon_days=-1,
        )
    assert exc_info.value.code == "INVALID_TERM_SHEET"


def test_sqlite_run_store_roundtrip(tmp_path: Path) -> None:
    """SQLite run store records, lists, and fetches run manifests."""
    db = tmp_path / "runs.sqlite3"
    saved = record_run(
        endpoint="/v1/batch",
        engine="fast",
        n_items=10,
        n_errors=0,
        input_hash="sha256:in",
        output_hash="sha256:out",
        code_version="0.1.0",
        db_path=db,
    )
    listed = list_runs(limit=10, db_path=db)
    assert len(listed) == 1
    assert listed[0].run_id == saved.run_id
    fetched = get_run(saved.run_id, db_path=db)
    assert fetched is not None
    assert fetched.output_hash == "sha256:out"
    assert get_run("missing", db_path=db) is None
