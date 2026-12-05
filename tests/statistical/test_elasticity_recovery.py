"""Statistical elasticity recovery, CI calibration (C-13), and cut-off tests (C-14)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from yieldforge.demand.bookbuild import Bid, PricedBid, build_demand_curve, price_bids
from yieldforge.demand.bootstrap import bootstrap_elasticity_ci
from yieldforge.demand.cutoff import compute_cutoff, compute_demand_sensitivity
from yieldforge.demand.elasticity import compute_arc_elasticity, fit_elasticity
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.errors import DemandError


def _sample_sheet() -> TermSheet:
    return TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_365F,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2027, 1, 15),
    )


def _synthetic_pareto_priced_bids(
    true_epsilon: float,
    n_bids: int,
    seed: int,
    p_min: float = 90.0,
) -> list[PricedBid]:
    """Generate synthetic PricedBids with Pareto reservation prices => D(P) ~ P^(-epsilon)."""
    rng = np.random.Generator(np.random.PCG64(seed))
    u = 1.0 - rng.random(size=n_bids)
    prices = p_min * np.power(u, -1.0 / true_epsilon)
    # Approximate yield for synthetic PricedBid; ordering and log-log slope depend on price.
    return [
        PricedBid(
            bid_yield=Decimal(f"{max(-0.5, 0.06 - (float(p) - 100.0) / 300.0):.8f}"),
            price=Decimal(f"{float(p):.8f}"),
            quantity=Decimal("1000"),
        )
        for p in prices
    ]


def test_elasticity_parameter_recovery_and_ci_coverage() -> None:
    """C-13: On 200 seeded Pareto books (eps=2.0, N=150), report bias & 95% CI coverage."""
    true_eps = 2.0
    n_trials = 200
    covered = 0
    estimates: list[float] = []

    for trial in range(n_trials):
        bids = _synthetic_pareto_priced_bids(true_eps, n_bids=150, seed=1000 + trial)
        curve = build_demand_curve(bids)
        fit = fit_elasticity(curve)
        assert fit.epsilon is not None
        estimates.append(float(fit.epsilon))
        ci = bootstrap_elasticity_ci(bids, seed=2000 + trial, n_bootstrap=200, confidence=0.95)
        if (
            ci.ci_low is not None
            and ci.ci_high is not None
            and (float(ci.ci_low) <= true_eps <= float(ci.ci_high))
        ):
            covered += 1

    coverage = covered / n_trials
    mean_est = float(np.mean(estimates))
    print(f"ELASTICITY_C13 mean_est={mean_est:.4f} coverage={coverage:.3f}")
    assert abs(mean_est - true_eps) < 0.25
    assert 0.85 <= coverage <= 0.99


def test_cutoff_invariants_pro_rata_and_insufficient_demand() -> None:
    """C-14 & ADR-013: pro-rata allotment, uniform proceeds, insufficient demand flag."""
    ts = _sample_sheet()
    settle = date(2025, 1, 15)
    bids = [
        Bid(Decimal("0.050"), Decimal("1000")),
        Bid(Decimal("0.055"), Decimal("1000")),
        Bid(Decimal("0.055"), Decimal("1000")),
        Bid(Decimal("0.060"), Decimal("1000")),
    ]
    priced = price_bids(ts, settle, bids)
    curve = build_demand_curve(priced)
    fit = fit_elasticity(curve)
    arc = compute_arc_elasticity(curve)
    assert len(arc) >= 1

    # Target = 2000 falls across the two 0.055 bids (1000 below + 1000 of 2000 at 0.055)
    c_mid = compute_cutoff(priced, Decimal("2000"))
    assert c_mid.insufficient_demand is False
    assert c_mid.cutoff_yield == Decimal("0.055")
    assert c_mid.allotted == Decimal("2000")
    assert c_mid.oversubscription == Decimal("2")
    assert abs(c_mid.proceeds - c_mid.allotted * c_mid.cutoff_price / Decimal("100")) <= Decimal(
        "1e-20"
    )

    # Monotonic in target_size
    c_hi = compute_cutoff(priced, Decimal("3500"))
    assert c_hi.cutoff_yield >= c_mid.cutoff_yield
    assert c_hi.allotted == Decimal("3500")

    # Insufficient demand: target = 5000 > 4000 total
    c_insuff = compute_cutoff(priced, Decimal("5000"))
    assert c_insuff.insufficient_demand is True
    assert c_insuff.allotted == Decimal("4000")
    assert c_insuff.cutoff_yield == Decimal("0.060")

    sens = compute_demand_sensitivity(ts, settle, priced, c_mid, fit)
    assert sens.delta_demand_per_bp >= Decimal("0")


def test_degenerate_fit_and_empty_book() -> None:
    """ADR-014: < 3 distinct price points gives DEGENERATE_FIT (not error); empty raises."""
    ts = _sample_sheet()
    settle = date(2025, 1, 15)
    with pytest.raises(DemandError) as e_empty:
        price_bids(ts, settle, [])
    assert e_empty.value.code == "EMPTY_BOOK"

    two_pts = price_bids(
        ts,
        settle,
        [Bid(Decimal("0.05"), Decimal("100")), Bid(Decimal("0.06"), Decimal("100"))],
    )
    fit = fit_elasticity(build_demand_curve(two_pts))
    assert fit.epsilon is None
    assert fit.fit_warning == "DEGENERATE_FIT"
