# SPEC_AMENDMENTS_v1.md — resolutions to the Phase-0 documentation audit

Authority: this file **overrides** conflicting text in other docs. Phase 0 must (a) consolidate docs (`ANTIGRAVITY.md` at repo root, every other doc incl. this file in `docs/`, delete duplicates), (b) append ADR-012…ADR-021 below to `docs/DECISIONS_LOG.md` as ACCEPTED (ADR-010 becomes ACCEPTED as amended by ADR-012), and (c) apply the "Edits to apply" list. Audit contradictions 1–10 and security items 1–4 are all accepted as valid.

## Decisions (answers to audit §8)
**ADR-012 (Curve extrapolation).** Out-of-range tenors raise `CURVE_EXTRAPOLATION_LIMIT` by default. `CurveRef` and the `curves` table gain `flat_extrapolation` (bool, default false; DB column `flat_extrapolation INTEGER NOT NULL DEFAULT 0`). If true, flat rates beyond the first/last pillar.

**ADR-013 (Auction mechanics).** Uniform-price: all allotted quantity pays the cut-off price; `proceeds = allotted × cutoff_price/100` (face-value units). Cut-off yield = lowest yield at which cumulative demand ≥ target size. Bids strictly below the cut-off yield are fully allotted; bids exactly at cut-off yield are allotted **pro-rata** to fill the target. If target > total demand: allot everything, return flag `INSUFFICIENT_DEMAND` as a field (HTTP 200), cut-off = highest bid yield. Equal bids need no tie-break beyond pro-rata.
`sensitivity.delta_demand_per_bp` = model-free empirical value: D(price at cutoff_yield+1bp) − D(price at cutoff_yield), computed from the bid book. Also return `delta_demand_per_bp_model` = −ε·D/P·ΔP only when ε>0 and fit is valid, else null.

**ADR-014 (Degenerate fit).** `DEGENERATE_FIT` is **not** an HTTP error. With < 3 distinct price points (or ε̂ ≤ 0), return 200 with `elasticity.epsilon/ci_*` = null, `fit_warning="DEGENERATE_FIT"`; cut-off analysis still computed. Remove `DEGENERATE_FIT` from the error-code list. `EMPTY_BOOK` and invalid input remain 4xx.

**ADR-015 (Fast price→yield).** `engine="fast"` solves yield with vectorized safeguarded bisection+Newton in NumPy (bracket maintained every iteration; fixed max iterations). After convergence every row is **verified** by re-pricing with the fast engine; rows failing residual tolerance fall back to the per-row reference Brent solver, and the fallback count is reported in the manifest. Parity vs reference Brent yield is measured and reported (target ≤ 1e-9 abs in yield; report actual).

**ADR-016 (Limits & streaming).** The 10 MB cap applies to **JSON** bodies. JSON `/v1/batch` max rows = 10,000 (configurable). Large batches use multipart CSV, streamed to a temp file (always unlinked in `finally`), processed in fixed-size chunks (default 10,000 rows) with configurable caps (default max 1,000,000 rows / 500 MB), and results returned as NDJSON stream (or written to `out/`). `output_hash` is computed **incrementally**: SHA-256 over canonical JSON lines in index order (hash state updated per chunk), so no full-result buffering. The default JSON response mode is limited to the same row cap as JSON input.

**ADR-017 (Curve anchoring).** Curve tenors are ACT/365F year fractions from `as_of`. Requires `as_of ≤ settlement_date`. Dirty price at settlement = Σ CF_k · DF(t_k) / DF(t_settle) over cash flows **after** settlement, times exp(−z·(t_k − t_settle)) for spread z. (Document and test: flat curve ⇒ matches closed form.)

**ADR-018 (Zero-coupon & coupon-date rules).** `structure=ZERO` requires `coupon_rate == 0` (else `INVALID_TERM_SHEET`); accrued = 0 always; `frequency` is still required and defines yield compounding. Cash flows dated **on** the settlement date are treated as paid to the seller (excluded; accrued = 0 on a coupon date). Ex-coupon periods are not supported (documented limitation). Stepped/amortizing definitions: accrued uses the rate/outstanding in force during the current period; duration/convexity are computed from the actual cash-flow table (same formulas); both P1.

**ADR-019 (Step/amort inputs).** P1 step and amortization schedules are **JSON-only** in API; in CSV batch they are unsupported (reject with `UNSUPPORTED_CONVENTION`). If later needed, add `bond_id` column to those CSVs.

**ADR-020 (Batch fields).** `/v1/batch` accepts optional `curve` and `z_spread` (input for curve pricing) and returns, per row: clean, dirty, accrued, yield (or z_spread when curve mode), macaulay_duration, modified_duration, convexity, dv01. DB columns remain a superset (nullable).

**ADR-021 (Concurrency/process model).** Heavy routes are plain `def` (run in threadpool) or use `run_in_executor`; never run CPU work on the event loop. Uvicorn runs `--workers 1` (documented; SQLite single-writer lock relies on it). Process pool created once at startup using `spawn` context (works on Windows and Linux). Timeouts: enforced by input caps (periods/bond, rows, bootstrap iterations) **and** per-chunk deadlines in batch — on deadline the pool is terminated and the run returns `completed_with_errors` / `TIMEOUT` for unfinished chunks. State plainly that per-request cancellation of CPU loops is bounded by caps, not preemption.

## Edits to apply (one commit: `docs: apply spec amendments v1`)
1. Move/delete duplicate docs as above.
2. TECH_STACK + PROJECT_STRUCTURE Makefile targets: add `test-full`.
3. CODING_STANDARDS: Decimal context **must** use `decimal.localcontext()`; never mutate the global context.
4. SYSTEM_ARCHITECTURE: add import matrix — `dates`→domain; `pricing`→domain,dates; `curves`→domain,dates,pricing; `demand`→domain,dates,pricing; `fast`→domain,dates,pricing.cashflows (never services/api/storage/io); `pricing` never imports `fast`; `services` composes all; `api`/`cli`→services only. Add `fast/packing.py` note: **guard zero-length segments before `np.add.reduceat`** (it returns the next element for empty segments) — test with a bond having no future cash flows.
5. SECURITY + DATA_SPECIFICATION: CSV-injection guard also covers leading `\t` and `\r`.
6. API_SPECIFICATION: apply ADR-012…014, 016, 017, 020; replace "OpenAPI must match this spec" with explicit contract tests (assert required fields/enums/status codes on the generated OpenAPI + example payload round-trips); add `INSUFFICIENT_DEMAND` as response flag, `TIMEOUT` code.
7. DATABASE_SCHEMA: add `flat_extrapolation` column.
8. Docs/CONVENTIONS.md in Phase 1 must contain: ICMA quasi-coupon construction for short/long first and last stubs, written as explicit rules and approved by the candidate (PROPOSED ADR) **before** coding that part.

## SUBMISSION.md template (exact headings from the Yubi PDF; ≤ 800 words total)
```
Submission Header: [Problem Number & Title]   → Problem 1 – High-Precision Bond Pricing Engine
Candidate Name: <<FILL BY CANDIDATE>>
Institution & Roll Identifier: <<FILL BY CANDIDATE: College Name | Roll Number>>
GitHub Repository Link: <<FILL BY CANDIDATE>>
Target Commit Hash: <<FILL BY CANDIDATE: 7–40 char SHA>>

1. Problem Definition
2. Solution Approach with usecase
   - Step-by-step points on overall solution from the user point of view
   - Decision trade-off & its rationale
3. User Interface Design (wherever applicable)
4. System Architecture & Technical Approach
5. Invariants, Concurrency & Edge Conditions
6. Empirical Benchmarks & Performance Metrics
7. Trade-Off Analysis & Scalability Limits
8. AI Assistance Audit Log (Mandatory)
```
Section 6 numbers come only from `benchmarks/results/`; section 8 only from real entries in `docs/AI_AUDIT_LOG.md`.
