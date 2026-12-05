"""Differential parity tests: reference Decimal vs fast NumPy float64 (C-10, ADR-015)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import random

import numpy as np

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet
from yieldforge.fast.batch_engine import price_batch_yield, solve_yield_batch
from yieldforge.fast.packing import PackedBatch, pack_bonds
from yieldforge.fast.parity import verify_parity_yield
from yieldforge.pricing.reference import price_bond, yield_from_price


def test_zero_length_segment_guard_before_reduceat() -> None:
    """Guard against np.add.reduceat returning next element on empty segments."""
    ts1 = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0"),
        structure=BondStructure.ZERO,
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2026, 1, 1),
    )
    packed_normal = pack_bonds([(ts1, date(2025, 1, 1)), (ts1, date(2025, 1, 1))])
    # Inject a synthetic 0-cashflow bond at index 1 between two 1-cashflow bonds
    packed_with_empty = PackedBatch(
        n_bonds=3,
        cf_amounts=packed_normal.cf_amounts,
        cf_taus=packed_normal.cf_taus,
        cf_counts=np.asarray([1, 0, 1], dtype=np.int64),
        nonempty_indices=np.asarray([0, 2], dtype=np.int64),
        reduceat_starts=np.asarray([0, 1], dtype=np.int64),
        frequencies=np.asarray([1.0, 1.0, 1.0], dtype=np.float64),
        accrued=np.asarray([0.0, 0.0, 0.0], dtype=np.float64),
    )
    out = price_batch_yield(packed_with_empty, np.asarray([0.08, 0.08, 0.08], dtype=np.float64))
    assert out.dirty_price[1] == 0.0
    assert abs(out.clean_price[0] - 100.0 / 1.08) < 1e-12
    assert abs(out.clean_price[2] - 100.0 / 1.08) < 1e-12


def test_fast_vs_reference_yield_to_price_100k() -> None:
    """C-10: Parity on 100,000 random valid bonds (yield -> price) <= 1e-9 relative error."""
    rng = random.Random(12345)
    day_counts = list(DayCount)
    freqs = list(Frequency)
    stubs = list(StubRule)
    base_issue = date(2022, 1, 1)

    items: list[tuple[TermSheet, date, Decimal]] = []
    for _ in range(100_000):
        months_len = rng.randint(6, 60)
        issue = base_issue + timedelta(days=rng.randint(0, 730))
        maturity = issue + timedelta(days=months_len * 30 + rng.randint(1, 25))
        settlement = issue + timedelta(days=rng.randint(0, (maturity - issue).days - 1))
        is_zero = rng.random() < 0.15
        coupon = Decimal("0") if is_zero else Decimal(str(round(rng.uniform(0.01, 0.10), 4)))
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
        y = Decimal(str(round(rng.uniform(-0.02, 0.15), 6)))
        items.append((ts, settlement, y))

    report = verify_parity_yield(
        items,
        ref_clean_pricer=lambda ts, s, y: price_bond(ts, s, y).clean_price,
        tolerance=1e-9,
    )
    print(
        f"PARITY_100K max_rel_error={report.max_rel_error:.3e} "
        f"p99_rel_error={report.p99_rel_error:.3e} worst_item={report.worst_item}"
    )
    assert report.n_items == 100_000
    assert report.passed, (
        f"Parity failed: max_rel_error={report.max_rel_error}, "
        f"p99={report.p99_rel_error}, worst={report.worst_item}"
    )


def test_fast_vs_reference_price_to_yield_parity() -> None:
    """ADR-015: Fast safeguarded bisection+Newton matches reference Brent within 1e-9."""
    rng = random.Random(99)
    day_counts = list(DayCount)
    freqs = list(Frequency)
    base_issue = date(2023, 1, 1)

    pairs: list[tuple[TermSheet, date]] = []
    targets: list[float] = []
    ref_yields: list[float] = []

    for _ in range(500):
        issue = base_issue + timedelta(days=rng.randint(0, 365))
        maturity = issue + timedelta(days=rng.randint(180, 1800))
        settlement = issue + timedelta(days=rng.randint(0, (maturity - issue).days - 1))
        ts = TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal(str(round(rng.uniform(0.02, 0.09), 4))),
            structure=BondStructure.FIXED,
            frequency=rng.choice(freqs),
            day_count=rng.choice(day_counts),
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=issue,
            maturity_date=maturity,
        )
        y_true = Decimal(str(round(rng.uniform(-0.01, 0.15), 6)))
        p_clean = price_bond(ts, settlement, y_true).clean_price
        y_ref = yield_from_price(ts, settlement, p_clean).yield_decimal
        pairs.append((ts, settlement))
        targets.append(float(p_clean))
        ref_yields.append(float(y_ref))

    packed = pack_bonds(pairs)
    fast_y, fallback = solve_yield_batch(packed, np.asarray(targets, dtype=np.float64))
    assert int(np.sum(fallback)) == 0
    max_abs_err = float(np.max(np.abs(fast_y - np.asarray(ref_yields, dtype=np.float64))))
    assert max_abs_err <= 1e-9
