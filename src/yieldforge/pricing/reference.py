"""Authoritative Decimal reference pricing facade."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.config import EngineConfig
from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.models import TermSheet
from yieldforge.errors import ValidationError
from yieldforge.money import decimal_context
from yieldforge.pricing.cashflows import build_cashflows
from yieldforge.pricing.discount import PVRow, discount_from_yield
from yieldforge.pricing.risk import RiskMetrics, compute_risk_metrics
from yieldforge.pricing.solver import find_bracket, solve_brent


@dataclass(frozen=True, slots=True)
class PricingResult:
    """Complete auditable reference pricing output for a single bond.

    Attributes:
        clean_price: Unrounded clean price in currency units.
        dirty_price: Unrounded dirty price in currency units.
        accrued_interest: Unrounded accrued interest in currency units.
        accrual_days: Integer accrual day count from period start to settlement.
        risk: Analytic duration, convexity, and DV01 metrics.
        pv_table: Tuple of PVRow entries for every future cash flow.
    """

    clean_price: Decimal
    dirty_price: Decimal
    accrued_interest: Decimal
    accrual_days: int
    risk: RiskMetrics
    pv_table: tuple[PVRow, ...]


@dataclass(frozen=True, slots=True)
class YieldSolveResult:
    """Result of solving clean price -> yield via reference Brent solver.

    Attributes:
        yield_decimal: Solved annual yield as a decimal fraction.
        iterations: Brent solver iterations executed.
        residual: Price residual at solved yield.
        price_check: Re-computed clean price at solved yield.
    """

    yield_decimal: Decimal
    iterations: int
    residual: Decimal
    price_check: Decimal


def price_bond(
    term_sheet: TermSheet,
    settlement_date: date,
    yield_decimal: Decimal,
    calendar: Calendar = WEEKENDS_ONLY,
) -> PricingResult:
    """Price a bond from yield using the authoritative Decimal reference engine.

    Args:
        term_sheet: Validated bond term sheet.
        settlement_date: Valuation settlement date.
        yield_decimal: Annual yield as a decimal fraction (> -frequency).
        calendar: Holiday calendar for schedule generation.

    Returns:
        PricingResult containing prices, accrued interest, risk, and PV table.
    """
    with decimal_context():
        periods = build_schedule(term_sheet, calendar)
        cashflows = build_cashflows(periods)
        clean, dirty, accrued, acc_days, pv_table = discount_from_yield(
            term_sheet, periods, cashflows, settlement_date, yield_decimal
        )
        risk = compute_risk_metrics(pv_table, dirty, yield_decimal, term_sheet.frequency)
        return PricingResult(
            clean_price=clean,
            dirty_price=dirty,
            accrued_interest=accrued,
            accrual_days=acc_days,
            risk=risk,
            pv_table=pv_table,
        )


def yield_from_price(
    term_sheet: TermSheet,
    settlement_date: date,
    clean_price: Decimal,
    calendar: Calendar = WEEKENDS_ONLY,
    config: EngineConfig | None = None,
) -> YieldSolveResult:
    """Solve for annual yield given a clean price using bracketed Brent.

    Args:
        term_sheet: Validated bond term sheet.
        settlement_date: Valuation settlement date.
        clean_price: Target clean price (> 0).
        calendar: Holiday calendar for schedule generation.
        config: Optional EngineConfig for solver tolerance and max iterations.

    Returns:
        YieldSolveResult with solved yield, iterations, residual, and price_check.

    Raises:
        ValidationError: If clean_price <= 0 or settlement_date is invalid.
        SolverError: SOLVER_NO_BRACKET or SOLVER_NO_CONVERGENCE.
    """
    if clean_price <= Decimal("0"):
        raise ValidationError(
            code="INVALID_PRICE",
            message="clean_price must be strictly positive.",
        )

    cfg = config if config is not None else EngineConfig()
    periods = build_schedule(term_sheet, calendar)
    cashflows = build_cashflows(periods)
    lower_bound = -Decimal(int(term_sheet.frequency))
    # Scale tolerance proportionally to face value so 100 face uses cfg.solver_tol.
    tol = cfg.solver_tol * (term_sheet.face_value / Decimal("100"))

    with decimal_context(cfg.decimal_precision):

        def objective(y: Decimal) -> Decimal:
            c_price, _, _, _, _ = discount_from_yield(
                term_sheet, periods, cashflows, settlement_date, y
            )
            return c_price - clean_price

        a, b, fa, fb = find_bracket(objective, lower_bound=lower_bound)
        brent = solve_brent(
            objective,
            a=a,
            b=b,
            fa=fa,
            fb=fb,
            tol=tol,
            max_iter=cfg.solver_max_iter,
        )
        recomputed_clean, _, _, _, _ = discount_from_yield(
            term_sheet, periods, cashflows, settlement_date, brent.root
        )
        return YieldSolveResult(
            yield_decimal=brent.root,
            iterations=brent.iterations,
            residual=brent.residual,
            price_check=recomputed_clean,
        )
