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

## Development Commands

- `make test` — run unit, golden, and invariant test suites
- `make test-full` — run full suite including property-based and statistical tests
- `make lint` — run `ruff check` and `ruff format --check`
- `make typecheck` — run `mypy --strict`
- `make bench` — run performance benchmark suite
- `make serve` — start FastAPI server (`--workers 1`)

## Status

Phase 0 foundation skeleton.
