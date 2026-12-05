# YieldForge

Deterministic, high-throughput, auditable bond pricing engine and primary-issuance demand-elasticity analyzer for the Yubi Engineering Campus Challenge (**Problem 1 – High-Precision Bond Pricing Engine**).

## Architecture Flow

```
Interfaces (CLI demo / FastAPI REST /v1/*)
  └─▶ Application Services (run manifest, spawn ProcessPoolExecutor, incremental SHA-256)
        ├─▶ Pure Domain & Reference Engine (dates/, curves/, demand/, pricing/ [Decimal prec=40])
        └─▶ Vectorized Fast Path (fast/ [NumPy float64 + np.add.reduceat], parity-tested)
```

## Quick Start (One-Command Execution)

**Docker (Linux / macOS):**
```bash
docker build -t yieldforge:local . && docker run --rm yieldforge:local
```

**Docker (Windows PowerShell):**
```powershell
docker build -t yieldforge:local . ; if ($?) { docker run --rm yieldforge:local }
```

**Local Python (if Python 3.12 + dependencies are installed):**
```bash
make run
```

To run lint, typecheck, tests, and benchmarks inside the container:

```powershell
docker run --rm yieldforge:local sh -c "ruff check src tests && ruff format --check src tests && mypy --strict src tests && pytest -o cache_dir=/tmp/.pytest_cache"
```

## Limitations

- **Interfaces:** Interface is **CLI + FastAPI REST/OpenAPI only** (static HTML UI, multipart CSV upload route, and SQLite persistence are not implemented).
- **Elasticity model:** Constant-elasticity $\ln D(P) = a - \varepsilon \ln P$ is an approximation; finite bid-book staircases violate OLS independence, so bootstrap CIs are approximate.
- **Calendars & conventions:** Bundled holidays are `SYNTHETIC` samples only; US-NASD 30/360 Feb EOM and ex-coupon periods are not implemented.
- **API auth:** Single-tenant demo (`YF_API_KEY` optional, Uvicorn `--workers 1`).
