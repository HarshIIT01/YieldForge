"""Determinism and worker-count independence tests (C-11)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import subprocess
import sys

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    EngineType,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.services.batch_service import BatchItem, run_batch


def _sample_items(n: int = 200) -> list[BatchItem]:
    items: list[BatchItem] = []
    for i in range(n):
        ts = TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05") + Decimal(i % 5) * Decimal("0.005"),
            structure=BondStructure.FIXED,
            frequency=Frequency.SEMI_ANNUAL,
            day_count=DayCount.ACT_ACT_ICMA,
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=date(2024, 3, 15),
            maturity_date=date(2028, 3, 15),
        )
        settle = date(2025, 1, 1) + timedelta(days=i)
        if i % 2 == 0:
            items.append(BatchItem(ts, settle, yield_decimal=Decimal("0.06")))
        else:
            items.append(BatchItem(ts, settle, clean_price=Decimal("98.50")))
    return items


def test_determinism_worker_count_1_vs_4() -> None:
    """C-11: workers=1 and workers=4 produce identical output_hash and results."""
    items = _sample_items(200)
    res1 = run_batch(items, engine=EngineType.FAST, workers=1)
    res4 = run_batch(items, engine=EngineType.FAST, workers=4)
    assert res1.manifest.output_hash == res4.manifest.output_hash
    assert res1.results == res4.results
    assert res1.errors == res4.errors


def test_determinism_across_processes() -> None:
    """C-11: two separate Python processes produce identical output_hash."""
    code = (
        "from datetime import date; from decimal import Decimal; "
        "from yieldforge.domain.enums import *; "
        "from yieldforge.domain.models import TermSheet; "
        "from yieldforge.services.batch_service import BatchItem, run_batch; "
        "ts = TermSheet(Decimal('100'), Decimal('0.06'), BondStructure.FIXED, "
        "Frequency.SEMI_ANNUAL, DayCount.ACT_365F, BusinessDayConvention.UNADJUSTED, "
        "date(2024,1,15), date(2027,1,15)); "
        "res = run_batch([BatchItem(ts, date(2025,3,1), yield_decimal=Decimal('0.05'))]*20, "
        "engine=EngineType.FAST, workers=1); "
        "print(res.manifest.output_hash)"
    )
    h1 = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    h2 = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    assert h1.startswith("sha256:")
    assert h1 == h2
