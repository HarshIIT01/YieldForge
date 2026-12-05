# PRD.md — Product Requirements

## 1. Users and use-cases
| User | Use-case |
|---|---|
| Trader / desk analyst | Price a bond from yield, or get yield from a clean price; see accrued, duration, DV01. |
| Operations / structuring | Inspect the exact cash-flow schedule produced from a term sheet. |
| Risk / portfolio | Price a large batch (10^5+ bonds) quickly and reproducibly against a curve. |
| Issuer / syndicate desk | Load a bid book, estimate price elasticity of demand, find cut-off yield for a target issue size. |
| Evaluator (Yubi) | Run one command, see correct results, run tests, stress with unseen inputs. |

## 2. Functional requirements
Priority: **P0** must ship, **P1** should ship, **P2** stretch. IDs are used for traceability in tests.

### Instruments and conventions
- **FR-01 (P0)** Term-sheet model & validation: fixed-coupon bullet; zero-coupon; coupon frequency ∈ {1,2,4,12}; face value; redemption % of face; issue, (optional) first-coupon, maturity dates; settlement date supplied per request.
- **FR-02 (P0)** Day counts: ACT/365F, ACT/360, 30/360 Bond Basis, 30E/360, ACT/ACT ISDA, ACT/ACT ICMA (with quasi-coupon reference periods for stubs).
- **FR-03 (P0)** Business-day conventions: Following, Modified Following, Preceding, Unadjusted; calendars = weekends-only + user-supplied holiday CSV; end-of-month rule.
- **FR-04 (P0)** Schedule generation: backward from maturity by default; honors explicit first-coupon date; short/long first and last stubs; each period carries accrual start/end, payment date, day-count fraction.
- **FR-05 (P1)** Step-up / step-down coupons and amortizing principal schedules (explicit per-period inputs).

### Pricing
- **FR-10 (P0)** Yield → clean price, dirty price, accrued interest at a settlement date (periodic compounding at coupon frequency; exponent derived from day-count fractions — see DECISIONS_LOG ADR-004).
- **FR-11 (P0)** Clean price → yield via robust bracketed solver (Brent) with documented tolerance; explicit errors if no solution.
- **FR-12 (P0)** Analytic Macaulay duration, modified duration, convexity, DV01; validated against finite differences.
- **FR-13 (P0)** Zero-curve input (CSV), interpolation (documented), discount factors, curve-based dirty/clean price.
- **FR-14 (P0)** Z-spread solve (price → spread over curve) and spread → price.
- **FR-15 (P2)** Yield-to-worst for callable/puttable bonds (explicit call/put schedule).

### Throughput and determinism
- **FR-20 (P0)** Batch pricing of ≥ 100,000 bonds: per-row error isolation (one bad row never fails the batch), stable output ordering, deterministic output.
- **FR-21 (P0)** Fast vectorized engine with parity tests vs reference (max relative error reported and bounded).
- **FR-22 (P0)** Run manifest: input hash, config, code version, output hash for every run.

### Demand elasticity
- **FR-30 (P0)** Bid-book ingestion `(bid_yield, quantity)`; convert yields → prices via engine.
- **FR-31 (P0)** Demand curve D(P) (quantity demanded at price ≥ P), constant-elasticity fit ln D = a − ε ln P, SE, 95% CI (seeded bootstrap over bids), R², fit warning if poor.
- **FR-32 (P0)** Cut-off yield/price for target size, oversubscription ratio, weighted-average allotment yield, proceeds.
- **FR-33 (P1)** Local (arc) elasticity table and sensitivity "Δ demand per +1 bp".

### Interfaces
- **FR-40 (P0)** `make run`: build + execute end-to-end demo on sample data in < 3 minutes, printing a verification summary and writing outputs to `./out/`.
- **FR-41 (P0)** REST API (see API_SPECIFICATION.md).
- **FR-42 (P1)** Web UI: price a bond, view schedule, upload batch CSV, view elasticity chart.
- **FR-43 (P1)** SQLite persistence of runs/results (core engine has no DB dependency).
- **FR-44 (P2)** LLM term-sheet extractor (see AI_DESIGN.md). Disabled by default; never in pricing path.

## 3. Non-functional requirements
- **NFR-01 Determinism:** identical canonical-JSON output across runs, processes, and thread counts.
- **NFR-02 Precision:** reference engine uses `Decimal` (context precision ≥ 40); money rounding only at documented output points.
- **NFR-03 Reproducibility:** all dependencies pinned to exact versions; Docker build succeeds offline-cacheable; `make run` ≤ 180 s (target ≤ 90 s).
- **NFR-04 Performance:** targets are *measured, not assumed* (see SUCCESS_CRITERIA.md).
- **NFR-05 Robustness:** no unhandled exceptions on malformed input; structured errors.
- **NFR-06 Maintainability:** modular packages, typed (mypy strict), linted, ≥ 90% line coverage on `dates/`, `pricing/`, `curves/`, `demand/`.
- **NFR-07 Security:** see SECURITY.md.

## 4. Out of scope
See SCOPE.md.

## 5. Acceptance
See SUCCESS_CRITERIA.md and ACCEPTANCE_CHECKLIST.md.
