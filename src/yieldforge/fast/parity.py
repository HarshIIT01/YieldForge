"""Reference-vs-fast parity verification utilities."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import numpy as np

from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.domain.models import TermSheet
from yieldforge.fast.batch_engine import price_batch_yield
from yieldforge.fast.packing import pack_bonds


@dataclass(frozen=True, slots=True)
class ParityReport:
    """Numerical parity statistics between reference Decimal and fast float64 engines.

    Attributes:
        n_items: Number of bonds compared.
        max_rel_error: Maximum relative error in clean_price.
        p99_rel_error: 99th-percentile relative error in clean_price.
        worst_item: Index of the bond with maximum relative error.
        tolerance: Configured relative error tolerance.
        passed: True if max_rel_error <= tolerance.
    """

    n_items: int
    max_rel_error: float
    p99_rel_error: float
    worst_item: int
    tolerance: float
    passed: bool


def verify_parity_yield(
    items: Sequence[tuple[TermSheet, date, Decimal]],
    ref_clean_pricer: Callable[[TermSheet, date, Decimal], Decimal],
    tolerance: float = 1e-9,
    calendar: Calendar = WEEKENDS_ONLY,
) -> ParityReport:
    """Run both reference and fast engines on items and measure relative error.

    Args:
        items: Sequence of (TermSheet, settlement_date, yield_decimal).
        ref_clean_pricer: Reference clean-price callable (injected to obey import matrix).
        tolerance: Maximum allowed relative error.
        calendar: Holiday calendar.

    Returns:
        ParityReport with measured max/p99 relative errors.
    """
    if not items:
        return ParityReport(0, 0.0, 0.0, 0, tolerance, True)

    packed = pack_bonds([(ts, s) for ts, s, _ in items], calendar)
    yields_arr = np.asarray([float(y) for _, _, y in items], dtype=np.float64)
    fast_out = price_batch_yield(packed, yields_arr)

    rel_errors = np.zeros(len(items), dtype=np.float64)
    for idx, (ts, settle, y) in enumerate(items):
        ref_clean = float(ref_clean_pricer(ts, settle, y))
        fast_clean = float(fast_out.clean_price[idx])
        denom = max(abs(ref_clean), 1.0)
        rel_errors[idx] = abs(fast_clean - ref_clean) / denom

    worst_idx = int(np.argmax(rel_errors))
    max_err = float(rel_errors[worst_idx])
    p99_err = float(np.percentile(rel_errors, 99))
    return ParityReport(
        n_items=len(items),
        max_rel_error=max_err,
        p99_rel_error=p99_err,
        worst_item=worst_idx,
        tolerance=tolerance,
        passed=max_err <= tolerance,
    )
