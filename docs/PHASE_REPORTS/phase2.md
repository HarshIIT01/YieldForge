# PHASE 2 REPORT

**Implemented:**
- `src/yieldforge/pricing/cashflows.py` (`build_cashflows`).
- `src/yieldforge/pricing/accrued.py` (`validate_settlement_date`, `compute_accrued_interest` per ADR-004 & ADR-018).
- `src/yieldforge/pricing/discount.py` (`PVRow`, `discount_from_yield` with periodic compounding `(1 + y/f)^(-f * tau)` per ADR-004).
- `src/yieldforge/pricing/risk.py` (`RiskMetrics`, `compute_risk_metrics` — analytic Macaulay duration, modified duration, convexity, DV01).
- `src/yieldforge/pricing/solver.py` (`BrentResult`, `find_bracket`, `solve_brent` — bracketed Brent in `Decimal`, typed `SOLVER_NO_BRACKET` / `SOLVER_NO_CONVERGENCE`).
- `src/yieldforge/pricing/reference.py` (`PricingResult`, `YieldSolveResult`, `price_bond`, `yield_from_price`).
- Tests: `tests/golden/test_pricing_golden.py` (zero-coupon, par identity C-05, one-period, ICMA street formula `w + k - 1` reduction, yield solve), `tests/invariants/test_pricing_invariants.py` (C-04, C-06, C-07 finite-difference match, C-03 10,000-bond Decimal round-trip), `tests/adversarial/test_pricing_adversarial.py`, `tests/unit/test_no_float_in_reference.py`.

**Tests:**
- `181 passed, 0 failed, 0 skipped, 0 xfailed` (`116.68s`), `92%` combined branch+line coverage on `dates/` + `domain/` + `pricing/`.

**Gate commands run (inside `yieldforge:local` container):**
- `ruff check src tests` → `All checks passed!`
- `ruff format --check src tests` → `43 files already formatted`
- `mypy --strict src tests` → `Success: no issues found in 43 source files`
- `pytest -o cache_dir=/tmp/.pytest_cache --cov=src/yieldforge/dates --cov=src/yieldforge/domain --cov=src/yieldforge/pricing --cov-report=term-missing` → `181 passed in 116.68s`

**Deviations/ADRs:**
- None.

**AI-error incidents logged:**
- `0` new incidents in Phase 2 (`4` cumulative in `docs/AI_AUDIT_LOG.md`).

**Unverified / known gaps:**
- `yieldforge:local` image itself was not rebuilt since Phase 0; tests ran by mounting the workspace into `yieldforge:local`.

**Next:**
- Phase 4 (yield-based): fast NumPy engine (`fast/`), batch service, canonical JSON + incremental output hash, determinism, parity vs reference, tag `submittable-1`.
