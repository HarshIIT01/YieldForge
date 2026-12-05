"""Bid-book ingestion and cumulative demand curve construction (ADR-013)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.domain.models import TermSheet
from yieldforge.errors import DemandError, ValidationError
from yieldforge.money import decimal_context
from yieldforge.pricing.reference import price_bond


@dataclass(frozen=True, slots=True)
class Bid:
    """Single investor bid in a primary-issuance book.

    Attributes:
        bid_yield: Maximum yield (minimum price) investor accepts (decimal fraction).
        quantity: Bid quantity in face-value currency units (> 0).
    """

    bid_yield: Decimal
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class PricedBid:
    """Bid converted to clean price via the reference pricing engine."""

    bid_yield: Decimal
    price: Decimal
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class DemandPoint:
    """Point on the cumulative demand curve D(P) = sum(q_i * 1[P_i >= P])."""

    price: Decimal
    yield_decimal: Decimal
    cumulative_quantity: Decimal


def price_bids(
    term_sheet: TermSheet,
    settlement_date: date,
    bids: Sequence[Bid],
    calendar: Calendar = WEEKENDS_ONLY,
) -> tuple[PricedBid, ...]:
    """Validate bids and convert each bid_yield to clean price via reference engine.

    Args:
        term_sheet: Bond term sheet.
        settlement_date: Settlement date.
        bids: Non-empty sequence of Bid objects.
        calendar: Holiday calendar.

    Returns:
        Tuple of PricedBid sorted by price ascending (yield descending).

    Raises:
        DemandError: EMPTY_BOOK if bids is empty.
        ValidationError: If any bid has quantity <= 0 or yield <= -frequency.
    """
    if not bids:
        raise DemandError(code="EMPTY_BOOK", message="Bid book must contain at least one bid.")

    min_y = -Decimal(int(term_sheet.frequency))
    priced: list[PricedBid] = []
    with decimal_context():
        for idx, bid in enumerate(bids):
            if bid.quantity <= Decimal("0"):
                raise ValidationError(
                    code="INVALID_BID",
                    message=f"Bid {idx} quantity must be > 0, got {bid.quantity}.",
                )
            if bid.bid_yield <= min_y:
                raise ValidationError(
                    code="YIELD_OUT_OF_BOUNDS",
                    message=f"Bid {idx} yield ({bid.bid_yield}) must be > {min_y}.",
                )
            clean_p = price_bond(
                term_sheet, settlement_date, bid.bid_yield, calendar=calendar
            ).clean_price
            priced.append(PricedBid(bid_yield=bid.bid_yield, price=clean_p, quantity=bid.quantity))

    priced.sort(key=lambda b: b.price)
    return tuple(priced)


def build_demand_curve(priced_bids: Sequence[PricedBid]) -> tuple[DemandPoint, ...]:
    """Construct cumulative demand curve D(P) sorted by price ascending.

    Args:
        priced_bids: Non-empty sequence of PricedBid.

    Returns:
        Tuple of DemandPoint with distinct prices and non-increasing cumulative_quantity.
    """
    if not priced_bids:
        raise DemandError(code="EMPTY_BOOK", message="Cannot build demand curve from empty book.")

    qty_by_price: dict[Decimal, tuple[Decimal, Decimal]] = defaultdict(
        lambda: (Decimal("0"), Decimal("0"))
    )
    for b in priced_bids:
        prev_q, _ = qty_by_price[b.price]
        qty_by_price[b.price] = (prev_q + b.quantity, b.bid_yield)

    sorted_prices = sorted(qty_by_price.keys())
    total = sum((qty_by_price[p][0] for p in sorted_prices), Decimal("0"))
    running = total
    points: list[DemandPoint] = []
    for p in sorted_prices:
        qty_at_p, y_at_p = qty_by_price[p]
        points.append(DemandPoint(price=p, yield_decimal=y_at_p, cumulative_quantity=running))
        running -= qty_at_p

    return tuple(points)
