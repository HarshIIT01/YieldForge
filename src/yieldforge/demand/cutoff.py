"""Uniform-price auction cut-off, pro-rata allotment, and sensitivity (ADR-013)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.demand.bookbuild import PricedBid, build_demand_curve
from yieldforge.demand.elasticity import ElasticityFit
from yieldforge.domain.models import TermSheet
from yieldforge.errors import DemandError, ValidationError
from yieldforge.money import decimal_context
from yieldforge.pricing.reference import price_bond


@dataclass(frozen=True, slots=True)
class CutoffResult:
    """Uniform-price auction cut-off and allotment summary (ADR-013)."""

    cutoff_yield: Decimal
    cutoff_price: Decimal
    oversubscription: Decimal
    wa_allotment_yield: Decimal
    proceeds: Decimal
    allotted: Decimal
    insufficient_demand: bool


@dataclass(frozen=True, slots=True)
class DemandSensitivity:
    """Empirical and model-implied demand sensitivity to +1 bp yield move (ADR-013)."""

    delta_demand_per_bp: Decimal
    delta_demand_per_bp_model: Decimal | None


def compute_cutoff(
    priced_bids: Sequence[PricedBid],
    target_size: Decimal,
) -> CutoffResult:
    """Compute uniform-price cut-off yield/price and pro-rata allotment (ADR-013).

    Args:
        priced_bids: Non-empty sequence of PricedBid.
        target_size: Target issue size (> 0).

    Returns:
        CutoffResult with cut-off yield/price, oversubscription, proceeds, and flag.
    """
    if not priced_bids:
        raise DemandError(code="EMPTY_BOOK", message="Bid book is empty.")
    if target_size <= Decimal("0"):
        raise ValidationError(code="INVALID_TARGET_SIZE", message="target_size must be > 0.")

    with decimal_context():
        # Sort by bid_yield ascending (highest price first)
        sorted_bids = sorted(priced_bids, key=lambda b: b.bid_yield)
        total_demand = sum((b.quantity for b in sorted_bids), Decimal("0"))
        oversubscription = total_demand / target_size

        if total_demand < target_size:
            cutoff_bid = sorted_bids[-1]
            wa_yield = (
                sum((b.quantity * b.bid_yield for b in sorted_bids), Decimal("0")) / total_demand
            )
            proceeds = total_demand * cutoff_bid.price / Decimal("100")
            return CutoffResult(
                cutoff_yield=cutoff_bid.bid_yield,
                cutoff_price=cutoff_bid.price,
                oversubscription=oversubscription,
                wa_allotment_yield=wa_yield,
                proceeds=proceeds,
                allotted=total_demand,
                insufficient_demand=True,
            )

        # Group by distinct bid_yield ascending to find cut-off level
        distinct_yields = sorted({b.bid_yield for b in sorted_bids})
        cum_qty = Decimal("0")
        cutoff_yield = distinct_yields[-1]
        cutoff_price = sorted_bids[-1].price

        for y in distinct_yields:
            level_bids = [b for b in sorted_bids if b.bid_yield == y]
            level_qty = sum((b.quantity for b in level_bids), Decimal("0"))
            if cum_qty + level_qty >= target_size:
                cutoff_yield = y
                cutoff_price = level_bids[0].price
                break
            cum_qty += level_qty

        below_qty = Decimal("0")
        yield_qty_sum = Decimal("0")
        at_cutoff_bids: list[PricedBid] = []
        for b in sorted_bids:
            if b.bid_yield < cutoff_yield:
                below_qty += b.quantity
                yield_qty_sum += b.quantity * b.bid_yield
            elif b.bid_yield == cutoff_yield:
                at_cutoff_bids.append(b)

        remaining = target_size - below_qty
        at_cutoff_total = sum((b.quantity for b in at_cutoff_bids), Decimal("0"))
        pro_rata = remaining / at_cutoff_total if at_cutoff_total > Decimal("0") else Decimal("0")
        allotted_at_cutoff = sum((b.quantity * pro_rata for b in at_cutoff_bids), Decimal("0"))
        total_allotted = below_qty + allotted_at_cutoff
        yield_qty_sum += allotted_at_cutoff * cutoff_yield

        wa_yield = yield_qty_sum / total_allotted
        proceeds = total_allotted * cutoff_price / Decimal("100")

        return CutoffResult(
            cutoff_yield=cutoff_yield,
            cutoff_price=cutoff_price,
            oversubscription=oversubscription,
            wa_allotment_yield=wa_yield,
            proceeds=proceeds,
            allotted=total_allotted,
            insufficient_demand=False,
        )


def compute_demand_sensitivity(
    term_sheet: TermSheet,
    settlement_date: date,
    priced_bids: Sequence[PricedBid],
    cutoff: CutoffResult,
    fit: ElasticityFit,
    calendar: Calendar = WEEKENDS_ONLY,
) -> DemandSensitivity:
    """Compute empirical and model-implied demand sensitivity per +1 bp yield move (ADR-013)."""
    with decimal_context():
        y_up = cutoff.cutoff_yield + Decimal("0.0001")
        p_up = price_bond(term_sheet, settlement_date, y_up, calendar=calendar).clean_price
        p_0 = cutoff.cutoff_price

        curve = build_demand_curve(priced_bids)

        def demand_at(price_val: Decimal) -> Decimal:
            for pt in curve:
                if pt.price >= price_val:
                    return pt.cumulative_quantity
            return Decimal("0")

        d_0 = demand_at(p_0)
        d_up = demand_at(p_up)
        empirical_delta = d_up - d_0

        model_delta: Decimal | None = None
        if fit.epsilon is not None and fit.epsilon > Decimal("0") and p_0 > Decimal("0"):
            dp = p_up - p_0
            model_delta = -fit.epsilon * (d_0 / p_0) * dp

        return DemandSensitivity(
            delta_demand_per_bp=empirical_delta,
            delta_demand_per_bp_model=model_delta,
        )
