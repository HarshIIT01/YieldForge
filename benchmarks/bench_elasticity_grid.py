"""Elasticity calibration grid: eps in {0.5,1,2,5,10} x N in {50,500,5000}."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
from typing import Any

import numpy as np

from yieldforge.demand.bookbuild import PricedBid, build_demand_curve
from yieldforge.demand.bootstrap import bootstrap_elasticity_ci
from yieldforge.demand.elasticity import fit_elasticity


def _pareto_bids(true_eps: float, n_bids: int, seed: int) -> list[PricedBid]:
    rng = np.random.Generator(np.random.PCG64(seed))
    u = 1.0 - rng.random(size=n_bids)
    prices = 90.0 * np.power(u, -1.0 / true_eps)
    return [
        PricedBid(
            bid_yield=Decimal("0.05"),
            price=Decimal(f"{float(p):.8f}"),
            quantity=Decimal("1000"),
        )
        for p in prices
    ]


def run_grid(
    out_path: Path = Path("benchmarks/results/elasticity_grid.json"),
) -> list[dict[str, Any]]:
    """Run seeded calibration grid and record bias, RMSE, and 95% CI coverage."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    epsilons = [0.5, 1.0, 2.0, 5.0, 10.0]
    sizes = [(50, 50, 200), (500, 40, 150), (5000, 15, 100)]
    results: list[dict[str, Any]] = []

    for eps in epsilons:
        for n_bids, n_trials, n_boot in sizes:
            ests: list[float] = []
            covered = 0
            for t in range(n_trials):
                seed = int(eps * 10000) + n_bids * 10 + t
                bids = _pareto_bids(eps, n_bids, seed)
                fit = fit_elasticity(build_demand_curve(bids))
                if fit.epsilon is None:
                    continue
                est = float(fit.epsilon)
                ests.append(est)
                ci = bootstrap_elasticity_ci(bids, seed=seed + 99999, n_bootstrap=n_boot)
                if (
                    ci.ci_low is not None
                    and ci.ci_high is not None
                    and float(ci.ci_low) <= eps <= float(ci.ci_high)
                ):
                    covered += 1

            arr = np.asarray(ests, dtype=np.float64)
            bias = float(np.mean(arr) - eps) if len(arr) else float("nan")
            rmse = float(np.sqrt(np.mean((arr - eps) ** 2))) if len(arr) else float("nan")
            cov = covered / n_trials
            results.append(
                {
                    "true_epsilon": eps,
                    "n_bids": n_bids,
                    "n_trials": n_trials,
                    "n_bootstrap": n_boot,
                    "bias": round(bias, 4),
                    "rmse": round(rmse, 4),
                    "ci95_coverage": round(cov, 3),
                }
            )

    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    rows = run_grid()
    print(json.dumps(rows, indent=2))
