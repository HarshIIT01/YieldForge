# DEVELOPMENT_WORKFLOW.md — how the agent builds, step by step

## 0. Operating loop (every phase)
1. **Read** the phase section + referenced docs. 2. **Plan** in `docs/PHASE_REPORTS/phaseN.md` (tasks, files, tests to write first). 3. **Write tests first** where an independent expectation exists. 4. **Implement.** 5. **Run** gate commands; paste real output into the phase report. 6. **Fix** until gate passes — never weaken tests. 7. **Log** decisions (DECISIONS_LOG) and any AI mistakes (`docs/AI_AUDIT_LOG.md`). 8. **Commit + tag** `phase-N-complete`. 9. **Stop and report** to the candidate (what's verified, what's not), then proceed.

## Priority tiers (time safety)
The repo must be **submittable after every phase** from Phase 4 onward. If time runs short, cut in this order (last first): P2 stretch → UI polish → persistence → local-elasticity table → step/amortizing. **Never cut:** Phases 0–4, adversarial/invariant tests, benchmarks (Phase 7 minimal), SUBMISSION (Phase 8).

---
## Phase 0 — Foundation & reproducibility skeleton
Tasks: create repo layout (PROJECT_STRUCTURE); `pyproject.toml`; install deps in a clean venv, record exact versions, generate hashed `requirements.lock`; Dockerfile (multi-stage, non-root); Makefile; `ruff`/`mypy`/`pytest` config; `errors.py`, `config.py`, `money.py` (Decimal context), `version.py` (git SHA via build arg/env); hello-world test; copy docs into `docs/`; create empty `AI_AUDIT_LOG.md` and `PHASE_REPORTS/`.
Gate: `make lint typecheck test` green; `docker build` succeeds (if Docker unavailable, state so — do not claim); `make run` prints a placeholder-free "environment OK" line only (real demo comes later).

## Phase 1 — Dates & conventions
Tasks: `domain/enums.py`, `models.py`; `dates/daycount.py` (6 conventions) with `year_fraction` and `days` APIs; `calendar.py` (weekends + holiday CSV); `business_day.py` (F, MF, P, U); `eom.py`; `schedule.py` (backward generation, explicit first coupon, stubs, ICMA quasi-coupon reference periods); `docs/CONVENTIONS.md` (must contain ICMA quasi-coupon construction for short/long first and last stubs, written as explicit rules and approved by the candidate as a PROPOSED ADR before coding that part).
Tests: golden day-count (≥ 40 hand-derived) ; schedule golden (≥ 15) ; invariants C-02; property tests; adversarial dates.
Gate: all pass; coverage ≥ 90% on `dates/`; conventions doc written precisely.

## Phase 2 — Reference pricing (Decimal)
Tasks: `pricing/cashflows.py`; `accrued.py`; `discount.py` (periodic compounding with exponent f·τ per ADR-004; include test proving reduction to standard `w+k−1` form for regular ICMA periods); `solver.py` (Brent, bracketing, typed failures); `risk.py` (Macaulay, modified, convexity, DV01 analytic); `reference.py` facade returning full PV table.
Tests: golden closed forms; C-03…C-07; solver edge cases (negative yield, huge yield, no root); finite-difference checks.
Gate: invariants pass; round-trip over ≥ 10,000 generated bonds; no float in reference path (lint test).

## Phase 3 — Curves & spreads
Tasks: `curves/zero_curve.py`, `interpolation.py` (LINEAR_ZERO, LOGLINEAR_DF), extrapolation policy (flat beyond ends **or** error; record choice), `spread.py` (z-spread solve using same Brent); curve-based pricing.
Tests: C-08, C-09; pillar exactness; flat-curve equivalence (flat curve at continuous rate r ⇒ matches yield pricing at the equivalent periodic yield, derived analytically).
Gate: pass; docs updated.

## Phase 4 — Fast engine, batch, determinism, concurrency
Tasks: `fast/packing.py` (flatten cash flows to contiguous arrays + offsets); `batch_engine.py` (vectorized discounting, `np.add.reduceat`, price→yield vectorized safeguarded bisection/Newton **with final verification against the reference solver tolerance**, or solve via reference per-row if vectorized solve is unverified — state which); `parity.py`; `services/batch_service.py` (chunking, ProcessPool, error isolation); `io/canonical.py` (canonical JSON + SHA-256); manifest.
Tests: C-10 (≥ 100k random bonds), C-11, C-12, concurrency tests.
Gate: parity numbers recorded (real); determinism hashes equal; **tag `submittable-1`** (this is the minimum viable submission after Phase 8 minimal docs).

## Phase 5 — Demand elasticity & bookbuilding
Tasks: `demand/bookbuild.py` (bids → prices via engine → D(P)); `elasticity.py` (log-log OLS, SE, R²); `bootstrap.py` (seeded); `cutoff.py` (allotment, oversubscription, WA yield, proceeds, sensitivity); synthetic bid-book generator with analytically known ε.
Tests: C-13, C-14; adversarial elasticity cases; misspecification warning rate.
Gate: coverage measured and honest; limitations written.

## Phase 6 — Interfaces: CLI demo, API, UI, persistence
Tasks: `cli/demo.py` pipeline (generate/load sample → price batch with both engines → parity → elasticity → write `out/` + print verification summary with PASS/FAIL per check); FastAPI app per API_SPECIFICATION; OpenAPI-vs-spec test; static UI (4 views); SQLite persistence + migrations (P1); `make run` & `make serve`.
Tests: integration (API, CLI, DB), fuzz for `INTERNAL_ERROR`.
Gate: `make run` < 180 s from cold container (record time); UI manually exercised (record notes); API tests pass.

## Phase 7 — Benchmarks, hardening, adversarial completion
Tasks: `benchmarks/bench_engine.py` per EVALUATION_PLAN; run on actual hardware; save JSON; profile; worker scaling; API latency; complete adversarial catalogue; mutation sanity (≥ 5 injected bugs); `pip-audit`; secret scan; Docker non-root check.
Gate: ACCEPTANCE_CHECKLIST sections B, C, D, F evidenced.

## Phase 8 — Documentation, submission, defense prep
Tasks: README (architecture flow, run command, limitations); `SUBMISSION.md` ≤ 800 words using the PDF's exact 8-section schema — numbers copied from results files only; leave `<<FILL BY CANDIDATE: ...>>` for name/college/roll/repo URL/SHA; `scripts/verify_submission.py` (word count, section presence, pins, placeholders-left report); defense notes `docs/DEFENSE_NOTES.md`: for each module a 5-line "explain it" + likely questions + **modified-constraint drills** (e.g., add `ACT/365 Canadian`; switch to continuous compounding; make coupons floating; double precision budget; 10× batch → what breaks; add holiday calendar; change elasticity form to logit) each listing exactly which files/tests change.
Gate: ACCEPTANCE_CHECKLIST fully evidenced; `git status` clean; final SHA printed for the candidate. **Agent never pushes after the candidate states the freeze.**

## Phase 9 (stretch, only if all gates pass) — FR-15 call/put YTW; FR-44 LLM extractor (AI_DESIGN §3)

---
## Standing rules during all phases
- If a spec point is ambiguous: add a `PROPOSED` ADR in DECISIONS_LOG with options and ask the candidate; do not silently choose on conventions that affect numbers.
- If a gate fails and cannot be fixed within reason: report the failure plainly; do not paper over it.
- Update `docs/PHASE_REPORTS/phaseN.md` with: commands run, raw output (trimmed), test counts incl. skips, deviations, open issues.
- Append to `docs/AI_AUDIT_LOG.md` the moment an AI-generated error is found (what the AI wrote, why wrong, how detected, fix, regression test). Do not invent incidents; if none yet, leave the file saying so.
