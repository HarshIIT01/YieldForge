# ACCEPTANCE_CHECKLIST.md

Tick a box **only** with evidence (command + output excerpt or file path) recorded in `docs/PHASE_REPORTS/` and linked here. The agent may not tick a box it has not verified in this environment; unverifiable items stay unticked with a note.

## A. Repository & reproducibility
- [ ] Top-level layout matches mandate: README.md, SUBMISSION.md, Dockerfile, src/, tests/
- [ ] `pyproject.toml` has only `==` pins; `requirements.lock` hashed and committed
- [ ] Dockerfile: pinned base (tag+digest), multi-stage, non-root, no `latest`
- [ ] Fresh clone → `make run` completes < 180 s; wall time recorded: ____ s
- [ ] README contains: architecture flow, single run command, test/bench commands, limitations
- [ ] No unpinned or network-at-runtime dependency

## B. Correctness
- [ ] Golden: day counts (all 6), schedules, price/yield closed forms — all pass
- [ ] Property tests pass (≥ 1,000 examples in `test-full`)
- [ ] Round-trip, monotonicity, par identity, dirty=Σ PV verified
- [ ] Reference-vs-fast parity measured: max rel err = ____, p99 = ____ (≤ tolerance)
- [ ] Determinism across processes and worker counts verified (hashes equal)
- [ ] Curve + z-spread tests pass
- [ ] Elasticity recovery + CI coverage measured: coverage = ____ %
- [ ] Cut-off/allotment invariants pass
- [ ] Adversarial catalogue implemented; no `INTERNAL_ERROR` on user-input faults
- [ ] Manual mutation sanity done (≥ 5 injected bugs all caught)

## C. Engineering quality
- [ ] `ruff`, `mypy --strict` clean
- [ ] Coverage ≥ 90% on core packages: ____ %
- [ ] No `float` in reference money math (lint test passes); no `Decimal(float)`
- [ ] Import-direction test passes
- [ ] No TODO/FIXME/`pass`-stubs/`NotImplementedError` in shipped code paths
- [ ] No hard-coded expected outputs, lookup tables of answers, or sample-specific branches

## D. Performance evidence
- [ ] `benchmarks/results/*.json` exist with environment captured
- [ ] Throughput + p50/p95/p99 + stage breakdown + worker scaling reported
- [ ] Profiling run supports the stated bottleneck
- [ ] Every performance number in README/SUBMISSION traces to a results file

## E. Interfaces
- [ ] API endpoints match API_SPECIFICATION; OpenAPI-vs-spec test passes
- [ ] UI: price a bond, view schedule, upload batch, view elasticity — manually verified, notes recorded
- [ ] Persistence (if built): re-run gives identical `output_hash`

## F. Security
- [ ] SECURITY.md §9 pre-freeze checklist complete

## G. Submission package
- [ ] SUBMISSION.md ≤ 800 words (counted by `scripts/verify_submission.py`), all 8 sections
- [ ] §6 numbers copied from real results; §7 bottleneck from profiling
- [ ] `docs/AI_AUDIT_LOG.md` has ≥ 1 genuine, specific incident (what AI produced, how the bug was diagnosed, the fix, the test added)
- [ ] Candidate fields filled **by the candidate**: name, college, roll number, repo URL
- [ ] Frozen commit SHA recorded (7–40 chars) and `git status` clean
- [ ] Final push **before Sunday 5:00 PM IST**; no commits after

## H. Defense readiness
- [ ] Candidate can explain: day-count rules, yield→price formula, Brent solver, two-engine parity, determinism design, elasticity model & limits
- [ ] "Modified constraint" drills rehearsed (see DEVELOPMENT_WORKFLOW Phase 8)
