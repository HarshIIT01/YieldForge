"""Batch pricing service with per-row error isolation, spawn pool, and determinism."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import multiprocessing
from typing import Any

import numpy as np

from yieldforge.config import EngineConfig
from yieldforge.curves.spread import price_from_curve, z_spread_from_price
from yieldforge.curves.zero_curve import ZeroCurve
from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar
from yieldforge.domain.enums import EngineType
from yieldforge.domain.models import TermSheet
from yieldforge.errors import ValidationError, YieldForgeError
from yieldforge.fast.batch_engine import price_batch_yield, solve_yield_batch
from yieldforge.fast.packing import pack_bonds
from yieldforge.io.canonical import IncrementalHasher, sha256_canonical
from yieldforge.money import decimal_context, quantize_price, quantize_rate
from yieldforge.pricing.accrued import validate_settlement_date
from yieldforge.pricing.reference import price_bond, yield_from_price
from yieldforge.services.manifest import RunManifest


@dataclass(frozen=True, slots=True)
class BatchItem:
    """Validated or raw batch item wrapper."""

    term_sheet: TermSheet
    settlement_date: date
    yield_decimal: Decimal | None = None
    clean_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class BatchRowResult:
    """Canonical quantized pricing output for a single batch row."""

    index: int
    clean_price: Decimal
    dirty_price: Decimal
    accrued_interest: Decimal
    yield_decimal: Decimal | None
    z_spread: Decimal | None
    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal

    def to_canonical_dict(self) -> dict[str, Any]:
        """Convert row result to canonical JSON-ready dict."""
        return {
            "index": self.index,
            "clean_price": self.clean_price,
            "dirty_price": self.dirty_price,
            "accrued_interest": self.accrued_interest,
            "yield": self.yield_decimal,
            "z_spread": self.z_spread,
            "macaulay_duration": self.macaulay_duration,
            "modified_duration": self.modified_duration,
            "convexity": self.convexity,
            "dv01": self.dv01,
        }


@dataclass(frozen=True, slots=True)
class BatchRowError:
    """Structured error for a single failed batch row."""

    index: int
    code: str
    message: str

    def to_canonical_dict(self) -> dict[str, Any]:
        """Convert row error to canonical JSON-ready dict."""
        return {
            "index": self.index,
            "code": self.code,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class BatchResult:
    """Complete batch execution result with manifest."""

    status: str
    n_items: int
    n_errors: int
    results: tuple[BatchRowResult, ...]
    errors: tuple[BatchRowError, ...]
    manifest: RunManifest


def _quantize_float_price(val: float, dp: int) -> Decimal:
    """Convert float64 result at output boundary and quantize."""
    return quantize_price(Decimal(f"{val:.15g}"), dp=dp)


def _quantize_float_rate(val: float, dp: int) -> Decimal:
    """Convert float64 rate/risk result at output boundary and quantize."""
    return quantize_rate(Decimal(f"{val:.15g}"), dp=dp)


def _validate_row_item(
    idx: int,
    item: BatchItem | Exception,
    has_curve: bool = False,
) -> tuple[BatchItem | None, BatchRowError | None]:
    """Validate a single batch item and isolate errors."""
    if isinstance(item, Exception):
        if isinstance(item, YieldForgeError):
            return None, BatchRowError(idx, item.code, item.message)
        return None, BatchRowError(idx, "INVALID_TERM_SHEET", str(item))

    try:
        validate_settlement_date(item.term_sheet, item.settlement_date)
        has_y = item.yield_decimal is not None
        has_p = item.clean_price is not None
        if has_curve:
            if has_y:
                raise ValidationError(
                    code="INVALID_TERM_SHEET",
                    message="yield_decimal cannot be set in curve batch mode.",
                )
        elif has_y == has_p:
            raise ValidationError(
                code="INVALID_TERM_SHEET",
                message="Exactly one of yield_decimal or clean_price must be provided.",
            )
        if item.yield_decimal is not None and item.yield_decimal <= -Decimal(
            int(item.term_sheet.frequency)
        ):
            raise ValidationError(
                code="YIELD_OUT_OF_BOUNDS",
                message="yield must be > -frequency.",
            )
        if item.clean_price is not None and item.clean_price <= Decimal("0"):
            raise ValidationError(
                code="INVALID_PRICE",
                message="clean_price must be strictly positive.",
            )
        return item, None
    except YieldForgeError as exc:
        return None, BatchRowError(idx, exc.code, exc.message)


def _price_single_curve(
    row_idx: int,
    item: BatchItem,
    curve: ZeroCurve,
    z_spread: Decimal,
    calendar: Calendar,
    cfg: EngineConfig,
) -> BatchRowResult:
    """Price one row against a ZeroCurve (solving z_spread if clean_price given)."""
    with decimal_context(cfg.decimal_precision):
        z = (
            z_spread_from_price(
                item.term_sheet,
                item.settlement_date,
                curve,
                item.clean_price,
                calendar=calendar,
                config=cfg,
            ).z_spread
            if item.clean_price is not None
            else z_spread
        )
        priced = price_from_curve(
            item.term_sheet,
            item.settlement_date,
            curve,
            z_spread=z,
            calendar=calendar,
        )
        dirty = priced.dirty_price
        if dirty != Decimal("0") and priced.pv_table:
            w_t = sum((r.t_years * r.pv for r in priced.pv_table), Decimal("0"))
            w_t2 = sum((r.t_years * r.t_years * r.pv for r in priced.pv_table), Decimal("0"))
            mac_dur = w_t / dirty
            mod_dur = mac_dur
            conv = w_t2 / dirty
            dv01 = dirty * mod_dur * Decimal("0.0001")
        else:
            mac_dur = mod_dur = conv = dv01 = Decimal("0")

        return BatchRowResult(
            index=row_idx,
            clean_price=quantize_price(priced.clean_price, cfg.price_dp),
            dirty_price=quantize_price(priced.dirty_price, cfg.price_dp),
            accrued_interest=quantize_price(priced.accrued_interest, cfg.price_dp),
            yield_decimal=None,
            z_spread=quantize_rate(z, cfg.rate_dp),
            macaulay_duration=quantize_rate(mac_dur, cfg.price_dp),
            modified_duration=quantize_rate(mod_dur, cfg.price_dp),
            convexity=quantize_rate(conv, cfg.price_dp),
            dv01=quantize_price(dv01, cfg.price_dp),
        )


def _run_scalar_row(
    row_idx: int,
    valid: BatchItem,
    curve: ZeroCurve | None,
    z_spread: Decimal,
    calendar: Calendar,
    cfg: EngineConfig,
) -> tuple[BatchRowResult | None, BatchRowError | None]:
    """Run a single row in curve or reference mode with error isolation."""
    try:
        if curve is not None:
            return _price_single_curve(row_idx, valid, curve, z_spread, calendar, cfg), None
        return _price_single_reference(row_idx, valid, calendar, cfg), None
    except YieldForgeError as exc:
        return None, BatchRowError(row_idx, exc.code, exc.message)


def _process_chunk(
    args: tuple[
        int,
        list[BatchItem | Exception],
        EngineType,
        Calendar,
        EngineConfig,
        ZeroCurve | None,
        Decimal,
    ],
) -> tuple[list[BatchRowResult], list[BatchRowError], int]:
    """Process one index-ordered chunk of batch items."""
    start_idx, chunk_items, engine, calendar, cfg, curve, z_spread = args
    results: list[BatchRowResult] = []
    errors: list[BatchRowError] = []
    fallback_count = 0

    valid_yield_rows: list[tuple[int, BatchItem]] = []
    valid_price_rows: list[tuple[int, BatchItem]] = []

    for offset, raw_item in enumerate(chunk_items):
        row_idx = start_idx + offset
        valid, err = _validate_row_item(row_idx, raw_item, has_curve=(curve is not None))
        if err is not None or valid is None:
            if err is not None:
                errors.append(err)
            continue
        if curve is not None or engine == EngineType.REFERENCE:
            res_row, err_row = _run_scalar_row(row_idx, valid, curve, z_spread, calendar, cfg)
            if res_row is not None:
                results.append(res_row)
            if err_row is not None:
                errors.append(err_row)
        elif valid.yield_decimal is not None:
            valid_yield_rows.append((row_idx, valid))
        else:
            valid_price_rows.append((row_idx, valid))

    if engine == EngineType.FAST and valid_yield_rows:
        y_res, y_errs = _run_fast_yield_rows(valid_yield_rows, calendar, cfg)
        results.extend(y_res)
        errors.extend(y_errs)

    if engine == EngineType.FAST and valid_price_rows:
        p_res, p_errs, fb = _run_fast_price_rows(valid_price_rows, calendar, cfg)
        results.extend(p_res)
        errors.extend(p_errs)
        fallback_count += fb

    results.sort(key=lambda r: r.index)
    errors.sort(key=lambda e: e.index)
    return results, errors, fallback_count


def _price_single_reference(
    row_idx: int,
    item: BatchItem,
    calendar: Calendar,
    cfg: EngineConfig,
) -> BatchRowResult:
    """Price one row using the authoritative Decimal reference engine."""
    with decimal_context(cfg.decimal_precision):
        if item.yield_decimal is not None:
            y = item.yield_decimal
        else:
            assert item.clean_price is not None
            y = yield_from_price(
                item.term_sheet,
                item.settlement_date,
                item.clean_price,
                calendar=calendar,
                config=cfg,
            ).yield_decimal
        priced = price_bond(item.term_sheet, item.settlement_date, y, calendar=calendar)
        return BatchRowResult(
            index=row_idx,
            clean_price=quantize_price(priced.clean_price, cfg.price_dp),
            dirty_price=quantize_price(priced.dirty_price, cfg.price_dp),
            accrued_interest=quantize_price(priced.accrued_interest, cfg.price_dp),
            yield_decimal=quantize_rate(y, cfg.rate_dp),
            z_spread=None,
            macaulay_duration=quantize_rate(priced.risk.macaulay_duration, cfg.price_dp),
            modified_duration=quantize_rate(priced.risk.modified_duration, cfg.price_dp),
            convexity=quantize_rate(priced.risk.convexity, cfg.price_dp),
            dv01=quantize_price(priced.risk.dv01, cfg.price_dp),
        )


def _run_fast_yield_rows(
    rows: list[tuple[int, BatchItem]],
    calendar: Calendar,
    cfg: EngineConfig,
) -> tuple[list[BatchRowResult], list[BatchRowError]]:
    """Run fast vectorized yield->price on validated rows."""
    packed = pack_bonds([(it.term_sheet, it.settlement_date) for _, it in rows], calendar)
    yields = np.asarray([float(it.yield_decimal or 0) for _, it in rows], dtype=np.float64)
    out = price_batch_yield(packed, yields)

    results: list[BatchRowResult] = []
    for pos, (row_idx, it) in enumerate(rows):
        y_dec = it.yield_decimal if it.yield_decimal is not None else Decimal("0")
        results.append(
            BatchRowResult(
                index=row_idx,
                clean_price=_quantize_float_price(float(out.clean_price[pos]), cfg.price_dp),
                dirty_price=_quantize_float_price(float(out.dirty_price[pos]), cfg.price_dp),
                accrued_interest=_quantize_float_price(
                    float(out.accrued_interest[pos]), cfg.price_dp
                ),
                yield_decimal=quantize_rate(y_dec, cfg.rate_dp),
                z_spread=None,
                macaulay_duration=_quantize_float_rate(
                    float(out.macaulay_duration[pos]), cfg.price_dp
                ),
                modified_duration=_quantize_float_rate(
                    float(out.modified_duration[pos]), cfg.price_dp
                ),
                convexity=_quantize_float_rate(float(out.convexity[pos]), cfg.price_dp),
                dv01=_quantize_float_price(float(out.dv01[pos]), cfg.price_dp),
            )
        )
    return results, []


def _run_fast_price_rows(
    rows: list[tuple[int, BatchItem]],
    calendar: Calendar,
    cfg: EngineConfig,
) -> tuple[list[BatchRowResult], list[BatchRowError], int]:
    """Run fast vectorized price->yield with reference Brent fallback (ADR-015)."""
    packed = pack_bonds([(it.term_sheet, it.settlement_date) for _, it in rows], calendar)
    targets = np.asarray([float(it.clean_price or 0) for _, it in rows], dtype=np.float64)
    solved_y, needs_fallback = solve_yield_batch(packed, targets)
    out = price_batch_yield(packed, solved_y)

    results: list[BatchRowResult] = []
    errors: list[BatchRowError] = []
    fallback_count = 0

    for pos, (row_idx, it) in enumerate(rows):
        if bool(needs_fallback[pos]):
            fallback_count += 1
            try:
                results.append(_price_single_reference(row_idx, it, calendar, cfg))
            except YieldForgeError as exc:
                errors.append(BatchRowError(row_idx, exc.code, exc.message))
            continue

        results.append(
            BatchRowResult(
                index=row_idx,
                clean_price=_quantize_float_price(float(out.clean_price[pos]), cfg.price_dp),
                dirty_price=_quantize_float_price(float(out.dirty_price[pos]), cfg.price_dp),
                accrued_interest=_quantize_float_price(
                    float(out.accrued_interest[pos]), cfg.price_dp
                ),
                yield_decimal=_quantize_float_rate(float(solved_y[pos]), cfg.rate_dp),
                z_spread=None,
                macaulay_duration=_quantize_float_rate(
                    float(out.macaulay_duration[pos]), cfg.price_dp
                ),
                modified_duration=_quantize_float_rate(
                    float(out.modified_duration[pos]), cfg.price_dp
                ),
                convexity=_quantize_float_rate(float(out.convexity[pos]), cfg.price_dp),
                dv01=_quantize_float_price(float(out.dv01[pos]), cfg.price_dp),
            )
        )
    return results, errors, fallback_count


def run_batch(
    items: Sequence[BatchItem | Exception],
    engine: EngineType = EngineType.FAST,
    workers: int = 1,
    calendar: Calendar = WEEKENDS_ONLY,
    config: EngineConfig | None = None,
    curve: ZeroCurve | None = None,
    z_spread: Decimal = Decimal("0"),
) -> BatchResult:
    """Execute deterministic batch pricing with per-row error isolation.

    Args:
        items: Sequence of BatchItem (or captured Exceptions for pre-parsed bad rows).
        engine: EngineType.FAST or EngineType.REFERENCE.
        workers: Number of worker processes (1 = in-process, >1 = spawn ProcessPoolExecutor).
        calendar: Holiday calendar.
        config: Optional EngineConfig.
        curve: Optional ZeroCurve for curve-based batch pricing (ADR-020).
        z_spread: Optional continuous z-spread when pricing on a curve.

    Returns:
        BatchResult with index-ordered results, errors, and incremental output_hash manifest.
    """
    cfg = config if config is not None else EngineConfig()
    n_items = len(items)
    chunk_size = max(1, min(cfg.batch_chunk_size, max(1, n_items // max(1, workers))))

    chunks: list[
        tuple[
            int,
            list[BatchItem | Exception],
            EngineType,
            Calendar,
            EngineConfig,
            ZeroCurve | None,
            Decimal,
        ]
    ] = []
    for start in range(0, n_items, chunk_size):
        chunks.append(
            (start, list(items[start : start + chunk_size]), engine, calendar, cfg, curve, z_spread)
        )

    all_results: list[BatchRowResult] = []
    all_errors: list[BatchRowError] = []
    total_fallbacks = 0

    if workers <= 1 or len(chunks) <= 1:
        for chunk in chunks:
            c_res, c_err, c_fb = _process_chunk(chunk)
            all_results.extend(c_res)
            all_errors.extend(c_err)
            total_fallbacks += c_fb
    else:
        ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
            for c_res, c_err, c_fb in pool.map(_process_chunk, chunks):
                all_results.extend(c_res)
                all_errors.extend(c_err)
                total_fallbacks += c_fb

    all_results.sort(key=lambda r: r.index)
    all_errors.sort(key=lambda e: e.index)

    out_hasher = IncrementalHasher()
    for r in all_results:
        out_hasher.update_item(r.to_canonical_dict())
    for e in all_errors:
        out_hasher.update_item(e.to_canonical_dict())

    in_hash = sha256_canonical(
        {"n_items": n_items, "engine": str(engine), "calendar": calendar.name}
    )
    manifest = RunManifest.build(
        input_hash=in_hash,
        output_hash=out_hasher.hexdigest(),
        engine=str(engine),
        workers=workers,
        fallback_count=total_fallbacks,
    )
    status = "completed_with_errors" if all_errors else "completed"
    return BatchResult(
        status=status,
        n_items=n_items,
        n_errors=len(all_errors),
        results=tuple(all_results),
        errors=tuple(all_errors),
        manifest=manifest,
    )
