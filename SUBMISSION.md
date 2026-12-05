# Submission Header: Problem 1 – High-Precision Bond Pricing Engine

Candidate Name: Harshit Goswami


Institution & Roll Identifier: VIT Chennai | 23BAI1300


GitHub Repository Link: https://github.com/HarshIIT01/YieldForge.git


Target Commit Hash: 9fd60bdcf20787cbab020246deec4fb35ef2ad95

## 1. Problem Definition

YieldForge solves Problem 1: constructing a deterministic, high-throughput bond pricing engine supporting complex term-sheet conventions, day-count fractions, cash-flow schedules, zero curves, z-spreads, and primary-issuance price elasticity of demand.

## 2. Solution Approach with usecase

- **Step-by-step user flow:**
  1. Supply a bond `TermSheet` (coupon, frequency, day count, business-day convention, stub rule, optional first coupon/step/amortization) via CLI or REST API.
  2. `dates/` generates an unadjusted accrual grid using `anchor ± i·m` month arithmetic (no iterative drift) and adjusts payment dates against weekends + holiday CSVs.
  3. `pricing/` (`Decimal`, `prec=40`) computes accrued interest, clean/dirty price, duration, convexity, DV01, or solves yield via bracketed Brent.
  4. `curves/` discounts against continuous zero curves (`LINEAR_ZERO` / `LOGLINEAR_DF`) and solves z-spreads.
  5. `fast/` packs schedules into contiguous `float64` arrays for vectorized `np.add.reduceat` batch pricing and safeguarded bisection+Newton yield solving with reference Brent fallback.
  6. `demand/` converts bid books `(bid_yield, quantity)` into cumulative demand $D(P)$, fits $\ln D = a - \varepsilon \ln P$ via OLS with seeded `PCG64` bootstrap CIs, and computes uniform-price pro-rata cut-off allotments.
- **Decision trade-off & rationale:**
  - *Two engines, one truth:* Python `Decimal` guarantees exact financial identities (`dirty = clean + accrued`, `dirty = Σ PV`), while NumPy `float64` delivers vectorized throughput; differential tests prove parity.
  - *Own Brent solver (no SciPy):* Smaller dependency surface, deterministic execution, and straightforward live defense.

## 3. User Interface Design (wherever applicable)

YieldForge provides: (1) a CLI demo (`python -m yieldforge.cli.main`) printing a `PASS`/`FAIL` verification summary and writing `./out/`; (2) a typed FastAPI REST API (`/v1/*`, `/v1/batch/csv`, `/v1/runs`) with OpenAPI docs at `/docs`; and (3) an offline 4-quadrant Institutional Fixed-Income Terminal at `/` (`CSP: default-src 'self'`, no CDN, TypeScript contracts in `ui/ts/`) featuring a Term-Sheet Inspector, live `±100 bps` curve shock KPI matrix, cash-flow schedule grid, SVG term-structure/elasticity plots, and a 10,000-bond batch stress-test drawer.

## 4. System Architecture & Technical Approach

Strict inward dependency layering: `api`/`cli` → `services` → core (`dates`, `curves`, `demand`, `pricing`, `fast`) → `domain`. Enforced by an AST import-direction test and a no-`float` AST lint test on `dates/` and `pricing/`. Schedules are generated once per bond, packed into contiguous `float64` arrays (guarding zero-length segments before `np.add.reduceat`), and hashed incrementally via canonical JSON SHA-256 (`output_hash`).

## 5. Invariants, Concurrency & Edge Conditions

- **Correctness:** 44 hand-derived golden day-count cases (incl. `ACT/ACT ICMA` stubs, Aug-31, Feb-29, leap years, and multi-period `w + (k-1)/f` reduction), 17 golden schedules, 10,000-bond `Decimal` round-trip (`≤ 1e-10`), central finite-difference risk checks, and `C-13` elasticity CI coverage (`92.5%` on 200 seeded Pareto trials).
- **Concurrency & determinism:** `spawn` `ProcessPoolExecutor` merges index-ordered chunks; `workers=1` vs `workers=4` and cross-process runs produce identical `output_hash`.
- **Parity:** On 100,000 random bonds (`test_fast_parity.py`), fast vs reference `max_rel_error = 6.358e-15` (`p99 = 2.950e-15`, tolerance `1e-9`).

## 6. Empirical Benchmarks & Performance Metrics

Measured inside `python:3.12-slim` Docker on Linux WSL2 (16 logical cores, Python 3.12.16, NumPy 2.5.5; `benchmarks/results/bench_results.json`):
- **Reference end-to-end (`run_batch` + canonical JSON):** `1,571.8 bonds/s` at 1k (`p50 = 636.2 ms`, `p99 = 697.6 ms`); `1,536.8 bonds/s` at 10k (`p50 = 6,507.1 ms`).
- **Fast end-to-end (`pack + discount + serialize`):** `4,060.8 bonds/s` at 1k (`p50 = 246.3 ms`); `3,923.3 bonds/s` at 10k (`p50 = 2,548.9 ms`); `4,019.6 bonds/s` at 100k (`p50 = 24,877.9 ms`: pack `24,697.7 ms`, discount `33.0 ms`, serialize `152.3 ms`).
- **Fast discounting stage only (`price_batch_yield`):** `3.36M bonds/s` (1k), `2.89M bonds/s` (10k), `3.03M bonds/s` (100k).
- **Worker scaling (`run_batch`, 10k bonds):** `3,571.8` (1 worker), `3,495.9` (2 workers), `4,750.7 bonds/s` (4 workers, `spawn` overhead limits speedup to `1.33x`).

## 7. Trade-Off Analysis & Scalability Limits

`cProfile` on 5,000 bonds proves `pack_bonds` (`2.4266 s`, >99% of end-to-end runtime)—Python schedule generation, `Decimal` DCF, and `localcontext()` (`120,818` calls)—is the true bottleneck, not NumPy discounting (`33.0 ms` at 100k). Scaling 10× requires caching packed schedules by term-sheet hash, persisting Arrow/NPY arrays, or porting schedule generation to a compiled extension.

## 8. AI Assistance Audit Log (Mandatory)

Built with **Antigravity IDE (Gemini)**. Eight genuine AI errors were logged and fixed in `docs/AI_AUDIT_LOG.md`, including:
1. Non-root Docker `/app/.ruff_cache` permission failure (fixed via `/tmp/*` cache env vars).
2. `YieldForgeError` missing `__reduce__` crashing `spawn` `ProcessPoolExecutor` with `BrokenProcessPool` (fixed with `__reduce__`).
3. Truncated Pareto DGP (`u >= 0.02`) biasing OLS elasticity (`2.28` vs `2.00`, `78.5%` CI coverage; fixed to untruncated Pareto yielding `1.9074`, `92.5%` coverage).
4. Un-reverted mutation-test edits committed in `8dc0112`, caught via `docker build` + `docker run` and reverted in `c3ec31e`.
