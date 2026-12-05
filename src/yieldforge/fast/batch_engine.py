"""Vectorized NumPy float64 batch pricing and safeguarded yield solver (ADR-015)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from yieldforge.fast.packing import PackedBatch


@dataclass(frozen=True, slots=True)
class FastBatchOutputs:
    """Vectorized float64 pricing outputs for a PackedBatch.

    Attributes:
        clean_price: 1D float64 array of clean prices.
        dirty_price: 1D float64 array of dirty prices.
        accrued_interest: 1D float64 array of accrued interest.
        macaulay_duration: 1D float64 array of Macaulay durations.
        modified_duration: 1D float64 array of modified durations.
        convexity: 1D float64 array of convexities.
        dv01: 1D float64 array of DV01 values.
    """

    clean_price: npt.NDArray[np.float64]
    dirty_price: npt.NDArray[np.float64]
    accrued_interest: npt.NDArray[np.float64]
    macaulay_duration: npt.NDArray[np.float64]
    modified_duration: npt.NDArray[np.float64]
    convexity: npt.NDArray[np.float64]
    dv01: npt.NDArray[np.float64]


def _reduce_per_bond(
    packed: PackedBatch,
    cf_values: npt.NDArray[np.float64],
) -> npt.NDArray[np.float64]:
    """Sum cf_values per bond using np.add.reduceat, guarding zero-length segments."""
    out = np.zeros(packed.n_bonds, dtype=np.float64)
    if packed.nonempty_indices.size == 0:
        return out
    reduced = np.add.reduceat(cf_values, packed.reduceat_starts)
    out[packed.nonempty_indices] = reduced
    return out


def price_batch_yield(
    packed: PackedBatch,
    yields: npt.NDArray[np.float64],
) -> FastBatchOutputs:
    """Compute vectorized clean/dirty prices and risk metrics from yields.

    Args:
        packed: Contiguous PackedBatch of schedules.
        yields: 1D float64 array of annual yields (> -frequency).

    Returns:
        FastBatchOutputs with float64 arrays of length packed.n_bonds.
    """
    n = packed.n_bonds
    if n == 0:
        empty = np.zeros(0, dtype=np.float64)
        return FastBatchOutputs(empty, empty, empty, empty, empty, empty, empty)

    nonempty_counts = packed.cf_counts[packed.nonempty_indices]
    cf_freq = np.repeat(packed.frequencies[packed.nonempty_indices], nonempty_counts)
    cf_yield = np.repeat(yields[packed.nonempty_indices], nonempty_counts)

    if packed.cf_amounts.size > 0:
        base = 1.0 + cf_yield / cf_freq
        df = np.power(base, -(cf_freq * packed.cf_taus))
        pv = packed.cf_amounts * df
        t_pv = packed.cf_taus * pv
        conv_term = packed.cf_taus * (packed.cf_taus + 1.0 / cf_freq) * pv

        dirty = _reduce_per_bond(packed, pv)
        weighted_t = _reduce_per_bond(packed, t_pv)
        conv_sum = _reduce_per_bond(packed, conv_term)
    else:
        dirty = np.zeros(n, dtype=np.float64)
        weighted_t = np.zeros(n, dtype=np.float64)
        conv_sum = np.zeros(n, dtype=np.float64)

    clean = dirty - packed.accrued
    comp_factor = 1.0 + yields / packed.frequencies

    mac_dur = np.zeros(n, dtype=np.float64)
    mod_dur = np.zeros(n, dtype=np.float64)
    convexity = np.zeros(n, dtype=np.float64)
    nonzero = dirty != 0.0
    mac_dur[nonzero] = weighted_t[nonzero] / dirty[nonzero]
    mod_dur[nonzero] = mac_dur[nonzero] / comp_factor[nonzero]
    convexity[nonzero] = conv_sum[nonzero] / (
        dirty[nonzero] * comp_factor[nonzero] * comp_factor[nonzero]
    )
    dv01 = dirty * mod_dur * 0.0001

    return FastBatchOutputs(
        clean_price=clean,
        dirty_price=dirty,
        accrued_interest=packed.accrued.copy(),
        macaulay_duration=mac_dur,
        modified_duration=mod_dur,
        convexity=convexity,
        dv01=dv01,
    )


def solve_yield_batch(
    packed: PackedBatch,
    target_clean_prices: npt.NDArray[np.float64],
    tol: float = 1e-11,
    max_iter: int = 80,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.bool_]]:
    """Solve clean_price -> yield via vectorized safeguarded bisection+Newton (ADR-015).

    Every row is verified by re-pricing after convergence; rows with |residual| > tol
    or unbracketed/non-finite results are marked in needs_fallback for reference Brent.

    Args:
        packed: PackedBatch of bonds.
        target_clean_prices: 1D float64 array of target clean prices.
        tol: Residual price tolerance for fast verification.
        max_iter: Maximum safeguarded iterations.

    Returns:
        Tuple (solved_yields, needs_fallback_mask).
    """
    n = packed.n_bonds
    if n == 0:
        return np.zeros(0, dtype=np.float64), np.zeros(0, dtype=np.bool_)

    lo = np.maximum(-packed.frequencies * 0.99, -0.95)
    hi = np.full(n, 2.0, dtype=np.float64)

    # Expand brackets for extreme prices
    for _ in range(4):
        f_lo = price_batch_yield(packed, lo).clean_price - target_clean_prices
        need_lo = f_lo < 0.0
        if np.any(need_lo):
            lo[need_lo] = 0.5 * (-packed.frequencies[need_lo] + lo[need_lo])
        f_hi = price_batch_yield(packed, hi).clean_price - target_clean_prices
        need_hi = f_hi > 0.0
        if np.any(need_hi):
            hi[need_hi] *= 4.0

    f_lo = price_batch_yield(packed, lo).clean_price - target_clean_prices
    f_hi = price_batch_yield(packed, hi).clean_price - target_clean_prices
    bracketed = (f_lo >= 0.0) & (f_hi <= 0.0) & np.isfinite(f_lo) & np.isfinite(f_hi)

    y = np.where(bracketed, 0.5 * (lo + hi), 0.05)

    for _ in range(max_iter):
        res = price_batch_yield(packed, y)
        f_val = res.clean_price - target_clean_prices
        # Derivative d(clean)/dy = -dirty * modified_duration
        df_dy = -res.dirty_price * res.modified_duration

        update_lo = bracketed & (f_val > 0.0)
        lo[update_lo] = y[update_lo]
        hi[bracketed & (f_val < 0.0)] = y[bracketed & (f_val < 0.0)]

        # Safeguarded Newton step
        safe_deriv = df_dy != 0.0
        y_newton = np.where(safe_deriv, y - np.where(safe_deriv, f_val / df_dy, 0.0), y)
        in_bracket = (y_newton > lo) & (y_newton < hi)
        y_next = np.where(bracketed & in_bracket, y_newton, 0.5 * (lo + hi))

        if np.all((~bracketed) | (np.abs(f_val) <= tol)):
            y = y_next
            break
        y = y_next

    verify = price_batch_yield(packed, y)
    residuals = np.abs(verify.clean_price - target_clean_prices)
    needs_fallback = (~bracketed) | (~np.isfinite(y)) | (residuals > tol)
    return y, needs_fallback
