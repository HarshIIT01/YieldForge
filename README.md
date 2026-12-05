# YieldForge

Deterministic, high-throughput, auditable bond pricing engine and primary-issuance demand-elasticity analyzer for the Yubi Engineering Campus Challenge (**Problem 1 – High-Precision Bond Pricing Engine**).

## Architecture Flow

```
Interfaces (CLI demo / FastAPI REST /v1/* / Fixed-Income Terminal UI)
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

## Deployment (REST API via Docker Compose)

Deploy the FastAPI service (`--workers 1`) on port `8000`:

```powershell
docker compose up -d --build
```

Then open **`http://127.0.0.1:8000/`** (Web UI), **`http://127.0.0.1:8000/docs`** (Swagger UI), or **`http://127.0.0.1:8000/health`**. Stop with `docker compose down`.

## Data Sources

`data/sample/` contains real U.S. government open-data datasets (`api.fiscaldata.treasury.gov` Notes/Bonds & auction tranches, `home.treasury.gov` 2025-12-31 yield curve, `opm.gov` 2025–2026 Federal holidays). See `data/sample/README.md`.

## Limitations

- **Elasticity model & public auction data:** Constant-elasticity $\ln D(P) = a - \varepsilon \ln P$ is a parametric approximation; finite bid-book staircases violate OLS independence, so bootstrap CIs are approximate. Note that `bidbook.csv` contains 3 published auction summary tranches (`low_yield`, `avg_med_yield`, `high_yield`), as individual investor tickets are not publicly disclosed.
- **API deployment & auth:** Single-tenant demo (Uvicorn `--workers 1`, `X-API-Key` auth when `YF_API_KEY` is set, 600 rpm/IP rate limit, HTTP security headers, and permanent SQLite run-manifest audit log at `out/yieldforge_runs.sqlite3`).
- **Batch CSV structures:** `POST /v1/batch/csv` supports `FIXED` and `ZERO` structures; `STEPPED` and `AMORTIZING` schedules use JSON `/v1/batch`.
