"""CSV loaders and CSV-injection output sanitization."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from yieldforge.curves.zero_curve import CurvePoint, ZeroCurve
from yieldforge.demand.bookbuild import Bid
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    Interpolation,
    StubRule,
)
from yieldforge.domain.models import TermSheet
from yieldforge.errors import CurveError, DemandError, ValidationError, YieldForgeError
from yieldforge.money import parse_decimal
from yieldforge.services.batch_service import BatchItem

_CSV_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: str) -> str:
    """Neutralize CSV formula injection on output (SECURITY.md & DATA_SPECIFICATION.md)."""
    if value.startswith(_CSV_INJECTION_PREFIXES):
        return f"'{value}"
    return value


def load_bonds_csv(path: Path, max_rows: int = 1_000_000) -> list[BatchItem | Exception]:
    """Load batch bond rows from CSV with per-row error capture."""
    with path.open("r", encoding="utf-8", newline="") as fh:
        return load_bonds_csv_lines(fh, max_rows=max_rows)


def load_bonds_csv_text(text: str, max_rows: int = 1_000_000) -> list[BatchItem | Exception]:
    """Load batch bond rows from CSV text payload with per-row error capture."""
    return load_bonds_csv_lines(text.splitlines(), max_rows=max_rows)


def load_bonds_csv_lines(
    raw_lines: object,
    max_rows: int = 1_000_000,
) -> list[BatchItem | Exception]:
    """Parse batch bond CSV lines (skipping `#` comments) with per-row error capture."""
    from collections.abc import Iterable

    assert isinstance(raw_lines, Iterable)
    items: list[BatchItem | Exception] = []
    lines = (line for line in raw_lines if not str(line).lstrip().startswith("#"))
    reader = csv.DictReader(lines)
    for idx, row in enumerate(reader):
        if idx >= max_rows:
            raise ValidationError(
                code="PAYLOAD_TOO_LARGE",
                message=f"CSV exceeds max_rows ({max_rows}).",
            )
        items.append(_parse_bond_row(row))
    return items


def _parse_bond_row(row: dict[str, str]) -> BatchItem | Exception:
    """Parse one CSV row into a BatchItem or return a captured YieldForgeError."""
    try:
        struct = BondStructure((row.get("structure") or "").strip())
        if struct not in (BondStructure.FIXED, BondStructure.ZERO):
            raise ValidationError(
                code="UNSUPPORTED_CONVENTION",
                message=f"CSV batch only supports FIXED/ZERO, got {struct}.",
            )
        fc_raw = (row.get("first_coupon_date") or "").strip()
        stub_raw = (row.get("stub") or "SHORT_FIRST").strip() or "SHORT_FIRST"
        red_raw = (row.get("redemption_pct") or "100").strip() or "100"
        eom_raw = (row.get("end_of_month") or "false").strip().lower()
        ts = TermSheet(
            face_value=parse_decimal(row["face_value"], "face_value"),
            coupon_rate=parse_decimal(row["coupon_rate"], "coupon_rate"),
            structure=struct,
            frequency=Frequency(int(row["frequency"])),
            day_count=DayCount(row["day_count"].strip()),
            business_day=BusinessDayConvention(row["business_day"].strip()),
            calendar=(row.get("calendar") or "WEEKENDS").strip(),
            end_of_month=(eom_raw == "true"),
            issue_date=date.fromisoformat(row["issue_date"].strip()),
            first_coupon_date=date.fromisoformat(fc_raw) if fc_raw else None,
            maturity_date=date.fromisoformat(row["maturity_date"].strip()),
            stub=StubRule(stub_raw),
            redemption_pct=parse_decimal(red_raw, "redemption_pct"),
            external_ref=(row.get("id") or "").strip() or None,
        )
        settle = date.fromisoformat(row["settlement_date"].strip())
        y_raw = (row.get("yield") or "").strip()
        p_raw = (row.get("clean_price") or "").strip()
        y_dec = parse_decimal(y_raw, "yield") if y_raw else None
        p_dec = parse_decimal(p_raw, "clean_price") if p_raw else None
        return BatchItem(ts, settle, yield_decimal=y_dec, clean_price=p_dec)
    except YieldForgeError as exc:
        return exc
    except (KeyError, ValueError) as exc:
        return ValidationError(code="INVALID_TERM_SHEET", message=str(exc))


def load_curve_csv(
    path: Path,
    as_of: date,
    interpolation: Interpolation = Interpolation.LINEAR_ZERO,
    flat_extrapolation: bool = False,
) -> ZeroCurve:
    """Load a ZeroCurve from a CSV file (tenor_years, zero_rate)."""
    points: list[CurvePoint] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        lines = (line for line in fh if not line.lstrip().startswith("#"))
        reader = csv.DictReader(lines)
        for row in reader:
            try:
                t = parse_decimal(row["tenor_years"], "tenor_years")
                r = parse_decimal(row["zero_rate"], "zero_rate")
            except (KeyError, ValidationError) as exc:
                raise CurveError(code="CURVE_INVALID", message=str(exc)) from exc
            points.append(CurvePoint(tenor_years=t, zero_rate=r))
    return ZeroCurve(
        as_of=as_of,
        points=tuple(points),
        interpolation=interpolation,
        flat_extrapolation=flat_extrapolation,
        name=path.stem,
        is_sample=True,
    )


def load_bidbook_csv(path: Path) -> tuple[Bid, ...]:
    """Load bids (bid_yield, quantity) from CSV."""
    bids: list[Bid] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        lines = (line for line in fh if not line.lstrip().startswith("#"))
        reader = csv.DictReader(lines)
        for row in reader:
            try:
                y = parse_decimal(row["bid_yield"], "bid_yield")
                q = parse_decimal(row["quantity"], "quantity")
            except (KeyError, ValidationError) as exc:
                raise DemandError(code="INVALID_BID", message=str(exc)) from exc
            bids.append(Bid(bid_yield=y, quantity=q))
    if not bids:
        raise DemandError(code="EMPTY_BOOK", message="Bid-book CSV is empty.")
    return tuple(bids)
