# DECISIONS_LOG.md

Format: **ADR-NNN — Title** · Status (ACCEPTED / PROPOSED / SUPERSEDED) · Date · Context · Decision · Alternatives · Consequences. New decisions are appended; changes supersede, never silently edit.

---
## ADR-001 — Select Problem 1 (High-Precision Bond Pricing Engine) · ACCEPTED
**Judging debate (weighted by the official rubric: Correctness 35, Rigor 25, Performance 20, Defense 20):**
| Problem | Correctness verifiability | Data/infra needed (not provided in PDF) | Risk of fabricated or unverifiable results | Fit with rubric | Verdict |
|---|---|---|---|---|---|
| 1 Bond pricing | Very high: closed-form identities, golden cases, round-trip, differential | None (synthetic OK, math is the truth) | Low | Excellent on all four pillars | **Chosen** |
| 2 Illiquid valuation | Medium: calibration needs realistic data | Needs real price data; synthetic data makes results circular | High | Weak on "out-of-sample" demand | Rejected |
| 3 Market-making agent | Medium: PnL vs unknown opponents | Needs tournament protocol/API (not in PDF) | High: can't test against live agents | Bonus track attractive but unverifiable | Rejected |
| 4 Voice-agent safety | Low-medium: no transcripts/policies given | Needs call data & policy spec; 100k calls must be simulated | High | Mostly synthetic evidence | Rejected |
| 5 Portfolio mgmt | Medium: compliance rules unspecified | Needs market simulator + rule set | High: scope is huge | Hard to finish with rigor | Rejected |
**Decision:** Problem 1. Deterministic math lets us *prove* correctness; exactly matches rubric item 1 (35%) and the mandate for invariant tests; throughput benchmark is natural; defendable live.
**Risk accepted:** the problem text includes the vague phrase "price elasticity of demand" (see ADR-005).

## ADR-002 — Python 3.12 + FastAPI + NumPy; stdlib Decimal · ACCEPTED
Alternatives: Rust/C++ (faster, riskier to finish & defend), Java (verbose), Python+pandas (extra deps). Rationale: fastest to correct implementation; NumPy gives the throughput path; fewer deps ⇒ safer reproducibility. Consequence: schedule generation is the Python bottleneck (documented, profiled).

## ADR-003 — Two engines: Decimal reference + NumPy fast, parity-tested · ACCEPTED
Rationale: "high-precision" and "high-throughput" are conflicting goals; solve by defining correctness once and proving the fast path matches within a measured bound. Consequence: tolerance policy in `config.py`; parity report is a first-class artifact.

## ADR-004 — Yield convention: periodic compounding at coupon frequency, exponent f·τ where τ = day-count year fraction from settlement to cash-flow date · ACCEPTED
Rationale: one formula covers all day counts; for regular periods under ACT/ACT ICMA it reduces to the standard street form (`w + k − 1`); a test must prove the reduction. Accrued = outstanding × coupon rate × DCF(last coupon, settlement). Alternatives (simple yield for last period, money-market yields) listed as future extensions. Must be confirmed with the candidate if Yubi's conventions differ.

## ADR-005 — Interpretation of "price elasticity of demand" = bid-book demand curve elasticity · ACCEPTED (assumption A1; reconfirm if clarification available)
The PDF gives one phrase. Interpretation: investor demand for an issue as a function of price (bookbuilding). Constant-elasticity log-log model + bootstrap CI + cut-off logic. Alternatives: secondary-market volume vs price regression (needs trade data we lack), structural demand models (overkill). **Candidate action:** if the coordinator can clarify, adjust `demand/`; the interface is isolated.

## ADR-006 — Own Brent solver, no SciPy · ACCEPTED
Rationale: determinism, fewer deps, explainable in defense. Price is monotone in yield ⇒ bracketing is safe.

## ADR-007 — Calendars: weekends + user-supplied holiday CSV; sample holidays labelled SAMPLE · ACCEPTED
Rationale: avoids fabricating an "official" holiday list. Consequence: users must supply real holidays for production-like use.

## ADR-008 — SQLite persistence optional (P1); decimals stored as TEXT · ACCEPTED
Rationale: auditability without core coupling; avoids float contamination.

## ADR-009 — No LLM in the pricing path; LLM term-sheet extractor is optional stretch, off by default · ACCEPTED
Rationale: correctness and defensibility; see AI_DESIGN.md.

## ADR-010 — Curve convention: zero rates continuously compounded; LINEAR_ZERO default; extrapolation = error beyond range unless `flat_extrapolation=true` · ACCEPTED (amended by ADR-012)
Amended by ADR-012: out-of-range tenors raise `CURVE_EXTRAPOLATION_LIMIT` by default; `flat_extrapolation` (bool, default false) enables flat extrapolation beyond the first/last pillar.

## ADR-011 — 30/360 naming: "THIRTY_360_BOND" (ISDA 30/360 Bond Basis) and "THIRTY_E_360" (Eurobond) · ACCEPTED
Rules are written out explicitly in `docs/CONVENTIONS.md`; the US-NASD February end-of-month variant is **not** implemented (documented limitation).

## ADR-012 — Curve extrapolation · ACCEPTED
Out-of-range tenors raise `CURVE_EXTRAPOLATION_LIMIT` by default. `CurveRef` and the `curves` table gain `flat_extrapolation` (bool, default false; DB column `flat_extrapolation INTEGER NOT NULL DEFAULT 0`). If true, flat rates beyond the first/last pillar.

## ADR-013 — Auction mechanics · ACCEPTED
Uniform-price: all allotted quantity pays the cut-off price; `proceeds = allotted × cutoff_price/100` (face-value units). Cut-off yield = lowest yield at which cumulative demand ≥ target size. Bids strictly below the cut-off yield are fully allotted; bids exactly at cut-off yield are allotted **pro-rata** to fill the target. If target > total demand: allot everything, return flag `INSUFFICIENT_DEMAND` as a field (HTTP 200), cut-off = highest bid yield. Equal bids need no tie-break beyond pro-rata.
`sensitivity.delta_demand_per_bp` = model-free empirical value: `D(price at cutoff_yield+1bp) − D(price at cutoff_yield)`, computed from the bid book. Also return `delta_demand_per_bp_model` = `−ε·D/P·ΔP` only when `ε > 0` and fit is valid, else `null`.

## ADR-014 — Degenerate fit · ACCEPTED
`DEGENERATE_FIT` is **not** an HTTP error. With < 3 distinct price points (or `ε̂ ≤ 0`), return 200 with `elasticity.epsilon/ci_*` = `null`, `fit_warning="DEGENERATE_FIT"`; cut-off analysis still computed. `DEGENERATE_FIT` is removed from the error-code list. `EMPTY_BOOK` and invalid input remain 4xx.

## ADR-015 — Fast price→yield · ACCEPTED
`engine="fast"` solves yield with vectorized safeguarded bisection+Newton in NumPy (bracket maintained every iteration; fixed max iterations). After convergence every row is **verified** by re-pricing with the fast engine; rows failing residual tolerance fall back to the per-row reference Brent solver, and the fallback count is reported in the manifest. Parity vs reference Brent yield is measured and reported (target ≤ 1e-9 abs in yield; report actual).

## ADR-016 — Limits & streaming · ACCEPTED
The 10 MB cap applies to **JSON** bodies. JSON `/v1/batch` max rows = 10,000 (configurable). Large batches use multipart CSV, streamed to a temp file (always unlinked in `finally`), processed in fixed-size chunks (default 10,000 rows) with configurable caps (default max 1,000,000 rows / 500 MB), and results returned as NDJSON stream (or written to `out/`). `output_hash` is computed **incrementally**: SHA-256 over canonical JSON lines in index order (hash state updated per chunk), so no full-result buffering. The default JSON response mode is limited to the same row cap as JSON input.

## ADR-017 — Curve anchoring · ACCEPTED
Curve tenors are ACT/365F year fractions from `as_of`. Requires `as_of ≤ settlement_date`. Dirty price at settlement = `Σ CF_k · DF(t_k) / DF(t_settle)` over cash flows **after** settlement, times `exp(−z·(t_k − t_settle))` for spread `z`. (Document and test: flat curve ⇒ matches closed form.)

## ADR-018 — Zero-coupon & coupon-date rules · ACCEPTED
`structure=ZERO` requires `coupon_rate == 0` (else `INVALID_TERM_SHEET`); accrued = 0 always; `frequency` is still required and defines yield compounding. Cash flows dated **on** the settlement date are treated as paid to the seller (excluded; accrued = 0 on a coupon date). Ex-coupon periods are not supported (documented limitation). Stepped/amortizing definitions: accrued uses the rate/outstanding in force during the current period; duration/convexity are computed from the actual cash-flow table (same formulas); both P1.

## ADR-019 — Step/amort inputs · ACCEPTED
P1 step and amortization schedules are **JSON-only** in API; in CSV batch they are unsupported (reject with `UNSUPPORTED_CONVENTION`). If later needed, add `bond_id` column to those CSVs.

## ADR-020 — Batch fields · ACCEPTED
`/v1/batch` accepts optional `curve` and `z_spread` (input for curve pricing) and returns, per row: `clean_price`, `dirty_price`, `accrued_interest`, `yield` (or `z_spread` when curve mode), `macaulay_duration`, `modified_duration`, `convexity`, `dv01`. DB columns remain a superset (nullable).

## ADR-021 — Concurrency/process model · ACCEPTED
Heavy routes are plain `def` (run in threadpool) or use `run_in_executor`; never run CPU work on the event loop. Uvicorn runs `--workers 1` (documented; SQLite single-writer lock relies on it). Process pool created once at startup using `spawn` context (works on Windows and Linux). Timeouts: enforced by input caps (periods/bond, rows, bootstrap iterations) **and** per-chunk deadlines in batch — on deadline the pool is terminated and the run returns `completed_with_errors` / `TIMEOUT` for unfinished chunks. Per-request cancellation of CPU loops is bounded by caps, not preemption.

## ADR-022 — ACT/ACT ICMA quasi-coupon stub construction · ACCEPTED (amended)
**Context:** `ACT_ACT_ICMA` requires quasi-coupon reference periods for short/long first and last stubs (`SPEC_AMENDMENTS_v1` edit #8).
**Decision (with candidate amendments):**
1. **Anchor ± `i·m` arithmetic (no iterative stepping):** All schedule dates and quasi-coupon boundaries `q_i` are computed directly as `add_months(anchor, ±i * m, end_of_month)` (with day clamping or EOM rule), never by iterative stepping. "Regular period" status (`is_stub=False`) is decided by the schedule generator, never re-derived by forward stepping from `period.accrual_start`.
2. **Schedule & quasi-coupon anchors:**
   - **FIRST-stub variants (`SHORT_FIRST`, `LONG_FIRST`):** Schedule generates backward from `anchor = maturity_date` (stopping at `first_coupon_date` if provided, else stepping backward past `issue_date`). Quasi-coupon boundaries for a first stub use `anchor = p_end` (`first_coupon_date` or first regular grid date) stepping backward (`-i * m`).
   - **LAST-stub variants (`SHORT_LAST`, `LONG_LAST`):** Schedule generates forward from `anchor = first_coupon_date` if provided (with `[issue_date, first_coupon_date]` as the first period), or `anchor = issue_date` if none. Quasi-coupon boundaries for a last stub use `anchor = p_start` (last regular grid date) stepping forward (`+i * m`).
3. **Multi-period splitting:** The `ACT_ACT_ICMA` day-count function accepts intervals `[t_1, t_2]` spanning multiple schedule periods by splitting `[t_1, t_2]` at every schedule period boundary, applying the single-period ICMA formula per piece with that period's own quasi-coupon dates, and summing. For regular periods, `DCF` reduces to `w + (k - 1)/f`.

<!-- Append new ADRs below. -->
