"""Decimal precision context management and output quantization helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import ROUND_HALF_EVEN, Context, Decimal, InvalidOperation, localcontext

from yieldforge.errors import ValidationError

DEFAULT_PRECISION = 40
MAX_INPUT_SIG_DIGITS = 40
MIN_EXPONENT = -30
MAX_EXPONENT = 30


@contextmanager
def decimal_context(precision: int = DEFAULT_PRECISION) -> Iterator[Context]:
    """Enter an isolated Decimal localcontext without mutating global state.

    Args:
        precision: Significant digits for intermediate arithmetic (>= 40).

    Yields:
        The active thread/coroutine-local Decimal Context.

    Raises:
        ValidationError: If precision is less than 40.
    """
    if precision < DEFAULT_PRECISION:
        raise ValidationError(
            code="INVALID_CONFIG",
            message=f"Decimal precision must be >= {DEFAULT_PRECISION}, got {precision}.",
        )
    with localcontext() as ctx:
        ctx.prec = precision
        ctx.rounding = ROUND_HALF_EVEN
        yield ctx


def parse_decimal(raw: str | int | Decimal, field_name: str = "value") -> Decimal:
    """Parse a finite Decimal from string, int, or Decimal (never float).

    Args:
        raw: Input value to parse. Floats are explicitly rejected.
        field_name: Field name for error reporting.

    Returns:
        Parsed finite Decimal.

    Raises:
        ValidationError: If raw is a float, non-finite, or exceeds digit/exponent bounds.
    """
    if isinstance(raw, float):
        raise ValidationError(
            code="INVALID_DECIMAL",
            message=f"Float is not permitted for Decimal field '{field_name}'.",
        )
    try:
        value = raw if isinstance(raw, Decimal) else Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(
            code="INVALID_DECIMAL",
            message=f"Invalid decimal string for '{field_name}'.",
        ) from exc

    if not value.is_finite():
        raise ValidationError(
            code="INVALID_DECIMAL",
            message=f"Non-finite decimal is not permitted for '{field_name}'.",
        )

    tup = value.as_tuple()
    if len(tup.digits) > MAX_INPUT_SIG_DIGITS:
        raise ValidationError(
            code="INVALID_DECIMAL",
            message=f"Decimal '{field_name}' exceeds {MAX_INPUT_SIG_DIGITS} significant digits.",
        )
    if isinstance(tup.exponent, int) and not (MIN_EXPONENT <= tup.exponent <= MAX_EXPONENT):
        raise ValidationError(
            code="INVALID_DECIMAL",
            message=(
                f"Decimal '{field_name}' exponent out of bounds [{MIN_EXPONENT}, {MAX_EXPONENT}]."
            ),
        )
    return value


def quantize_price(value: Decimal, dp: int = 8) -> Decimal:
    """Round a price Decimal at the output boundary using ROUND_HALF_EVEN.

    Args:
        value: Unrounded price Decimal.
        dp: Number of decimal places (default 8).

    Returns:
        Quantized Decimal with fixed trailing digits.
    """
    quantum = Decimal(10) ** -dp
    return value.quantize(quantum, rounding=ROUND_HALF_EVEN)


def quantize_rate(value: Decimal, dp: int = 12) -> Decimal:
    """Round a rate/yield/DCF Decimal at the output boundary using ROUND_HALF_EVEN.

    Args:
        value: Unrounded rate Decimal.
        dp: Number of decimal places (default 12).

    Returns:
        Quantized Decimal with fixed trailing digits.
    """
    quantum = Decimal(10) ** -dp
    return value.quantize(quantum, rounding=ROUND_HALF_EVEN)
