"""Central configuration and named numerical tolerances for YieldForge."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import os


@dataclass(frozen=True, slots=True)
class EngineConfig:
    """Immutable configuration for pricing, solvers, and batch limits.

    Attributes:
        decimal_precision: Significant digits for Decimal localcontext (>= 40).
        price_dp: Output rounding decimal places for price fields.
        rate_dp: Output rounding decimal places for yield/rate/spread fields.
        solver_tol: Absolute price/residual tolerance for Brent root-finding.
        solver_max_iter: Maximum Brent iterations before raising SOLVER_NO_CONVERGENCE.
        fast_parity_rel_tol: Target maximum relative error between fast and reference engines.
        max_json_body_bytes: Maximum JSON request body size in bytes (10 MB default).
        max_json_batch_rows: Maximum rows in a JSON /v1/batch request (10,000 default).
        max_csv_batch_rows: Maximum rows in a streamed CSV /v1/batch request (1,000,000 default).
        max_csv_batch_bytes: Maximum CSV upload size in bytes (500 MB default).
        batch_chunk_size: Number of rows per batch processing chunk.
        max_periods_per_bond: Schedule explosion guard (12 * 100 years).
        bootstrap_default_n: Default bootstrap resamples for elasticity CIs.
        bootstrap_max_n: Upper bound on bootstrap resamples per request.
        rate_limit_rpm: Per-IP sliding-window request limit per minute on /v1/*.
        request_timeout_s: Per-request timeout in seconds for /v1/* endpoints.
    """

    decimal_precision: int = 40
    price_dp: int = 8
    rate_dp: int = 12
    # 1e-12 price units per 100 face leaves >= 2 orders of magnitude margin for C-03 (1e-10).
    solver_tol: Decimal = Decimal("1e-12")
    solver_max_iter: int = 200
    # Float64 machine epsilon is ~2.2e-16; 1e-9 bounds accumulated discounting rounding.
    fast_parity_rel_tol: float = 1e-9
    max_json_body_bytes: int = 10 * 1024 * 1024
    max_json_batch_rows: int = 10_000
    max_csv_batch_rows: int = 1_000_000
    max_csv_batch_bytes: int = 500 * 1024 * 1024
    batch_chunk_size: int = 10_000
    max_periods_per_bond: int = 1_200
    bootstrap_default_n: int = 1_000
    bootstrap_max_n: int = 10_000
    rate_limit_rpm: int = 600
    request_timeout_s: float = 30.0


def load_config() -> EngineConfig:
    """Load EngineConfig with environment overrides.

    Returns:
        Frozen EngineConfig instance.
    """
    max_json_rows = int(os.environ.get("YF_MAX_JSON_BATCH_ROWS", "10000"))
    max_csv_rows = int(os.environ.get("YF_MAX_CSV_BATCH_ROWS", "1000000"))
    rate_limit_rpm = int(os.environ.get("YF_RATE_LIMIT_RPM", "600"))
    request_timeout_s = float(os.environ.get("YF_REQUEST_TIMEOUT_S", "30.0"))
    return EngineConfig(
        max_json_batch_rows=max_json_rows,
        max_csv_batch_rows=max_csv_rows,
        rate_limit_rpm=rate_limit_rpm,
        request_timeout_s=request_timeout_s,
    )
