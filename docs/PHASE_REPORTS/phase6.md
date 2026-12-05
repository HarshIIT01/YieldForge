# PHASE 6 REPORT (Minimal CLI Demo & REST API)

**Implemented:**
- `scripts/generate_sample_data.py` + `data/sample/{bonds.csv,curve.csv,bidbook.csv,bidbook.truth.json,holidays_sample.csv,README.md}` (1,000 synthetic bonds, Nelson-Siegel synthetic curve, Pareto synthetic bid book, sample holidays).
- `src/yieldforge/io/loaders.py` (`load_bonds_csv`, `load_curve_csv`, `load_bidbook_csv`, `sanitize_csv_cell` covering `= + - @ \t \r`).
- `src/yieldforge/cli/demo.py` (`run_demo` pipeline writing `./out/demo_summary.json` and `./out/batch_results.csv` and printing PASS/FAIL summary).
- `src/yieldforge/api/{schemas,app}.py` (`GET /health`, `GET /v1/conventions`, `POST /v1/schedule`, `POST /v1/price`, `POST /v1/yield`, `POST /v1/price/curve`, `POST /v1/spread`, `POST /v1/batch`, `POST /v1/batch/verify`, `POST /v1/demand/elasticity`; `extra="forbid"`, optional `X-API-Key`).
- Tests: `tests/integration/test_api_and_cli.py`, `tests/unit/test_phase0_smoke.py`.

**Tests:**
- `9 passed, 0 failed, 0 skipped, 0 xfailed` (`5.01s`).
- `python -m yieldforge.cli.main`:
  - `[PASS] batch_parity` (`max_rel_error=4.653e-15`, `p99=3.130e-15`)
  - `[PASS] determinism_w1_eq_w2` (`output_hash: sha256:33677b3a8a06fe2f5f000b6e083c31568ce90343a65deb9df8bb13c8bb6cd4ee`)
  - `[PASS] curve_zspread_roundtrip`
  - `[PASS] demand_elasticity_cutoff` (`eps=2.47788812135`, `cutoff_yield=0.010000`)

**Gate commands run (inside `yieldforge:local` container):**
- `ruff check src tests scripts` → `All checks passed!`
- `ruff format --check src tests scripts` → `67 files already formatted`
- `mypy --strict src tests` → `Success: no issues found in 66 source files`
- `pytest -x -q -o cache_dir=/tmp/.pytest_cache tests/unit/test_phase0_smoke.py tests/integration/test_api_and_cli.py` → `9 passed in 5.01s`
- `python -m yieldforge.cli.main` → exit `0`

**Deviations/ADRs:**
- Phase 6 minimal scope per priority order: static HTML UI, multipart CSV upload route, and SQLite persistence deferred.

**AI-error incidents logged:**
- `0` new incidents (`6` cumulative in `docs/AI_AUDIT_LOG.md`).

**Unverified / known gaps:**
- Static UI (`ui/static/`), multipart CSV `/v1/batch` streaming, and SQLite persistence (`storage/`) not implemented in minimal Phase 6.

**Next:**
- Phase 7 — Real hardware benchmarks (`benchmarks/bench_engine.py`), profiling, `pip-audit`, secret scan; then Phase 8 (`README.md`, `SUBMISSION.md`, `scripts/verify_submission.py`).
