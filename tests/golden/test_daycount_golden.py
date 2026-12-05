"""Golden day-count tests (>= 40 hand-derived cases across all 6 conventions)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from yieldforge.dates.daycount import days_between, year_fraction
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet
from yieldforge.money import decimal_context

# Each tuple: (start, end, convention, exact_rational, derivation_note)
BASIC_GOLDEN_CASES: list[tuple[date, date, DayCount, Fraction, str]] = [
    # --- ACT/365F (9 cases) ---
    # 2023-01-01 to 2023-07-01: 31+28+31+30+31+30 = 181 days => 181/365
    (date(2023, 1, 1), date(2023, 7, 1), DayCount.ACT_365F, Fraction(181, 365), "181/365"),
    # Leap year 2024: 2024-01-01 to 2024-07-01: 31+29+31+30+31+30 = 182 days => 182/365
    (date(2024, 1, 1), date(2024, 7, 1), DayCount.ACT_365F, Fraction(182, 365), "182/365"),
    # Full non-leap year: 365/365 = 1
    (date(2023, 3, 15), date(2024, 3, 15), DayCount.ACT_365F, Fraction(366, 365), "leap"),
    (date(2022, 3, 15), date(2023, 3, 15), DayCount.ACT_365F, Fraction(1, 1), "365/365"),
    # Feb leap day: 2024-02-28 to 2024-03-01 = 2 days
    (date(2024, 2, 28), date(2024, 3, 1), DayCount.ACT_365F, Fraction(2, 365), "2/365"),
    # 1-day interval
    (date(2025, 6, 30), date(2025, 7, 1), DayCount.ACT_365F, Fraction(1, 365), "1/365"),
    # Zero-length interval
    (date(2025, 6, 30), date(2025, 6, 30), DayCount.ACT_365F, Fraction(0, 1), "0 days"),
    # Multi-year spanning 2023-2025 (365 + 366 = 731 days)
    (date(2023, 1, 1), date(2025, 1, 1), DayCount.ACT_365F, Fraction(731, 365), "731/365"),
    # 31st to 31st: Jan 31 to Mar 31 2023 = 28 + 31 = 59 days
    (date(2023, 1, 31), date(2023, 3, 31), DayCount.ACT_365F, Fraction(59, 365), "59/365"),
    # --- ACT/360 (7 cases) ---
    # 2023-01-01 to 2023-07-01: 181/360
    (date(2023, 1, 1), date(2023, 7, 1), DayCount.ACT_360, Fraction(181, 360), "181/360"),
    # 2024-01-01 to 2024-07-01 (leap): 182/360
    (date(2024, 1, 1), date(2024, 7, 1), DayCount.ACT_360, Fraction(182, 360), "182/360"),
    # 2023-01-01 to 2024-01-01: 365/360
    (date(2023, 1, 1), date(2024, 1, 1), DayCount.ACT_360, Fraction(365, 360), "365/360"),
    # 90-day T-bill style
    (date(2025, 1, 1), date(2025, 4, 1), DayCount.ACT_360, Fraction(90, 360), "90/360"),
    # Feb 29 2024 to Mar 1 2024: 1/360
    (date(2024, 2, 29), date(2024, 3, 1), DayCount.ACT_360, Fraction(1, 360), "1/360"),
    # 180 days: 2025-01-01 to 2025-06-30 = 31+28+31+30+31+29 = 180
    (date(2025, 1, 1), date(2025, 6, 30), DayCount.ACT_360, Fraction(1, 2), "180/360"),
    # Same day
    (date(2024, 2, 29), date(2024, 2, 29), DayCount.ACT_360, Fraction(0, 1), "0 days"),
    # --- 30/360 Bond Basis (8 cases) ---
    # 2023-01-31 to 2023-02-28: D1=31->30, D2=28 => 30*(1) + (28-30) = 28 days
    (date(2023, 1, 31), date(2023, 2, 28), DayCount.THIRTY_360_BOND, Fraction(28, 360), "28"),
    # 2023-01-31 to 2023-03-31: D1=31->30, D2=31->30 (since D1'=30) => 60/360
    (date(2023, 1, 31), date(2023, 3, 31), DayCount.THIRTY_360_BOND, Fraction(60, 360), "60"),
    # 2023-01-30 to 2023-03-31: D1=30, D2=31->30 (since D1'=30) => 60/360
    (date(2023, 1, 30), date(2023, 3, 31), DayCount.THIRTY_360_BOND, Fraction(60, 360), "60"),
    # 2023-01-29 to 2023-03-31: D1=29, D2=31 (NOT clamped since D1'!=30) => 60 + 2 = 62/360
    (date(2023, 1, 29), date(2023, 3, 31), DayCount.THIRTY_360_BOND, Fraction(62, 360), "62"),
    # 2024-02-29 to 2024-08-31: D1=29, D2=31 (NOT clamped) => 180 + 2 = 182/360
    (date(2024, 2, 29), date(2024, 8, 31), DayCount.THIRTY_360_BOND, Fraction(182, 360), "182"),
    # Full year: 2023-05-15 to 2024-05-15 = 360/360 = 1
    (date(2023, 5, 15), date(2024, 5, 15), DayCount.THIRTY_360_BOND, Fraction(1, 1), "360/360"),
    # Semi-annual: 2023-03-15 to 2023-09-15 = 180/360 = 0.5
    (date(2023, 3, 15), date(2023, 9, 15), DayCount.THIRTY_360_BOND, Fraction(1, 2), "180/360"),
    # 2023-02-28 to 2023-03-31: D1=28, D2=31 => 30 + 3 = 33/360
    (date(2023, 2, 28), date(2023, 3, 31), DayCount.THIRTY_360_BOND, Fraction(33, 360), "33"),
    # --- 30E/360 Eurobond (7 cases) ---
    # 2023-01-29 to 2023-03-31: D1=29, D2=31->30 (always clamped in 30E/360) => 61/360
    (date(2023, 1, 29), date(2023, 3, 31), DayCount.THIRTY_E_30, Fraction(61, 360), "61"),
    # 2024-02-29 to 2024-08-31: D1=29, D2=31->30 => 181/360
    (date(2024, 2, 29), date(2024, 8, 31), DayCount.THIRTY_E_30, Fraction(181, 360), "181"),
    # 2023-01-31 to 2023-03-31: D1=30, D2=30 => 60/360
    (date(2023, 1, 31), date(2023, 3, 31), DayCount.THIRTY_E_30, Fraction(60, 360), "60"),
    # 2023-02-28 to 2023-03-31: D1=28, D2=30 => 32/360
    (date(2023, 2, 28), date(2023, 3, 31), DayCount.THIRTY_E_30, Fraction(32, 360), "32"),
    # 2023-03-31 to 2023-04-30: D1=30, D2=30 => 30/360
    (date(2023, 3, 31), date(2023, 4, 30), DayCount.THIRTY_E_30, Fraction(30, 360), "30"),
    # Full year
    (date(2024, 1, 1), date(2025, 1, 1), DayCount.THIRTY_E_30, Fraction(1, 1), "360/360"),
    # 1 day
    (date(2023, 1, 30), date(2023, 1, 31), DayCount.THIRTY_E_30, Fraction(0, 1), "30-30=0"),
    # --- ACT/ACT ISDA (6 cases) ---
    # Full non-leap year 2023: 365/365 = 1
    (date(2023, 1, 1), date(2024, 1, 1), DayCount.ACT_ACT_ISDA, Fraction(1, 1), "365/365"),
    # Full leap year 2024: 366/366 = 1
    (date(2024, 1, 1), date(2025, 1, 1), DayCount.ACT_ACT_ISDA, Fraction(1, 1), "366/366"),
    # Cross-year 2023-07-01 to 2024-07-01: 184/365 + 182/366
    (
        date(2023, 7, 1),
        date(2024, 7, 1),
        DayCount.ACT_ACT_ISDA,
        Fraction(184, 365) + Fraction(182, 366),
        "184/365 + 182/366",
    ),
    # 2024-02-28 to 2024-03-01 (leap): 2/366
    (date(2024, 2, 28), date(2024, 3, 1), DayCount.ACT_ACT_ISDA, Fraction(2, 366), "2/366"),
    # 2023-02-28 to 2023-03-01 (non-leap): 1/365
    (date(2023, 2, 28), date(2023, 3, 1), DayCount.ACT_ACT_ISDA, Fraction(1, 365), "1/365"),
    # 2020-01-01 to 2022-01-01 (2020 leap 366/366 + 2021 non-leap 365/365 = 2)
    (date(2020, 1, 1), date(2022, 1, 1), DayCount.ACT_ACT_ISDA, Fraction(2, 1), "1 + 1"),
]


@pytest.mark.parametrize(
    ("start", "end", "convention", "expected_frac", "note"),
    BASIC_GOLDEN_CASES,
)
def test_basic_daycount_golden(
    start: date,
    end: date,
    convention: DayCount,
    expected_frac: Fraction,
    note: str,
) -> None:
    """Verify hand-derived day-count fractions across ACT/365F, ACT/360, 30/360, ISDA."""
    with decimal_context():
        actual = year_fraction(start, end, convention)
        expected = Decimal(expected_frac.numerator) / Decimal(expected_frac.denominator)
        assert abs(actual - expected) <= Decimal("1e-35"), f"Failed {note}: {actual} != {expected}"


def test_days_between_golden() -> None:
    """Verify days_between numerator counts."""
    assert days_between(date(2023, 1, 29), date(2023, 3, 31), DayCount.THIRTY_360_BOND) == 62
    assert days_between(date(2023, 1, 29), date(2023, 3, 31), DayCount.THIRTY_E_30) == 61
    assert days_between(date(2024, 2, 28), date(2024, 3, 1), DayCount.ACT_365F) == 2


# --- ACT/ACT ICMA Golden Cases (ADR-022) ---


def _icma_sheet(
    issue: date,
    maturity: date,
    freq: Frequency = Frequency.SEMI_ANNUAL,
    stub: StubRule = StubRule.SHORT_FIRST,
    first_coupon: date | None = None,
    eom: bool = False,
) -> TermSheet:
    return TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        structure=BondStructure.FIXED,
        frequency=freq,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=issue,
        first_coupon_date=first_coupon,
        maturity_date=maturity,
        stub=stub,
        end_of_month=eom,
    )


def test_icma_regular_period_and_subinterval() -> None:
    """Regular semi-annual period 2025-03-15..2025-09-15 (184 days) => 0.5 full, 92/368 half."""
    ts = _icma_sheet(date(2025, 3, 15), date(2026, 3, 15))
    periods = build_schedule(ts)
    with decimal_context():
        # Full regular period = 1/2 = 0.5 exactly
        assert periods[0].is_stub is False
        assert periods[0].dcf == Decimal("0.5")
        # Sub-interval: 2025-03-15 to 2025-06-15 = 31+30+31 = 92 days; period = 184 days
        # DCF = 92 / (2 * 184) = 0.25
        sub = year_fraction(
            date(2025, 3, 15),
            date(2025, 6, 15),
            DayCount.ACT_ACT_ICMA,
            frequency=ts.frequency,
            periods=periods,
        )
        assert sub == Decimal(92) / Decimal(368)


def test_icma_short_first_stub_golden() -> None:
    """Short first stub: issue=2025-05-01, maturity=2026-03-15, semi-annual.

    Backward from 2026-03-15: 2025-09-15, quasi q0=2025-03-15 (184d in [2025-03-15, 2025-09-15]).
    Stub [2025-05-01, 2025-09-15] has 30+30+31+31+15 = 137 days.
    DCF = 137 / (2 * 184) = 137 / 368.
    """
    ts = _icma_sheet(date(2025, 5, 1), date(2026, 3, 15), stub=StubRule.SHORT_FIRST)
    periods = build_schedule(ts)
    assert periods[0].is_stub is True
    assert periods[0].quasi_periods == ((date(2025, 3, 15), date(2025, 9, 15)),)
    with decimal_context():
        expected = Decimal(137) / Decimal(2 * 184)
        assert periods[0].dcf == expected


def test_icma_long_first_stub_golden() -> None:
    """Long first stub: issue=2024-11-01, maturity=2026-03-15, semi-annual.

    Backward from 2026-03-15: 2025-09-15, q1=2025-03-15 (184d), q0=2024-09-15 (181d).
    Stub [2024-11-01, 2025-09-15] splits into:
      - [2024-11-01, 2025-03-15]: 30+31+31+28+14 = 134 days inside [2024-09-15, 2025-03-15] (181d)
      - [2025-03-15, 2025-09-15]: 184 days inside [2025-03-15, 2025-09-15] (184d) -> 0.5
    DCF = 134 / (2 * 181) + 0.5.
    """
    ts = _icma_sheet(date(2024, 11, 1), date(2026, 3, 15), stub=StubRule.LONG_FIRST)
    periods = build_schedule(ts)
    assert periods[0].is_stub is True
    assert periods[0].quasi_periods == (
        (date(2024, 9, 15), date(2025, 3, 15)),
        (date(2025, 3, 15), date(2025, 9, 15)),
    )
    with decimal_context():
        expected = Decimal(134) / Decimal(2 * 181) + Decimal("0.5")
        assert abs(periods[0].dcf - expected) <= Decimal("1e-35")


def test_icma_short_last_stub_golden() -> None:
    """Short last stub: issue=2025-03-15, maturity=2025-11-01, semi-annual.

    Forward from issue=2025-03-15: p1=2025-09-15, q1=2026-03-15 (181d in [2025-09-15, 2026-03-15]).
    Stub [2025-09-15, 2025-11-01] has 15+31+1 = 47 days.
    DCF = 47 / (2 * 181) = 47 / 362.
    """
    ts = _icma_sheet(date(2025, 3, 15), date(2025, 11, 1), stub=StubRule.SHORT_LAST)
    periods = build_schedule(ts)
    assert periods[-1].is_stub is True
    assert periods[-1].quasi_periods == ((date(2025, 9, 15), date(2026, 3, 15)),)
    with decimal_context():
        expected = Decimal(47) / Decimal(2 * 181)
        assert periods[-1].dcf == expected


def test_icma_aug31_and_feb29_maturities_and_leap_year() -> None:
    """Hand-derived ICMA cases for Aug-31 EOM, Feb-29 EOM, and leap-year periods."""
    # 1. Aug-31 maturity with EOM=True, semi-annual: 2024-02-29 .. 2025-08-31
    # Anchor=2025-08-31 (EOM): -6m=2025-02-28, -12m=2024-08-31, -18m=2024-02-29 (leap!)
    ts_aug31 = _icma_sheet(date(2024, 2, 29), date(2025, 8, 31), eom=True)
    p_aug31 = build_schedule(ts_aug31)
    assert [(p.accrual_start, p.accrual_end) for p in p_aug31] == [
        (date(2024, 2, 29), date(2024, 8, 31)),
        (date(2024, 8, 31), date(2025, 2, 28)),
        (date(2025, 2, 28), date(2025, 8, 31)),
    ]
    assert all(not p.is_stub for p in p_aug31)
    # 2024-02-29 to 2024-05-31 = 1+30+31+30 = 92 days inside 184-day period [2024-02-29, 2024-08-31]
    with decimal_context():
        dcf_leap = year_fraction(
            date(2024, 2, 29),
            date(2024, 5, 31),
            DayCount.ACT_ACT_ICMA,
            frequency=Frequency.SEMI_ANNUAL,
            periods=p_aug31,
        )
        assert dcf_leap == Decimal(92) / Decimal(2 * 184)

    # 2. Feb-29 maturity (2024-02-29) without EOM, annual: 2020-02-29 .. 2024-02-29
    # Anchor=2024-02-29: -12m=2023-02-28 (clamped), -24m=2022-02-28, -48m=2020-02-29
    ts_feb29 = _icma_sheet(
        date(2020, 2, 29),
        date(2024, 2, 29),
        freq=Frequency.ANNUAL,
        eom=False,
    )
    p_feb29 = build_schedule(ts_feb29)
    assert [(p.accrual_start, p.accrual_end) for p in p_feb29] == [
        (date(2020, 2, 29), date(2021, 2, 28)),
        (date(2021, 2, 28), date(2022, 2, 28)),
        (date(2022, 2, 28), date(2023, 2, 28)),
        (date(2023, 2, 28), date(2024, 2, 29)),
    ]
    assert all(not p.is_stub for p in p_feb29)
    # Leap-year period [2023-02-28, 2024-02-29] has 366 days; mid-point 2023-08-29 = 182 days
    with decimal_context():
        dcf_feb29 = year_fraction(
            date(2023, 2, 28),
            date(2023, 8, 29),
            DayCount.ACT_ACT_ICMA,
            frequency=Frequency.ANNUAL,
            periods=p_feb29,
        )
        assert dcf_feb29 == Decimal(182) / Decimal(366)


def test_icma_multi_period_equals_w_plus_k_minus_1_over_f() -> None:
    """Verify multi-period ICMA DCF equals w + (k - 1)/f for regular periods (ADR-022)."""
    ts = _icma_sheet(date(2024, 3, 15), date(2027, 3, 15), freq=Frequency.SEMI_ANNUAL)
    periods = build_schedule(ts)
    settlement = date(2024, 11, 10)  # Inside period index 2: [2024-09-15, 2025-03-15] (181 days)
    f = int(ts.frequency)

    with decimal_context():
        # Remaining fraction in period 2: 2024-11-10 to 2025-03-15 = 20+31+31+28+15 = 125 days
        # w = 125 / (2 * 181)
        w = Decimal(125) / Decimal(f * 181)
        for k, target_period in enumerate(periods[1:], start=1):
            tau = year_fraction(
                settlement,
                target_period.accrual_end,
                DayCount.ACT_ACT_ICMA,
                frequency=ts.frequency,
                periods=periods,
            )
            expected = w + Decimal(k - 1) / Decimal(f)
            assert abs(tau - expected) <= Decimal("1e-35")
