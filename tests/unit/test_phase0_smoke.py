"""Phase 0 smoke tests for config, money, version, and CLI demo."""

from __future__ import annotations

import decimal
from decimal import Decimal

import pytest

from yieldforge.cli.demo import run_demo
from yieldforge.config import load_config
from yieldforge.errors import ValidationError
from yieldforge.money import decimal_context, parse_decimal, quantize_price
from yieldforge.version import get_version


def test_decimal_context_isolated() -> None:
    """decimal_context sets >= 40 precision locally without mutating global context."""
    before_prec = decimal.getcontext().prec
    with decimal_context(40) as ctx:
        assert ctx.prec == 40
    assert decimal.getcontext().prec == before_prec


def test_parse_decimal_rejects_float() -> None:
    """parse_decimal rejects native float inputs."""
    with pytest.raises(ValidationError) as exc_info:
        parse_decimal(100.5, "clean_price")  # type: ignore[arg-type]
    assert exc_info.value.code == "INVALID_DECIMAL"


def test_quantize_price_half_even() -> None:
    """quantize_price formats to 8 decimal places with ROUND_HALF_EVEN."""
    assert str(quantize_price(Decimal("101.25"))) == "101.25000000"


def test_config_and_version() -> None:
    """Config loads defaults and version returns expected keys."""
    cfg = load_config()
    assert cfg.decimal_precision >= 40
    ver = get_version()
    assert "version" in ver and "commit" in ver


def test_cli_demo_phase0() -> None:
    """Demo pipeline runs end-to-end and outputs PASS summary without clamped cut-off."""
    out = run_demo()
    assert "[PASS] batch_parity" in out
    assert "[PASS] determinism_w1_eq_w2" in out
    assert "[PASS] curve_zspread_roundtrip" in out
    assert "[PASS] demand_elasticity_cutoff" in out
    assert "cutoff_yield=0.010000" not in out
