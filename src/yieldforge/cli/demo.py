"""End-to-end demo pipeline entrypoint (Phase 0 skeleton)."""

from __future__ import annotations

from decimal import Decimal

from yieldforge.config import load_config
from yieldforge.money import decimal_context, quantize_price


def run_demo() -> str:
    """Verify the Phase 0 environment and Decimal context.

    Returns:
        Status string 'environment OK' when checks pass.
    """
    cfg = load_config()
    with decimal_context(cfg.decimal_precision):
        check = quantize_price(Decimal("100.00000000"), dp=cfg.price_dp)
        if check != Decimal("100.00000000"):
            raise RuntimeError("Decimal context sanity check failed.")
    return "environment OK"
