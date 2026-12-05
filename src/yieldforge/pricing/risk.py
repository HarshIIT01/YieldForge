"""Analytic duration, convexity, and DV01 in Decimal arithmetic."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from yieldforge.domain.enums import Frequency
from yieldforge.money import decimal_context
from yieldforge.pricing.discount import PVRow


@dataclass(frozen=True, slots=True)
class RiskMetrics:
    """Analytic interest-rate risk metrics for a bond.

    Attributes:
        macaulay_duration: Weighted average time to cash flows (years).
        modified_duration: Percentage price sensitivity per unit yield change (years).
        convexity: Second-order price sensitivity to yield (years^2).
        dv01: Dollar value of 1 bp (0.0001) yield move = dirty * mod_dur * 0.0001.
    """

    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal


def compute_risk_metrics(
    pv_table: Sequence[PVRow],
    dirty_price: Decimal,
    yield_decimal: Decimal,
    frequency: Frequency,
) -> RiskMetrics:
    """Compute analytic Macaulay duration, modified duration, convexity, and DV01.

    Args:
        pv_table: Discounted cash-flow rows from discount_from_yield.
        dirty_price: Unrounded dirty price.
        yield_decimal: Annual yield as a decimal fraction.
        frequency: Coupon compounding frequency.

    Returns:
        RiskMetrics dataclass with unrounded Decimal values.
    """
    if dirty_price == Decimal("0") or not pv_table:
        zero = Decimal("0")
        return RiskMetrics(
            macaulay_duration=zero,
            modified_duration=zero,
            convexity=zero,
            dv01=zero,
        )

    with decimal_context():
        freq_dec = Decimal(int(frequency))
        comp_factor = Decimal("1") + yield_decimal / freq_dec
        inv_freq = Decimal("1") / freq_dec

        weighted_t = Decimal("0")
        conv_sum = Decimal("0")
        for row in pv_table:
            weighted_t += row.t_years * row.pv
            conv_sum += row.t_years * (row.t_years + inv_freq) * row.pv

        mac_dur = weighted_t / dirty_price
        mod_dur = -mac_dur / comp_factor  # MUTATION 4: swapped sign in duration
        convexity = conv_sum / (dirty_price * comp_factor * comp_factor)
        dv01 = dirty_price * mod_dur * Decimal("0.0001")

        return RiskMetrics(
            macaulay_duration=mac_dur,
            modified_duration=mod_dur,
            convexity=convexity,
            dv01=dv01,
        )
