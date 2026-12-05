# PHASE 4 REPORT (Yield-Based Fast Engine & Batch)

**Implemented:**
- `src/yieldforge/io/canonical.py` (`canonical_dumps`, `sha256_canonical`, `IncrementalHasher`).
- `src/yieldforge/fast/packing.py` (`PackedBatch`, `pack_bonds` with zero-length segment guard before `np.add.reduceat`).
- `src/yieldforge/fast/batch_engine.py` (`FastBatchOutputs`, `price_batch_yield`, `solve_yield_batch` using safeguarded bisection+Newton + per-row verification + reference fallback flags per ADR-015).
- `src/yieldforge/fast/parity.py` (`ParityReport`, `verify_parity_yield`).
- `src/yieldforge/services/manifest.py` (`RunManifest`), `src/yieldforge/services/batch_service.py` (`run_batch` with `spawn` `ProcessPoolExecutor`, per-row error isolation, incremental `output_hash`, reference Brent fallback).
- Tests: `tests/differential/test_fast_parity.py` (100k yield→price parity, 500 price→yield parity, 0-cashflow `reduceat` guard), `tests/invariants/test_determinism.py` (`workers=1` vs `workers=4`, cross-process), `tests/adversarial/test_batch_adversarial.py`, `tests/unit/test_import_matrix.py`.

**Tests:**
- `7 passed, 0 failed, 0 skipped, 0 xfailed` (`86.56s`) on Phase 4 suite.
- Measured 100k parity (`PARITY_100K`): `max_rel_error = 6.358e-15`, `p99_rel_error = 2.950e-15`, `worst_item = 6833` (tolerance `1e-9`).

**Gate commands run (inside `yieldforge:local` container):**
- `ruff check src tests` → `All checks passed!`
- `ruff format --check src tests` → `53 files already formatted`
- `mypy --strict src tests` → `Success: no issues found in 53 source files`
- `pytest -s -o cache_dir=/tmp/.pytest_cache tests/unit/test_import_matrix.py tests/invariants/test_determinism.py tests/adversarial/test_batch_adversarial.py tests/differential/test_fast_parity.py` → `7 passed in 86.56s`

**Deviations/ADRs:**
- Phase 4 (yield-based) executed before Phase 3 per priority order; curve mode will be added to batch in Phase 3.
- `YieldForgeError.__reduce__` added in `src/yieldforge/errors.py` for `spawn` pickling.

**AI-error incidents logged:**
- `1` new incident (`Incident 5` in `docs/AI_AUDIT_LOG.md`: `YieldForgeError` missing `__reduce__` for `spawn` `ProcessPoolExecutor`).

**Unverified / known gaps:**
- Curve mode in batch (`z_spread` / `CurveRef`) deferred to Phase 3.

**Next:**
- Phase 3 — Zero curves, interpolation, z-spread, curve pricing, and batch curve mode.
