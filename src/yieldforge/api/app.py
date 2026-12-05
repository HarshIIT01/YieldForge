"""FastAPI application and REST endpoints (ADR-012..021)."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from email.parser import BytesParser
from email.policy import default as email_default
from functools import lru_cache
import hmac
import os
from pathlib import Path
import time
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from yieldforge.api.schemas import (
    BatchRequest,
    CurvePriceRequest,
    CurveRefIn,
    DemandRequest,
    PriceRequest,
    ScheduleRequest,
    SpreadRequest,
    YieldRequest,
)
from yieldforge.config import load_config
from yieldforge.curves.spread import price_from_curve, z_spread_from_price
from yieldforge.curves.zero_curve import CurvePoint, ZeroCurve
from yieldforge.dates.calendar import WEEKENDS_ONLY, Calendar, load_calendar_csv
from yieldforge.dates.schedule import build_schedule
from yieldforge.demand.bookbuild import Bid, build_demand_curve, price_bids
from yieldforge.demand.bootstrap import bootstrap_elasticity_ci
from yieldforge.demand.cutoff import compute_cutoff, compute_demand_sensitivity
from yieldforge.demand.elasticity import compute_arc_elasticity, fit_elasticity
from yieldforge.domain.enums import (
    BusinessDayConvention,
    DayCount,
    EngineType,
    Frequency,
    Interpolation,
    StubRule,
)
from yieldforge.errors import (
    BatchTimeoutError,
    SolverError,
    ValidationError,
    YieldForgeError,
)
from yieldforge.fast.parity import verify_parity_yield
from yieldforge.io.canonical import sha256_canonical
from yieldforge.io.loaders import load_bonds_csv_text
from yieldforge.money import parse_decimal, quantize_price, quantize_rate
from yieldforge.pricing.cashflows import build_cashflows
from yieldforge.pricing.reference import price_bond, yield_from_price
from yieldforge.services.batch_service import BatchItem, BatchResult, run_batch
from yieldforge.services.manifest import RunManifest
from yieldforge.storage.sqlite_store import get_run, list_runs, record_run
from yieldforge.version import get_version

_CFG = load_config()
_STATIC_DIR = Path(__file__).resolve().parents[1] / "ui" / "static"
app = FastAPI(title="YieldForge API", version=get_version()["version"])
if _STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


@app.middleware("http")
async def _body_size_middleware(request: Request, call_next: Any) -> Any:
    """Enforce max JSON body size cap (API_SPECIFICATION.md / SECURITY.md)."""
    if request.method in {"POST", "PUT", "PATCH"}:
        cl_raw = request.headers.get("content-length")
        if cl_raw is not None:
            try:
                if int(cl_raw) > _CFG.max_json_body_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": (
                                    f"Request body exceeds {_CFG.max_json_body_bytes} bytes."
                                ),
                                "details": {"max_bytes": _CFG.max_json_body_bytes},
                            }
                        },
                    )
            except ValueError:
                pass
        body = await request.body()
        if len(body) > _CFG.max_json_body_bytes:
            return JSONResponse(
                status_code=413,
                content={
                    "error": {
                        "code": "PAYLOAD_TOO_LARGE",
                        "message": f"Request body exceeds {_CFG.max_json_body_bytes} bytes.",
                        "details": {"max_bytes": _CFG.max_json_body_bytes},
                    }
                },
            )
    return await call_next(request)


class _RateLimiter:
    """In-memory per-IP sliding-window rate limiter (60-second window)."""

    def __init__(self, limit_rpm: int) -> None:
        self.limit_rpm = limit_rpm
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_ip: str) -> bool:
        if self.limit_rpm <= 0:
            return True
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._hits[client_ip]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit_rpm:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


_RATE_LIMITER = _RateLimiter(_CFG.rate_limit_rpm)


@app.middleware("http")
async def _security_headers_middleware(request: Request, call_next: Any) -> Any:
    """Enforce rate limit, request timeout, and HTTP security headers (SECURITY.md)."""
    path = request.url.path
    if path.startswith("/v1/"):
        client_ip = request.client.host if request.client else "unknown"
        if not _RATE_LIMITER.allow(client_ip):
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": "60"},
                content={
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "Rate limit exceeded; retry after 60 seconds.",
                        "details": {"limit_rpm": _RATE_LIMITER.limit_rpm},
                    }
                },
            )
        try:
            response = await asyncio.wait_for(call_next(request), timeout=_CFG.request_timeout_s)
        except TimeoutError:
            return JSONResponse(
                status_code=504,
                content={
                    "error": {
                        "code": "TIMEOUT",
                        "message": f"Request exceeded {_CFG.request_timeout_s}s timeout.",
                        "details": {},
                    }
                },
            )
        response.headers["Cache-Control"] = "no-store"
    else:
        response = await call_next(request)

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if path == "/" or path.startswith("/static/"):
        response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response


@app.get("/", include_in_schema=False)
def ui_index() -> FileResponse:
    """Serve the offline vanilla HTML/CSS/JS Web UI."""
    return FileResponse(str(_STATIC_DIR / "index.html"))


def _verify_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Optional constant-time static API key check when YF_API_KEY is set."""
    expected = os.environ.get("YF_API_KEY", "")
    if expected and (x_api_key is None or not hmac.compare_digest(x_api_key, expected)):
        raise ValidationError(code="UNAUTHORIZED", message="Invalid or missing X-API-Key.")


@app.exception_handler(YieldForgeError)
def yieldforge_error_handler(_request: Request, exc: YieldForgeError) -> JSONResponse:
    """Map typed YieldForgeError to structured API error envelope."""
    status = 400
    if exc.code == "UNAUTHORIZED":
        status = 401
    elif exc.code == "NOT_FOUND":
        status = 404
    elif exc.code == "PAYLOAD_TOO_LARGE":
        status = 413
    elif isinstance(exc, BatchTimeoutError):
        status = 504
    elif isinstance(exc, SolverError):
        status = 422
    return JSONResponse(
        status_code=status,
        content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
    )


@app.exception_handler(RequestValidationError)
def request_validation_error_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Normalize FastAPI/Pydantic 422 errors into the standard API error envelope."""
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_TERM_SHEET",
                "message": "Request validation failed.",
                "details": {"errors": jsonable_encoder(exc.errors())},
            }
        },
    )


@app.exception_handler(Exception)
def unhandled_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    """Ensure unhandled exceptions still return the standard API error envelope."""
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Internal server error.",
                "details": {},
            }
        },
    )


@lru_cache(maxsize=4)
def _load_us_federal_calendar() -> Calendar:
    """Load the bundled US Federal holiday calendar."""
    rel = Path("data/sample/holidays_sample.csv")
    if rel.is_file():
        return load_calendar_csv(rel, "US_FEDERAL")
    repo_rel = Path(__file__).resolve().parents[3] / "data" / "sample" / "holidays_sample.csv"
    if repo_rel.is_file():
        return load_calendar_csv(repo_rel, "US_FEDERAL")
    raise ValidationError(
        code="UNSUPPORTED_CONVENTION",
        message="US_FEDERAL holiday calendar data file not found.",
    )


def _resolve_calendar(name: str) -> Calendar:
    """Resolve a TermSheet calendar name or fail closed with UNSUPPORTED_CONVENTION."""
    norm = name.strip().upper()
    if norm == "WEEKENDS":
        return WEEKENDS_ONLY
    if norm == "US_FEDERAL":
        return _load_us_federal_calendar()
    raise ValidationError(
        code="UNSUPPORTED_CONVENTION",
        message=f"Unsupported calendar {name!r}. Supported: WEEKENDS, US_FEDERAL.",
        details={"calendar": name},
    )


def _curve_from_ref(ref: CurveRefIn) -> ZeroCurve:
    pts = tuple(
        CurvePoint(
            tenor_years=parse_decimal(p.tenor_years, "tenor_years"),
            zero_rate=parse_decimal(p.zero_rate, "zero_rate"),
        )
        for p in ref.points
    )
    return ZeroCurve(
        as_of=ref.as_of,
        points=pts,
        interpolation=ref.interpolation,
        flat_extrapolation=ref.flat_extrapolation,
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness and version check."""
    ver = get_version()
    return {"status": "ok", "version": ver["version"], "commit": ver["commit"]}


@app.get("/v1/conventions", dependencies=[Depends(_verify_api_key)])
def conventions() -> dict[str, Any]:
    """Return supported enums, rounding policy, and solver tolerances."""
    return {
        "day_count": [e.value for e in DayCount],
        "business_day": [e.value for e in BusinessDayConvention],
        "frequency": [int(e) for e in Frequency],
        "stub": [e.value for e in StubRule],
        "interpolation": [e.value for e in Interpolation],
        "rounding": {"price_dp": _CFG.price_dp, "rate_dp": _CFG.rate_dp},
        "solver": {"tol": str(_CFG.solver_tol), "max_iter": _CFG.solver_max_iter},
    }


@app.post("/v1/schedule", dependencies=[Depends(_verify_api_key)])
def schedule_endpoint(req: ScheduleRequest) -> dict[str, Any]:
    """Generate deterministic cash-flow schedule from a TermSheet."""
    ts = req.term_sheet.to_domain()
    cal = _resolve_calendar(ts.calendar)
    periods = build_schedule(ts, calendar=cal)
    cfs = build_cashflows(periods)
    return {
        "periods": [
            {
                "index": p.index,
                "accrual_start": p.accrual_start.isoformat(),
                "accrual_end": p.accrual_end.isoformat(),
                "payment_date": p.payment_date.isoformat(),
                "dcf": str(quantize_rate(p.dcf, _CFG.price_dp)),
                "coupon_rate": str(p.coupon_rate),
                "coupon_amount": str(quantize_price(p.coupon_amount, _CFG.price_dp)),
                "principal": str(quantize_price(p.principal_amount, _CFG.price_dp)),
                "outstanding_before": str(quantize_price(p.outstanding_before, _CFG.price_dp)),
            }
            for p in periods
        ],
        "cashflows": [
            {
                "date": cf.payment_date.isoformat(),
                "coupon": str(quantize_price(cf.coupon, _CFG.price_dp)),
                "principal": str(quantize_price(cf.principal, _CFG.price_dp)),
            }
            for cf in cfs
        ],
        "input_hash": sha256_canonical(req.model_dump(mode="json")),
    }


@app.post("/v1/price", dependencies=[Depends(_verify_api_key)])
def price_endpoint(req: PriceRequest) -> dict[str, Any]:
    """Price a bond from yield using the reference engine."""
    ts = req.term_sheet.to_domain()
    cal = _resolve_calendar(ts.calendar)
    y = parse_decimal(req.yield_str, "yield")
    res = price_bond(ts, req.settlement_date, y, calendar=cal)
    out = {
        "clean_price": str(quantize_price(res.clean_price, _CFG.price_dp)),
        "dirty_price": str(quantize_price(res.dirty_price, _CFG.price_dp)),
        "accrued_interest": str(quantize_price(res.accrued_interest, _CFG.price_dp)),
        "accrual_days": res.accrual_days,
        "risk": {
            "macaulay_duration": str(quantize_rate(res.risk.macaulay_duration, _CFG.price_dp)),
            "modified_duration": str(quantize_rate(res.risk.modified_duration, _CFG.price_dp)),
            "convexity": str(quantize_rate(res.risk.convexity, _CFG.price_dp)),
            "dv01": str(quantize_price(res.risk.dv01, _CFG.price_dp)),
        },
        "pv_table": [
            {
                "date": r.payment_date.isoformat(),
                "amount": str(quantize_price(r.amount, _CFG.price_dp)),
                "t": str(quantize_rate(r.t_years, _CFG.price_dp)),
                "df": str(quantize_rate(r.df, _CFG.rate_dp)),
                "pv": str(quantize_price(r.pv, _CFG.price_dp)),
            }
            for r in res.pv_table
        ],
    }
    manifest = RunManifest.build(
        input_hash=sha256_canonical(req.model_dump(mode="json")),
        output_hash=sha256_canonical(out),
        engine="reference",
    )
    record_run(
        endpoint="/v1/price",
        engine="reference",
        n_items=1,
        n_errors=0,
        input_hash=manifest.input_hash,
        output_hash=manifest.output_hash,
        code_version=manifest.code_version,
    )
    return {
        **out,
        "manifest": {
            "input_hash": manifest.input_hash,
            "output_hash": manifest.output_hash,
            "code_version": manifest.code_version,
        },
    }


@app.post("/v1/yield", dependencies=[Depends(_verify_api_key)])
def yield_endpoint(req: YieldRequest) -> dict[str, Any]:
    """Solve yield from clean price using bracketed Brent."""
    ts = req.term_sheet.to_domain()
    cal = _resolve_calendar(ts.calendar)
    cp = parse_decimal(req.clean_price, "clean_price")
    res = yield_from_price(ts, req.settlement_date, cp, calendar=cal, config=_CFG)
    out = {
        "yield": str(quantize_rate(res.yield_decimal, _CFG.rate_dp)),
        "iterations": res.iterations,
        "residual": str(res.residual),
        "price_check": str(quantize_price(res.price_check, _CFG.price_dp)),
    }
    manifest = RunManifest.build(
        input_hash=sha256_canonical(req.model_dump(mode="json")),
        output_hash=sha256_canonical(out),
        engine="reference",
    )
    record_run(
        endpoint="/v1/yield",
        engine="reference",
        n_items=1,
        n_errors=0,
        input_hash=manifest.input_hash,
        output_hash=manifest.output_hash,
        code_version=manifest.code_version,
    )
    return {
        **out,
        "manifest": {
            "input_hash": manifest.input_hash,
            "output_hash": manifest.output_hash,
            "code_version": manifest.code_version,
        },
    }


@app.post("/v1/price/curve", dependencies=[Depends(_verify_api_key)])
def price_curve_endpoint(req: CurvePriceRequest) -> dict[str, Any]:
    """Price a bond against a zero curve with optional z-spread."""
    ts = req.term_sheet.to_domain()
    cal = _resolve_calendar(ts.calendar)
    curve = _curve_from_ref(req.curve)
    z = parse_decimal(req.z_spread, "z_spread")
    res = price_from_curve(ts, req.settlement_date, curve, z_spread=z, calendar=cal)
    out = {
        "clean_price": str(quantize_price(res.clean_price, _CFG.price_dp)),
        "dirty_price": str(quantize_price(res.dirty_price, _CFG.price_dp)),
        "accrued_interest": str(quantize_price(res.accrued_interest, _CFG.price_dp)),
        "accrual_days": res.accrual_days,
        "pv_table": [
            {
                "date": r.payment_date.isoformat(),
                "amount": str(quantize_price(r.amount, _CFG.price_dp)),
                "t": str(quantize_rate(r.t_years, _CFG.price_dp)),
                "df": str(quantize_rate(r.df, _CFG.rate_dp)),
                "pv": str(quantize_price(r.pv, _CFG.price_dp)),
            }
            for r in res.pv_table
        ],
    }
    manifest = RunManifest.build(
        input_hash=sha256_canonical(req.model_dump(mode="json")),
        output_hash=sha256_canonical(out),
        engine="reference",
    )
    record_run(
        endpoint="/v1/price/curve",
        engine="reference",
        n_items=1,
        n_errors=0,
        input_hash=manifest.input_hash,
        output_hash=manifest.output_hash,
        code_version=manifest.code_version,
    )
    return out


@app.post("/v1/spread", dependencies=[Depends(_verify_api_key)])
def spread_endpoint(req: SpreadRequest) -> dict[str, Any]:
    """Solve z-spread from clean price over a zero curve."""
    ts = req.term_sheet.to_domain()
    cal = _resolve_calendar(ts.calendar)
    curve = _curve_from_ref(req.curve)
    cp = parse_decimal(req.clean_price, "clean_price")
    res = z_spread_from_price(ts, req.settlement_date, curve, cp, calendar=cal, config=_CFG)
    out = {
        "z_spread": str(quantize_rate(res.z_spread, _CFG.rate_dp)),
        "residual": str(res.residual),
    }
    manifest = RunManifest.build(
        input_hash=sha256_canonical(req.model_dump(mode="json")),
        output_hash=sha256_canonical(out),
        engine="reference",
    )
    record_run(
        endpoint="/v1/spread",
        engine="reference",
        n_items=1,
        n_errors=0,
        input_hash=manifest.input_hash,
        output_hash=manifest.output_hash,
        code_version=manifest.code_version,
    )
    return out


def _serialize_batch_response(endpoint: str, res: BatchResult) -> dict[str, Any]:
    """Record batch manifest to SQLite and format REST batch response."""
    record_run(
        endpoint=endpoint,
        engine=res.manifest.engine,
        n_items=res.n_items,
        n_errors=res.n_errors,
        input_hash=res.manifest.input_hash,
        output_hash=res.manifest.output_hash,
        code_version=res.manifest.code_version,
    )
    return {
        "status": res.status,
        "n_items": res.n_items,
        "n_errors": res.n_errors,
        "results": [
            {
                "index": r.index,
                "clean_price": str(r.clean_price),
                "dirty_price": str(r.dirty_price),
                "accrued_interest": str(r.accrued_interest),
                "yield": str(r.yield_decimal) if r.yield_decimal is not None else None,
                "z_spread": str(r.z_spread) if r.z_spread is not None else None,
                "macaulay_duration": str(r.macaulay_duration),
                "modified_duration": str(r.modified_duration),
                "convexity": str(r.convexity),
                "dv01": str(r.dv01),
            }
            for r in res.results
        ],
        "errors": [{"index": e.index, "code": e.code, "message": e.message} for e in res.errors],
        "manifest": {
            "input_hash": res.manifest.input_hash,
            "output_hash": res.manifest.output_hash,
            "engine": res.manifest.engine,
            "workers": res.manifest.workers,
            "fallback_count": res.manifest.fallback_count,
            "code_version": res.manifest.code_version,
        },
    }


def _extract_csv_payload(content_type: str, body: bytes) -> str:
    """Extract UTF-8 CSV text from text/csv or multipart/form-data request bodies."""
    ct_lower = content_type.lower()
    if "multipart/form-data" in ct_lower:
        raw_msg = (
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1") + body
        )
        msg = BytesParser(policy=email_default).parsebytes(raw_msg)
        if not msg.is_multipart():
            raise ValidationError("INVALID_TERM_SHEET", "Malformed multipart/form-data payload.")
        for part in msg.iter_parts():
            disp = part.get_content_disposition()
            if disp == "form-data":
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    return payload.decode("utf-8")
        raise ValidationError("INVALID_TERM_SHEET", "No CSV file part found in multipart upload.")
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("INVALID_TERM_SHEET", "CSV body must be valid UTF-8.") from exc


@app.post("/v1/batch", dependencies=[Depends(_verify_api_key)])
def batch_endpoint(req: BatchRequest) -> dict[str, Any]:
    """Run deterministic JSON batch pricing (capped at max_json_batch_rows)."""
    if len(req.items) > _CFG.max_json_batch_rows:
        raise ValidationError(
            code="PAYLOAD_TOO_LARGE",
            message=f"JSON batch exceeds max_json_batch_rows ({_CFG.max_json_batch_rows}).",
        )
    items: list[BatchItem | Exception] = []
    cal_names: set[str] = set()
    for it in req.items:
        try:
            ts = it.term_sheet.to_domain()
            _resolve_calendar(ts.calendar)
            cal_names.add(ts.calendar.strip().upper())
            y_dec = parse_decimal(it.yield_str, "yield") if it.yield_str is not None else None
            p_dec = parse_decimal(it.clean_price, "clean_price") if it.clean_price else None
            items.append(BatchItem(ts, it.settlement_date, yield_decimal=y_dec, clean_price=p_dec))
        except YieldForgeError as exc:
            items.append(exc)

    if len(cal_names) > 1:
        raise ValidationError(
            code="UNSUPPORTED_CONVENTION",
            message="Batch items must share a single calendar convention.",
            details={"calendars": sorted(cal_names)},
        )
    cal = _resolve_calendar(next(iter(cal_names))) if cal_names else WEEKENDS_ONLY
    curve = _curve_from_ref(req.curve) if req.curve is not None else None
    z_dec = parse_decimal(req.z_spread, "z_spread")
    res = run_batch(
        items,
        engine=req.engine,
        workers=req.workers,
        calendar=cal,
        config=_CFG,
        curve=curve,
        z_spread=z_dec,
    )
    return _serialize_batch_response("/v1/batch", res)


@app.post("/v1/batch/csv", dependencies=[Depends(_verify_api_key)])
async def batch_csv_endpoint(
    request: Request,
    engine: Annotated[EngineType, Query()] = EngineType.FAST,
    workers: Annotated[int, Query(ge=1, le=32)] = 1,
) -> dict[str, Any]:
    """Run deterministic batch pricing from text/csv or multipart/form-data CSV upload."""
    body = await request.body()
    csv_text = _extract_csv_payload(request.headers.get("content-type", "text/csv"), body)
    items = load_bonds_csv_text(csv_text, max_rows=_CFG.max_json_batch_rows)
    cal_names = {
        it.term_sheet.calendar.strip().upper() for it in items if isinstance(it, BatchItem)
    }
    for name in cal_names:
        _resolve_calendar(name)
    if len(cal_names) > 1:
        raise ValidationError(
            code="UNSUPPORTED_CONVENTION",
            message="Batch items must share a single calendar convention.",
            details={"calendars": sorted(cal_names)},
        )
    cal = _resolve_calendar(next(iter(cal_names))) if cal_names else WEEKENDS_ONLY
    res = run_batch(items, engine=engine, workers=workers, calendar=cal, config=_CFG)
    return _serialize_batch_response("/v1/batch/csv", res)


@app.post("/v1/batch/verify", dependencies=[Depends(_verify_api_key)])
def batch_verify_endpoint(req: BatchRequest) -> dict[str, Any]:
    """Compare reference vs fast engine on a sample batch."""
    if len(req.items) > _CFG.max_json_batch_rows:
        raise ValidationError(
            code="PAYLOAD_TOO_LARGE",
            message=f"Verify batch exceeds max_json_batch_rows ({_CFG.max_json_batch_rows}).",
        )
    pairs = []
    cal_names: set[str] = set()
    for it in req.items:
        ts = it.term_sheet.to_domain()
        _resolve_calendar(ts.calendar)
        cal_names.add(ts.calendar.strip().upper())
        if it.yield_str is None:
            raise ValidationError("INVALID_TERM_SHEET", "verify requires yield per item.")
        pairs.append((ts, it.settlement_date, parse_decimal(it.yield_str, "yield")))
    if len(cal_names) > 1:
        raise ValidationError(
            code="UNSUPPORTED_CONVENTION",
            message="Verify batch items must share a single calendar convention.",
            details={"calendars": sorted(cal_names)},
        )
    cal = _resolve_calendar(next(iter(cal_names))) if cal_names else WEEKENDS_ONLY
    report = verify_parity_yield(
        pairs,
        ref_clean_pricer=lambda ts, s, y: price_bond(ts, s, y, calendar=cal).clean_price,
        tolerance=_CFG.fast_parity_rel_tol,
        calendar=cal,
    )
    return {
        "max_rel_error": str(report.max_rel_error),
        "p99_rel_error": str(report.p99_rel_error),
        "worst_item": report.worst_item,
        "tolerance": str(report.tolerance),
        "passed": report.passed,
    }


@app.post("/v1/demand/elasticity", dependencies=[Depends(_verify_api_key)])
def demand_endpoint(req: DemandRequest) -> dict[str, Any]:
    """Estimate demand curve, log-log elasticity with bootstrap CI, and cut-off allotment."""
    ts = req.term_sheet.to_domain()
    cal = _resolve_calendar(ts.calendar)
    bids = [
        Bid(
            bid_yield=parse_decimal(b.bid_yield, "bid_yield"),
            quantity=parse_decimal(b.quantity, "quantity"),
        )
        for b in req.bids
    ]
    target = parse_decimal(req.target_size, "target_size")
    priced = price_bids(ts, req.settlement_date, bids, calendar=cal)
    d_curve = build_demand_curve(priced)
    fit = fit_elasticity(d_curve)
    ci = (
        bootstrap_elasticity_ci(
            priced,
            seed=req.seed,
            n_bootstrap=req.n_bootstrap,
            confidence=float(req.confidence),
        )
        if fit.epsilon is not None
        else None
    )
    arc = compute_arc_elasticity(d_curve)
    cutoff = compute_cutoff(priced, target)
    sens = compute_demand_sensitivity(ts, req.settlement_date, priced, cutoff, fit, calendar=cal)

    out = {
        "demand_curve": [
            {
                "price": str(quantize_price(pt.price, _CFG.price_dp)),
                "yield": str(quantize_rate(pt.yield_decimal, _CFG.rate_dp)),
                "cumulative_quantity": str(quantize_price(pt.cumulative_quantity, _CFG.price_dp)),
            }
            for pt in d_curve
        ],
        "elasticity": {
            "epsilon": str(fit.epsilon) if fit.epsilon is not None else None,
            "ci_low": str(ci.ci_low) if ci and ci.ci_low is not None else None,
            "ci_high": str(ci.ci_high) if ci and ci.ci_high is not None else None,
            "std_err": str(fit.std_err) if fit.std_err is not None else None,
            "r_squared": str(fit.r_squared) if fit.r_squared is not None else None,
            "n_points": fit.n_points,
            "fit_warning": fit.fit_warning,
        },
        "local_elasticity": [
            {
                "price_from": str(quantize_price(row.price_from, _CFG.price_dp)),
                "price_to": str(quantize_price(row.price_to, _CFG.price_dp)),
                "arc_elasticity": str(row.arc_elasticity),
            }
            for row in arc
        ],
        "cutoff": {
            "yield": str(quantize_rate(cutoff.cutoff_yield, _CFG.rate_dp)),
            "price": str(quantize_price(cutoff.cutoff_price, _CFG.price_dp)),
            "oversubscription": str(quantize_price(cutoff.oversubscription, _CFG.price_dp)),
            "wa_allotment_yield": str(quantize_rate(cutoff.wa_allotment_yield, _CFG.rate_dp)),
            "proceeds": str(quantize_price(cutoff.proceeds, _CFG.price_dp)),
            "allotted": str(quantize_price(cutoff.allotted, _CFG.price_dp)),
            "insufficient_demand": cutoff.insufficient_demand,
        },
        "sensitivity": {
            "delta_demand_per_bp": str(quantize_price(sens.delta_demand_per_bp, _CFG.price_dp)),
            "delta_demand_per_bp_model": (
                str(quantize_price(sens.delta_demand_per_bp_model, _CFG.price_dp))
                if sens.delta_demand_per_bp_model is not None
                else None
            ),
        },
    }
    manifest = RunManifest.build(
        input_hash=sha256_canonical(req.model_dump(mode="json")),
        output_hash=sha256_canonical(out),
        engine="reference",
    )
    record_run(
        endpoint="/v1/demand/elasticity",
        engine="reference",
        n_items=len(bids),
        n_errors=0,
        input_hash=manifest.input_hash,
        output_hash=manifest.output_hash,
        code_version=manifest.code_version,
    )
    return {
        **out,
        "manifest": {
            "input_hash": manifest.input_hash,
            "output_hash": manifest.output_hash,
            "code_version": manifest.code_version,
        },
    }


@app.get("/v1/runs", dependencies=[Depends(_verify_api_key)])
def list_runs_endpoint(limit: Annotated[int, Query(ge=1, le=200)] = 20) -> dict[str, Any]:
    """List recent SQLite-persisted run manifests."""
    rows = list_runs(limit=limit)
    return {
        "runs": [
            {
                "run_id": r.run_id,
                "created_at": r.created_at,
                "endpoint": r.endpoint,
                "engine": r.engine,
                "n_items": r.n_items,
                "n_errors": r.n_errors,
                "input_hash": r.input_hash,
                "output_hash": r.output_hash,
                "code_version": r.code_version,
            }
            for r in rows
        ]
    }


@app.get("/v1/runs/{run_id}", dependencies=[Depends(_verify_api_key)])
def get_run_endpoint(run_id: str) -> dict[str, Any]:
    """Fetch a single SQLite-persisted run manifest by run_id."""
    row = get_run(run_id)
    if row is None:
        raise ValidationError(
            code="NOT_FOUND",
            message=f"Run manifest {run_id!r} not found.",
            details={"run_id": run_id},
        )
    return {
        "run_id": row.run_id,
        "created_at": row.created_at,
        "endpoint": row.endpoint,
        "engine": row.engine,
        "n_items": row.n_items,
        "n_errors": row.n_errors,
        "input_hash": row.input_hash,
        "output_hash": row.output_hash,
        "code_version": row.code_version,
    }
