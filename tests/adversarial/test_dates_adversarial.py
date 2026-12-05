"""Adversarial tests for dates, calendars, schedules, and TermSheet validation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from yieldforge.dates.calendar import load_calendar_csv
from yieldforge.dates.daycount import days_between, year_fraction
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
)
from yieldforge.domain.models import AmortizationItem, StepCoupon, TermSheet
from yieldforge.errors import ValidationError


def test_1_day_and_100_year_bonds() -> None:
    """1-day bond and 100-year monthly bond (1200 periods) both build cleanly."""
    one_day = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        structure=BondStructure.FIXED,
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.FOLLOWING,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2025, 1, 2),
    )
    assert len(build_schedule(one_day)) == 1

    century = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        structure=BondStructure.FIXED,
        frequency=Frequency.MONTHLY,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2125, 1, 15),
    )
    assert len(build_schedule(century)) == 1200


def test_schedule_explosion_rejected() -> None:
    """Bond exceeding max_periods raises ValidationError."""
    too_long = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        structure=BondStructure.FIXED,
        frequency=Frequency.MONTHLY,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2000, 1, 15),
        maturity_date=date(2150, 1, 15),
    )
    with pytest.raises(ValidationError):
        build_schedule(too_long)


def test_adversarial_term_sheet_validation() -> None:
    """Invalid TermSheet fields raise structured ValidationError."""
    with pytest.raises(ValidationError) as e_face:
        TermSheet(
            face_value=Decimal("0"),
            coupon_rate=Decimal("0.05"),
            structure=BondStructure.FIXED,
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2026, 1, 1),
        )
    assert e_face.value.code == "NEGATIVE_OR_ZERO_FACE"

    with pytest.raises(ValidationError) as e_zero:
        TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05"),
            structure=BondStructure.ZERO,
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2026, 1, 1),
        )
    assert e_zero.value.code == "INVALID_TERM_SHEET"

    with pytest.raises(ValidationError) as e_dates:
        TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05"),
            structure=BondStructure.FIXED,
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=date(2026, 1, 1),
            maturity_date=date(2025, 1, 1),
        )
    assert e_dates.value.code == "INVALID_DATE_ORDER"

    with pytest.raises(ValidationError):
        TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05"),
            structure=BondStructure.STEPPED,
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2028, 1, 1),
            step_schedule=(
                StepCoupon(date(2027, 1, 1), Decimal("0.06")),
                StepCoupon(date(2026, 1, 1), Decimal("0.07")),
            ),
        )

    with pytest.raises(ValidationError):
        TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05"),
            structure=BondStructure.AMORTIZING,
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2027, 1, 1),
            amortization=(AmortizationItem(date(2026, 1, 1), Decimal("50")),),
        )


def test_adversarial_daycount_and_calendar(tmp_path: Path) -> None:
    """Invalid date orders and malformed calendar CSVs raise ValidationError."""
    with pytest.raises(ValidationError):
        days_between(date(2025, 2, 1), date(2025, 1, 1), DayCount.ACT_365F)

    with pytest.raises(ValidationError):
        year_fraction(date(2025, 2, 1), date(2025, 1, 1), DayCount.ACT_365F)

    with pytest.raises(ValidationError):
        year_fraction(date(2025, 1, 1), date(2025, 6, 1), DayCount.ACT_ACT_ICMA)

    bad_cal = tmp_path / "bad.csv"
    bad_cal.write_text("not_date,desc\n2025-01-01,New Year\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        load_calendar_csv(bad_cal, "BAD")

    good_cal = tmp_path / "good.csv"
    good_cal.write_text("# SAMPLE\ndate,description\n2025-01-01,Holiday\n", encoding="utf-8")
    cal = load_calendar_csv(good_cal, "SAMPLE", is_sample=True)
    assert date(2025, 1, 1) in cal.holidays
