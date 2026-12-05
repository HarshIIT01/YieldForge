# DEFENSE_NOTES.md — Live Technical Defense Preparation

## 1. Module-by-Module 5-Line Explanations

### `domain/` (`enums.py`, `models.py`)
- Defines immutable (`frozen=True, slots=True`) `TermSheet`, `Period`, `CashFlow`, `StepCoupon`, and `AmortizationItem` dataclasses.
- Enforces domain invariants at construction (`face_value > 0`, `issue_date < maturity_date`, `ZERO` requires `coupon_rate == 0`, date bounds 1900–2200).
- Zero I/O, zero pricing logic, zero external dependencies beyond stdlib.

### `dates/` (`eom.py`, `calendar.py`, `business_day.py`, `daycount.py`, `schedule.py`)
- Computes unadjusted accrual grids directly from `anchor ± i·m` months (`add_months`), preventing month-end drift across Feb/30-day months.
- Implements all 6 day-count conventions (`ACT_365F`, `ACT_360`, `THIRTY_360_BOND`, `THIRTY_E_30`, `ACT_ACT_ISDA`, `ACT_ACT_ICMA`).
- `ACT_ACT_ICMA` splits multi-period intervals at schedule boundaries using each period's own `quasi_periods` (ADR-022).
- Adjusts payment dates via `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`, or `UNADJUSTED` against weekends + user CSV holidays.

### `pricing/` (`cashflows.py`, `accrued.py`, `discount.py`, `risk.py`, `solver.py`, `reference.py`)
- Authoritative `Decimal` (`prec=40`, `ROUND_HALF_EVEN` via `localcontext()`) reference engine; AST-tested for zero `float` usage.
- Discounts via periodic compounding `(1 + y/f)^(-f * tau)` (ADR-004), which reduces exactly to `w + k - 1` for regular ICMA periods.
- Solves `clean_price -> yield` via a custom bracketed Brent root-finder (`SOLVER_NO_BRACKET` / `SOLVER_NO_CONVERGENCE`).
- Computes analytic Macaulay duration, modified duration, convexity, and DV01, verified against central finite differences.

### `curves/` (`zero_curve.py`, `interpolation.py`, `spread.py`)
- Models continuously compounded zero curves with `LINEAR_ZERO` and `LOGLINEAR_DF` interpolation and `DF(0) = 1`.
- Enforces `CURVE_EXTRAPOLATION_LIMIT` by default unless `flat_extrapolation=True` (ADR-012).
- Anchors tenors at `curve.as_of` (`ACT_365F`) and discounts future cash flows via `DF(t_k) / DF(t_settle) * exp(-z * dt)` (ADR-017).

### `fast/` (`packing.py`, `batch_engine.py`, `parity.py`)
- Packs Python schedules into contiguous `np.float64` arrays and guards zero-length segments before `np.add.reduceat`.
- Vectorizes yield→price discounting (`~3M` bonds/s discount-only; `~4k` bonds/s end-to-end) and safeguarded bisection+Newton price→yield with reference Brent fallback (ADR-015).
- Parity-tested against the `Decimal` reference engine on 100,000 random bonds (`max_rel_error = 6.358e-15`).

### `demand/` (`bookbuild.py`, `elasticity.py`, `bootstrap.py`, `cutoff.py`)
- Converts `(bid_yield, quantity)` books into clean prices via the reference engine and builds non-increasing cumulative demand `D(P)`.
- Fits `ln D = a - ε ln P` via `np.linalg.lstsq`, returning `DEGENERATE_FIT` warning (HTTP 200) if `< 3` points or `ε̂ ≤ 0` (ADR-014).
- Computes percentile CIs via `PCG64(seed)` bootstrap over bids and uniform-price pro-rata cut-off allotments (ADR-013).

### `services/` & `io/` (`batch_service.py`, `manifest.py`, `canonical.py`, `loaders.py`)
- `batch_service.py` orchestrates index-ordered chunks across a `spawn` `ProcessPoolExecutor` with per-row error isolation.
- `canonical.py` serializes `Decimal` as strings with sorted keys and computes incremental SHA-256 `output_hash` (worker-count independent).

### `api/` & `cli/` (`app.py`, `schemas.py`, `demo.py`, `main.py`)
- FastAPI REST API (`/v1/*`) with strict `extra="forbid"` Pydantic v2 models, plain `def` routes (threadpool), and optional `X-API-Key`.
- One-command CLI demo runs sample batch parity, determinism, curve/z-spread, and elasticity checks in < 5 seconds.

---

## 2. Likely Questions & Short Answers

1. **Why two engines instead of just Decimal or just NumPy?**  
   `Decimal(40)` guarantees exact financial identities (`dirty = clean + accrued`, `dirty = Σ PV`) without float drift; NumPy gives vectorized throughput. Parity tests (`6.358e-15` max rel error on 100k bonds) prove they agree.
2. **Why is end-to-end throughput ~4k bonds/s when discounting is ~3M bonds/s?**  
   `cProfile` (`5k` bonds) proves `pack_bonds` (`2.4266 s`, pure Python schedule generation + `Decimal` DCF/`localcontext()`) is >99% of runtime, while `price_batch_yield` is `< 2 ms`.
3. **Why `anchor ± i·m` instead of iterative month stepping?**  
   Iterative stepping drifts permanently when passing through Feb 28 or 30-day months (e.g. Aug 31 → Feb 28 → Aug 28 instead of Aug 31). Direct `anchor ± i·m` prevents drift.
4. **How do you guarantee `workers=1` and `workers=4` give identical `output_hash`?**  
   Floating-point reductions (`np.add.reduceat`) happen *within* each bond only, chunks are merged strictly by input `index`, and `Decimal` outputs are quantized identically.
5. **What are the limitations of the elasticity model?**  
   Constant-elasticity `ln D = a - ε ln P` is a parametric assumption; finite bid-book staircases violate OLS independence, so bootstrap CIs are approximate.

---

## 3. Modified Constraint Drills

| Drill | Files to Modify | Tests to Add / Update |
|---|---|---|
| **1. Add a new day-count (e.g. `ACT/365 Canadian`)** | `src/yieldforge/domain/enums.py` (`DayCount`), `src/yieldforge/dates/daycount.py` (`year_fraction`), `docs/CONVENTIONS.md` | `tests/golden/test_daycount_golden.py` (hand-derived cases), `tests/invariants/test_schedule_invariants.py` (grid auto-includes `list(DayCount)`), `tests/integration/test_api_and_cli.py` |
| **2. Switch yield compounding to continuous** | `src/yieldforge/pricing/discount.py` (`(-y * tau).exp()`), `src/yieldforge/pricing/risk.py` (remove `1 + y/f` divisor), `src/yieldforge/fast/batch_engine.py` (`np.exp(-cf_yield * cf_taus)`), `docs/DECISIONS_LOG.md` (supersede ADR-004) | `tests/golden/test_pricing_golden.py` (closed-form `100 * exp(-y*t)`), `tests/invariants/test_pricing_invariants.py` (finite-difference risk), `tests/differential/test_fast_parity.py` |
| **3. Double batch size cap (e.g. 10k JSON → 20k, 1M CSV → 2M)** | `src/yieldforge/config.py` (`max_json_batch_rows`, `max_csv_batch_rows`, `YF_MAX_*`), `docs/API_SPECIFICATION.md` | `tests/integration/test_api_and_cli.py` (payload limit tests), `benchmarks/bench_engine.py` (memory/latency check) |
| **4. Add a new holiday calendar** | Runtime: supply CSV via `load_calendar_csv` (`src/yieldforge/dates/calendar.py`); Repo sample: `data/sample/` + `scripts/generate_sample_data.py` | `tests/golden/test_schedule_golden.py`, `tests/adversarial/test_dates_adversarial.py` |
| **5. Change elasticity functional form (e.g. linear or logit)** | `src/yieldforge/demand/elasticity.py` (`fit_elasticity`), `src/yieldforge/demand/cutoff.py` (`delta_demand_per_bp_model`), `docs/AI_DESIGN.md` | `tests/statistical/test_elasticity_recovery.py` (new synthetic DGP matching the new form + CI coverage) |
