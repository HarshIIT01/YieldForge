"""Strict Pydantic v2 request/response schemas for the YieldForge REST API."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    EngineType,
    Frequency,
    Interpolation,
    StubRule,
)
from yieldforge.domain.models import AmortizationItem, StepCoupon, TermSheet
from yieldforge.money import parse_decimal


class StrictModel(BaseModel):
    """Base Pydantic model forbidding unknown fields."""

    model_config = ConfigDict(extra="forbid")


class StepScheduleItemIn(StrictModel):
    """Step-up/down coupon entry."""

    from_date: date = Field(alias="from")
    rate: str


class AmortizationItemIn(StrictModel):
    """Amortization schedule entry."""

    date: date
    principal_pct: str


class TermSheetIn(StrictModel):
    """API representation of a bond TermSheet."""

    external_ref: str | None = None
    face_value: str
    coupon_rate: str
    structure: BondStructure
    frequency: Frequency
    day_count: DayCount
    business_day: BusinessDayConvention
    calendar: str = "WEEKENDS"
    end_of_month: bool = False
    issue_date: date
    first_coupon_date: date | None = None
    maturity_date: date
    stub: StubRule = StubRule.SHORT_FIRST
    redemption_pct: str = "100"
    ex_coupon_days: int = 0
    step_schedule: list[StepScheduleItemIn] = Field(default_factory=list)
    amortization: list[AmortizationItemIn] = Field(default_factory=list)

    def to_domain(self) -> TermSheet:
        """Convert validated API TermSheetIn to domain TermSheet."""
        steps = tuple(
            StepCoupon(effective_from=s.from_date, rate=parse_decimal(s.rate, "rate"))
            for s in self.step_schedule
        )
        amorts = tuple(
            AmortizationItem(
                payment_date=a.date,
                principal_pct=parse_decimal(a.principal_pct, "principal_pct"),
            )
            for a in self.amortization
        )
        return TermSheet(
            external_ref=self.external_ref,
            face_value=parse_decimal(self.face_value, "face_value"),
            coupon_rate=parse_decimal(self.coupon_rate, "coupon_rate"),
            structure=self.structure,
            frequency=self.frequency,
            day_count=self.day_count,
            business_day=self.business_day,
            calendar=self.calendar,
            end_of_month=self.end_of_month,
            issue_date=self.issue_date,
            first_coupon_date=self.first_coupon_date,
            maturity_date=self.maturity_date,
            stub=self.stub,
            redemption_pct=parse_decimal(self.redemption_pct, "redemption_pct"),
            ex_coupon_days=self.ex_coupon_days,
            step_schedule=steps,
            amortization=amorts,
        )


class CurvePointIn(StrictModel):
    """Curve pillar point input."""

    tenor_years: str
    zero_rate: str


class CurveRefIn(StrictModel):
    """Inline zero curve input (ADR-012)."""

    points: list[CurvePointIn]
    as_of: date
    interpolation: Interpolation = Interpolation.LINEAR_ZERO
    flat_extrapolation: bool = False


class ScheduleRequest(StrictModel):
    """POST /v1/schedule request."""

    term_sheet: TermSheetIn


class PriceRequest(StrictModel):
    """POST /v1/price request."""

    term_sheet: TermSheetIn
    settlement_date: date
    yield_str: str = Field(alias="yield")
    engine: EngineType = EngineType.REFERENCE


class YieldRequest(StrictModel):
    """POST /v1/yield request."""

    term_sheet: TermSheetIn
    settlement_date: date
    clean_price: str


class CurvePriceRequest(StrictModel):
    """POST /v1/price/curve request."""

    term_sheet: TermSheetIn
    settlement_date: date
    curve: CurveRefIn
    z_spread: str = "0"


class SpreadRequest(StrictModel):
    """POST /v1/spread request."""

    term_sheet: TermSheetIn
    settlement_date: date
    curve: CurveRefIn
    clean_price: str


class BatchItemIn(StrictModel):
    """Single item in JSON POST /v1/batch."""

    term_sheet: TermSheetIn
    settlement_date: date
    yield_str: str | None = Field(default=None, alias="yield")
    clean_price: str | None = None


class BatchRequest(StrictModel):
    """JSON POST /v1/batch request."""

    items: list[BatchItemIn]
    curve: CurveRefIn | None = None
    z_spread: str = "0"
    engine: EngineType = EngineType.FAST
    workers: int = Field(default=1, ge=1, le=16)


class BidIn(StrictModel):
    """Single bid in POST /v1/demand/elasticity."""

    bid_yield: str
    quantity: str


class DemandRequest(StrictModel):
    """POST /v1/demand/elasticity request."""

    term_sheet: TermSheetIn
    settlement_date: date
    bids: list[BidIn]
    target_size: str
    seed: int = 42
    n_bootstrap: int = Field(default=1000, ge=10, le=10000)
    confidence: Decimal = Field(default=Decimal("0.95"))
