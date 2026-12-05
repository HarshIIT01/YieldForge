# YieldForge

Deterministic, high-throughput, auditable bond pricing engine and primary-issuance demand-elasticity analyzer for the Yubi Engineering Campus Challenge (Problem 1).

## Architecture Flow

```
Interfaces (CLI / FastAPI REST / Static UI)
  └─▶ Application Services (manifest, batching, SQLite WAL persistence)
        ├─▶ Pure Domain & Engines (dates/, curves/, demand/, pricing/ [Decimal])
        └─▶ Vectorized Fast Path (fast/ [NumPy float64], parity-tested)
```

## Quick Start

```bash
make run
```

### Docker (PowerShell / cross-platform)

```powershell
docker build -t yieldforge:local .
docker run --rm yieldforge:local
```

To run the test, lint, and typecheck suite inside the container:

```powershell
docker run --rm yieldforge:local sh -c "ruff check src tests && ruff format --check src tests && mypy --strict src tests && pytest -o cache_dir=/tmp/.pytest_cache"
```

## Development Commands

- `make test` — run unit, golden, and invariant test suites
- `make test-full` — run full suite including property-based and statistical tests
- `make lint` — run `ruff check` and `ruff format --check`
- `make typecheck` — run `mypy --strict`
- `make bench` — run performance benchmark suite
- `make serve` — start FastAPI server (`--workers 1`)

## Status

Phase 0 foundation skeleton.
