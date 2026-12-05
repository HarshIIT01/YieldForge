"""Seeded nonparametric bootstrap confidence intervals over bid books."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

import numpy as np

from yieldforge.demand.bookbuild import PricedBid, build_demand_curve
from yieldforge.demand.elasticity import fit_elasticity


@dataclass(frozen=True, slots=True)
class BootstrapCI:
    """Bootstrap confidence interval for price elasticity of demand."""

    ci_low: Decimal | None
    ci_high: Decimal | None
    n_valid: int


def bootstrap_elasticity_ci(
    priced_bids: Sequence[PricedBid],
    seed: int = 42,
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
) -> BootstrapCI:
    """Compute percentile bootstrap CI by resampling bids with replacement (PCG64).

    Args:
        priced_bids: Sequence of PricedBid.
        seed: Explicit PRNG seed for reproducibility.
        n_bootstrap: Number of bootstrap resamples.
        confidence: Confidence level in (0, 1), default 0.95.

    Returns:
        BootstrapCI with (ci_low, ci_high) or (None, None) if degenerate.
    """
    n_bids = len(priced_bids)
    if n_bids < 3:
        return BootstrapCI(None, None, 0)

    rng = np.random.Generator(np.random.PCG64(seed))
    estimates: list[float] = []

    for _ in range(n_bootstrap):
        indices = rng.integers(0, n_bids, size=n_bids)
        sample = [priced_bids[int(i)] for i in indices]
        curve = build_demand_curve(sample)
        fit = fit_elasticity(curve)
        if fit.epsilon is not None:
            estimates.append(float(fit.epsilon))

    if len(estimates) < max(10, n_bootstrap // 10):
        return BootstrapCI(None, None, len(estimates))

    alpha = 1.0 - confidence
    lo = float(np.percentile(estimates, 100.0 * (alpha / 2.0)))
    hi = float(np.percentile(estimates, 100.0 * (1.0 - alpha / 2.0)))
    return BootstrapCI(
        ci_low=Decimal(f"{lo:.12g}"),
        ci_high=Decimal(f"{hi:.12g}"),
        n_valid=len(estimates),
    )
