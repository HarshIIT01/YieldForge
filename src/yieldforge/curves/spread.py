"""Curve-based discounting and z-spread solver in Decimal arithmetic (ADR-017)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from yieldforge.config import EngineConfig
from yieldforge.curves.interpolation import discount_factor_at
from yieldforge.curves.zero_curve import ZeroCurve
from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.dates.daycount import year_fraction
from yieldforge.dates.schedule import build_schedule
from yieldforge.domain.enums import DayCount
from yieldforge.domain.models import TermSheet
from yieldforge.errors import CurveError, ValidationError
from yieldforge.money import decimal_context
from yieldforge.pricing.accrued import compute_accrued_interest
from yieldforge.pricing.cashflows import build_cashflows
from yieldforge.pricing.discount import PVRow
from yieldforge.pricing.solver import find_bracket, solve_brent


@dataclass(frozen=True, slots=True)
class CurvePricingResult:
    """Auditable curve-based pricing result with PV table.

    Attributes:
        clean_price: Unrounded clean price.
        dirty_price: Unrounded dirty price.
        accrued_interest: Unrounded accrued interest.
        accrual_days: Integer accrual days.
        z_spread: Applied continuous z-spread (decimal fraction).
        pv_table: Discounted cash-flow table.
    """

    clean_price: Decimal
    dirty_price: Decimal
    accrued_interest: Decimal
    accrual_days: int
    z_spread: Decimal
    pv_table: tuple[PVRow, ...]


@dataclass(frozen=True, slots=True)
class SpreadSolveResult:
    """Result of solving clean price -> z-spread over a zero curve.

    Attributes:
        z_spread: Solved continuous z-spread (decimal fraction).
        iterations: Brent iterations executed.
        residual: Price residual at termination.
    """

    z_spread: Decimal
    iterations: int
    residual: Decimal


def price_from_curve(
    term_sheet: TermSheet,
    settlement_date: date,
    curve: ZeroCurve,
    z_spread: Decimal = Decimal("0"),
    calendar: Calendar = WEEKENDS_ONLY,
) -> CurvePricingResult:
    """Price a bond against a zero curve with optional continuous z-spread (ADR-017).

    Requires curve.as_of <= settlement_date. Tenors are ACT/365F years from curve.as_of.

    Args:
        term_sheet: Validated bond term sheet.
        settlement_date: Valuation settlement date.
        curve: Continuously compounded ZeroCurve.
        z_spread: Continuous z-spread over the curve (default 0).
        calendar: Holiday calendar.

    Returns:
        CurvePricingResult with prices, accrued interest, and PV table.
    """
    if curve.as_of > settlement_date:
        raise CurveError(
            code="CURVE_INVALID",
            message=(
                f"curve.as_of ({curve.as_of.isoformat()}) must be <= "
                f"settlement_date ({settlement_date.isoformat()})."
            ),
        )

    periods = build_schedule(term_sheet, calendar)
    cashflows = build_cashflows(periods)
    accrued, acc_days = compute_accrued_interest(term_sheet, periods, settlement_date)

    with decimal_context():
        t_settle = year_fraction(curve.as_of, settlement_date, DayCount.ACT_365F)
        df_settle = discount_factor_at(curve, t_settle)
        pv_rows: list[PVRow] = []
        dirty = Decimal("0")

        for cf in cashflows:
            if cf.accrual_end <= settlement_date:
                continue
            is_ex_coupon = (
                term_sheet.ex_coupon_days > 0
                and (cf.payment_date - settlement_date).days <= term_sheet.ex_coupon_days
            )
            amount = cf.principal if is_ex_coupon else cf.total
            if amount == Decimal("0"):
                continue
            t_k = year_fraction(curve.as_of, cf.accrual_end, DayCount.ACT_365F)
            dt = t_k - t_settle
            df_curve = discount_factor_at(curve, t_k) / df_settle
            df_total = df_curve * ((-z_spread * dt).exp())
            pv = amount * df_total
            dirty += pv
            pv_rows.append(
                PVRow(
                    payment_date=cf.payment_date,
                    accrual_end=cf.accrual_end,
                    amount=amount,
                    t_years=dt,
                    df=df_total,
                    pv=pv,
                )
            )

        clean = dirty - accrued
        return CurvePricingResult(
            clean_price=clean,
            dirty_price=dirty,
            accrued_interest=accrued,
            accrual_days=acc_days,
            z_spread=z_spread,
            pv_table=tuple(pv_rows),
        )


def z_spread_from_price(
    term_sheet: TermSheet,
    settlement_date: date,
    curve: ZeroCurve,
    clean_price: Decimal,
    calendar: Calendar = WEEKENDS_ONLY,
    config: EngineConfig | None = None,
) -> SpreadSolveResult:
    """Solve for continuous z-spread over a curve given a target clean price.

    Args:
        term_sheet: Validated bond term sheet.
        settlement_date: Valuation settlement date.
        curve: Continuously compounded ZeroCurve.
        clean_price: Target clean price (> 0).
        calendar: Holiday calendar.
        config: Optional EngineConfig.

    Returns:
        SpreadSolveResult with z_spread, iterations, and residual.
    """
    if clean_price <= Decimal("0"):
        raise ValidationError(
            code="INVALID_PRICE",
            message="clean_price must be strictly positive.",
        )

    cfg = config if config is not None else EngineConfig()
    tol = cfg.solver_tol * (term_sheet.face_value / Decimal("100"))

    with decimal_context(cfg.decimal_precision):

        def objective(z: Decimal) -> Decimal:
            return (
                price_from_curve(
                    term_sheet,
                    settlement_date,
                    curve,
                    z_spread=z,
                    calendar=calendar,
                ).clean_price
                - clean_price
            )

        candidates = (
            (Decimal("-0.5"), Decimal("0.5")),
            (Decimal("-2.0"), Decimal("2.0")),
            (Decimal("-5.0"), Decimal("10.0")),
            (Decimal("-20.0"), Decimal("50.0")),
        )
        a, b, fa, fb = find_bracket(objective, lower_bound=Decimal("-100"), candidates=candidates)
        brent = solve_brent(
            objective,
            a=a,
            b=b,
            fa=fa,
            fb=fb,
            tol=tol,
            max_iter=cfg.solver_max_iter,
        )
        return SpreadSolveResult(
            z_spread=brent.root,
            iterations=brent.iterations,
            residual=brent.residual,
        )
