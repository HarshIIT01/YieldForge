"""Log-log OLS constant-elasticity estimation and arc elasticity (AI_DESIGN §2, ADR-014)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

import numpy as np

from yieldforge.demand.bookbuild import DemandPoint


@dataclass(frozen=True, slots=True)
class ElasticityFit:
    """Constant-elasticity OLS fit ln D(P) = a - epsilon * ln P.

    Attributes:
        epsilon: Positive price elasticity magnitude (None if DEGENERATE_FIT).
        std_err: Analytic OLS standard error of epsilon (None if DEGENERATE_FIT).
        r_squared: Coefficient of determination R^2 (None if DEGENERATE_FIT).
        n_points: Number of distinct positive-demand price points.
        fit_warning: None, 'DEGENERATE_FIT', or 'LOW_R_SQUARED'.
    """

    epsilon: Decimal | None
    std_err: Decimal | None
    r_squared: Decimal | None
    n_points: int
    fit_warning: str | None


@dataclass(frozen=True, slots=True)
class ArcElasticityRow:
    """Model-free arc elasticity between two adjacent demand-curve points."""

    price_from: Decimal
    price_to: Decimal
    arc_elasticity: Decimal


def fit_elasticity(
    demand_curve: Sequence[DemandPoint],
    r2_warning_threshold: float = 0.8,
) -> ElasticityFit:
    """Estimate constant price elasticity of demand via OLS on log-log demand curve.

    Per ADR-014, returns DEGENERATE_FIT (not an error) if n_points < 3,
    relative price range < 1e-6, or estimated epsilon <= 0.
    """
    valid_pts = [
        pt
        for pt in demand_curve
        if pt.price > Decimal("0") and pt.cumulative_quantity > Decimal("0")
    ]
    n_pts = len(valid_pts)
    if n_pts < 3:
        return ElasticityFit(None, None, None, n_pts, "DEGENERATE_FIT")

    prices = np.asarray([float(pt.price) for pt in valid_pts], dtype=np.float64)
    demands = np.asarray([float(pt.cumulative_quantity) for pt in valid_pts], dtype=np.float64)

    p_min = float(np.min(prices))
    p_max = float(np.max(prices))
    if p_min <= 0.0 or (p_max - p_min) / p_min < 1e-6:
        return ElasticityFit(None, None, None, n_pts, "DEGENERATE_FIT")

    x = np.log(prices)
    y = np.log(demands)
    design = np.column_stack([np.ones_like(x), -x])
    coeffs, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
    eps_hat = float(coeffs[1])

    if not np.isfinite(eps_hat) or eps_hat <= 0.0:
        return ElasticityFit(None, None, None, n_pts, "DEGENERATE_FIT")

    y_pred = design @ coeffs
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0.0 else 1.0

    # Analytic OLS standard error of slope
    x_centered = x - np.mean(x)
    sxx = float(np.sum(x_centered**2))
    dof = max(1, n_pts - 2)
    s2 = ss_res / dof
    se = float(np.sqrt(s2 / sxx)) if sxx > 0.0 else 0.0

    warning = "LOW_R_SQUARED" if r2 < r2_warning_threshold else None
    return ElasticityFit(
        epsilon=Decimal(f"{eps_hat:.12g}"),
        std_err=Decimal(f"{se:.12g}"),
        r_squared=Decimal(f"{r2:.12g}"),
        n_points=n_pts,
        fit_warning=warning,
    )


def compute_arc_elasticity(demand_curve: Sequence[DemandPoint]) -> tuple[ArcElasticityRow, ...]:
    """Compute model-free midpoint arc elasticities between adjacent price levels."""
    rows: list[ArcElasticityRow] = []
    for i in range(len(demand_curve) - 1):
        p1, d1 = float(demand_curve[i].price), float(demand_curve[i].cumulative_quantity)
        p2, d2 = float(demand_curve[i + 1].price), float(demand_curve[i + 1].cumulative_quantity)
        dp = p2 - p1
        dd = d2 - d1
        if dp == 0.0 or (d1 + d2) == 0.0 or (p1 + p2) == 0.0:
            continue
        arc = -(dd / ((d1 + d2) * 0.5)) / (dp / ((p1 + p2) * 0.5))
        rows.append(
            ArcElasticityRow(
                price_from=demand_curve[i].price,
                price_to=demand_curve[i + 1].price,
                arc_elasticity=Decimal(f"{arc:.12g}"),
            )
        )
    return tuple(rows)
