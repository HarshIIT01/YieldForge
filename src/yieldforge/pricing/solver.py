"""Deterministic Brent root-finder in Decimal arithmetic (ADR-006)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from yieldforge.errors import SolverError
from yieldforge.money import decimal_context


@dataclass(frozen=True, slots=True)
class BrentResult:
    """Result from Brent's bracketed root-finding algorithm.

    Attributes:
        root: Solved root Decimal.
        iterations: Number of Brent iterations executed.
        residual: Function value f(root) at termination.
    """

    root: Decimal
    iterations: int
    residual: Decimal


def find_bracket(
    fn: Callable[[Decimal], Decimal],
    lower_bound: Decimal,
    candidates: tuple[tuple[Decimal, Decimal], ...] | None = None,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Find a sign-changing bracket [a, b] strictly above lower_bound.

    Args:
        fn: Monotone continuous objective function.
        lower_bound: Strict lower domain bound (e.g. -frequency for yield).
        candidates: Optional sequence of (a, b) trial pairs.

    Returns:
        Tuple (a, b, fa, fb) where fa * fb <= 0.

    Raises:
        SolverError: SOLVER_NO_BRACKET if no sign-changing bracket is found.
    """
    with decimal_context():
        if candidates is None:
            eps = Decimal("1e-6")
            trials = [
                (max(lower_bound + eps, Decimal("-0.2")), Decimal("0.2")),
                (max(lower_bound + eps, Decimal("-0.5")), Decimal("0.5")),
                (max(lower_bound + eps, Decimal("-0.9")), Decimal("2.0")),
                (max(lower_bound + eps, lower_bound * Decimal("0.99")), Decimal("10.0")),
                (
                    max(lower_bound + Decimal("1e-9"), lower_bound * Decimal("0.999999")),
                    Decimal("100.0"),
                ),
                (
                    max(lower_bound + Decimal("1e-12"), lower_bound * Decimal("0.999999999")),
                    Decimal("1000.0"),
                ),
            ]
        else:
            trials = list(candidates)

        for a, b in trials:
            if a <= lower_bound or a >= b:
                continue
            fa = fn(a)
            fb = fn(b)
            if fa == Decimal("0"):
                return a, a, fa, fa
            if fb == Decimal("0"):
                return b, b, fb, fb
            if fa * fb < Decimal("0"):
                return a, b, fa, fb

    raise SolverError(
        code="SOLVER_NO_BRACKET",
        message="Unable to bracket a root within domain bounds.",
    )


def _brent_step(
    a: Decimal,
    b: Decimal,
    c: Decimal,
    fa: Decimal,
    fb: Decimal,
    fc: Decimal,
    d: Decimal,
    e: Decimal,
    m: Decimal,
    tol1: Decimal,
) -> tuple[Decimal, Decimal]:
    """Compute next Brent step (d, e) using inverse quadratic/secant or bisection."""
    if abs(e) < tol1 or abs(fa) <= abs(fb):
        return m, m
    s = fb / fa
    if a == c:
        p = Decimal("2") * m * s
        q = Decimal("1") - s
    else:
        q_val = fa / fc
        r = fb / fc
        p = s * (Decimal("2") * m * q_val * (q_val - r) - (b - a) * (r - Decimal("1")))
        q = (q_val - Decimal("1")) * (r - Decimal("1")) * (s - Decimal("1"))
    if p > Decimal("0"):
        q = -q
    p = abs(p)
    cond1 = Decimal("2") * p < Decimal("3") * m * q - abs(tol1 * q)
    cond2 = p < abs(e * q / Decimal("2"))
    if cond1 and cond2:
        return p / q, d
    return m, m


def solve_brent(
    fn: Callable[[Decimal], Decimal],
    a: Decimal,
    b: Decimal,
    fa: Decimal,
    fb: Decimal,
    tol: Decimal = Decimal("1e-12"),
    max_iter: int = 200,
) -> BrentResult:
    """Solve fn(x) = 0 on [a, b] using Brent's method in Decimal arithmetic.

    Args:
        fn: Continuous function with fa * fb <= 0.
        a: Left bracket endpoint.
        b: Right bracket endpoint.
        fa: fn(a).
        fb: fn(b).
        tol: Absolute residual and bracket tolerance.
        max_iter: Maximum iteration count.

    Returns:
        BrentResult with root, iterations, and residual.

    Raises:
        SolverError: SOLVER_NO_BRACKET if fa * fb > 0, or SOLVER_NO_CONVERGENCE.
    """
    with decimal_context():
        if fa == Decimal("0"):
            return BrentResult(root=a, iterations=0, residual=fa)
        if fb == Decimal("0"):
            return BrentResult(root=b, iterations=0, residual=fb)
        if fa * fb > Decimal("0"):
            raise SolverError(
                code="SOLVER_NO_BRACKET",
                message="Initial bracket endpoints do not have opposite signs.",
            )

        if abs(fa) < abs(fb):
            a, b, fa, fb = b, a, fb, fa

        c, fc = a, fa
        d = e = b - a
        x_tol = Decimal("1e-24")

        for iteration in range(1, max_iter + 1):
            if fb == Decimal("0") or abs(fb) <= tol:
                return BrentResult(root=b, iterations=iteration - 1, residual=fb)
            if abs(fc) < abs(fb):
                a, b, c = b, c, b
                fa, fb, fc = fb, fc, fb

            tol1 = x_tol * abs(b) + x_tol
            m = (c - b) / Decimal("2")
            if abs(m) <= tol1:
                return BrentResult(root=b, iterations=iteration - 1, residual=fb)

            d, e = _brent_step(a, b, c, fa, fb, fc, d, e, m, tol1)
            a, fa = b, fb
            b = b + d if abs(d) > tol1 else (b + tol1 if m > Decimal("0") else b - tol1)
            fb = fn(b)

            if (fb > Decimal("0")) == (fc > Decimal("0")):
                c, fc = a, fa
                d = e = b - a

    raise SolverError(
        code="SOLVER_NO_CONVERGENCE",
        message=f"Brent solver failed to converge within {max_iter} iterations.",
    )
