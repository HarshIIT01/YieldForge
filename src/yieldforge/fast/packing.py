"""Pack bond schedules into contiguous float64 NumPy arrays for vectorized pricing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import numpy as np
import numpy.typing as npt

from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.dates.daycount import year_fraction
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import BondStructure
from yieldforge.domain.models import Period, TermSheet
from yieldforge.errors import ValidationError
from yieldforge.pricing.cashflows import build_cashflows


@dataclass(frozen=True, slots=True)
class PackedBatch:
    """Contiguous float64 arrays representing a batch of valid bonds.

    Attributes:
        n_bonds: Number of bonds in the packed batch.
        cf_amounts: 1D float64 array of future cash-flow amounts.
        cf_taus: 1D float64 array of year fractions from settlement to accrual_end.
        cf_counts: 1D int64 array of future cash-flow counts per bond.
        nonempty_indices: Indices of bonds with cf_counts > 0 (guards np.add.reduceat).
        reduceat_starts: Start offsets into cf_amounts/cf_taus for nonempty_indices.
        frequencies: 1D float64 array of coupon frequencies per bond.
        accrued: 1D float64 array of accrued interest per bond.
    """

    n_bonds: int
    cf_amounts: npt.NDArray[np.float64]
    cf_taus: npt.NDArray[np.float64]
    cf_counts: npt.NDArray[np.int64]
    nonempty_indices: npt.NDArray[np.int64]
    reduceat_starts: npt.NDArray[np.int64]
    frequencies: npt.NDArray[np.float64]
    accrued: npt.NDArray[np.float64]


def _accrued_decimal(
    term_sheet: TermSheet,
    periods: Sequence[Period],
    settlement_date: date,
) -> Decimal:
    """Compute accrued interest without importing pricing.accrued (respects import matrix)."""
    if settlement_date < term_sheet.issue_date:
        raise ValidationError("SETTLEMENT_BEFORE_ISSUE", "settlement_date before issue_date.")
    if settlement_date >= term_sheet.maturity_date:
        raise ValidationError("SETTLEMENT_AFTER_MATURITY", "settlement_date >= maturity_date.")
    if term_sheet.structure == BondStructure.ZERO:
        return Decimal("0")
    for p in periods:
        if settlement_date == p.accrual_start or settlement_date == p.accrual_end:
            return Decimal("0")
        if p.accrual_start < settlement_date < p.accrual_end:
            dcf = year_fraction(
                p.accrual_start,
                settlement_date,
                term_sheet.day_count,
                frequency=term_sheet.frequency,
                periods=periods,
            )
            return p.outstanding_before * p.coupon_rate * dcf
    raise ValidationError("SETTLEMENT_AFTER_MATURITY", "settlement_date outside schedule.")


def pack_bonds(
    items: Sequence[tuple[TermSheet, date]],
    calendar: Calendar = WEEKENDS_ONLY,
) -> PackedBatch:
    """Build schedules and pack cash flows into contiguous float64 arrays.

    Args:
        items: Sequence of (TermSheet, settlement_date) pairs.
        calendar: Holiday calendar for schedule generation.

    Returns:
        PackedBatch ready for vectorized NumPy evaluation.
    """
    amounts_list: list[float] = []
    taus_list: list[float] = []
    counts_list: list[int] = []
    freqs_list: list[float] = []
    accrued_list: list[float] = []
    nonempty_idx: list[int] = []
    reduceat_starts: list[int] = []

    offset = 0
    for idx, (ts, settle) in enumerate(items):
        periods = build_schedule(ts, calendar)
        cashflows = build_cashflows(periods)
        acc = _accrued_decimal(ts, periods, settle)

        count = 0
        for cf in cashflows:
            if cf.accrual_end <= settle:
                continue
            tau = year_fraction(
                settle,
                cf.accrual_end,
                ts.day_count,
                frequency=ts.frequency,
                periods=periods,
            )
            amounts_list.append(float(cf.total))
            taus_list.append(float(tau))
            count += 1

        if count > 0:
            nonempty_idx.append(idx)
            reduceat_starts.append(offset)
        offset += count
        counts_list.append(count)
        freqs_list.append(float(int(ts.frequency)))
        accrued_list.append(float(acc))

    return PackedBatch(
        n_bonds=len(items),
        cf_amounts=np.asarray(amounts_list, dtype=np.float64),
        cf_taus=np.asarray(taus_list, dtype=np.float64),
        cf_counts=np.asarray(counts_list, dtype=np.int64),
        nonempty_indices=np.asarray(nonempty_idx, dtype=np.int64),
        reduceat_starts=np.asarray(reduceat_starts, dtype=np.int64),
        frequencies=np.asarray(freqs_list, dtype=np.float64),
        accrued=np.asarray(accrued_list, dtype=np.float64),
    )
