# SUCCESS_CRITERIA.md — measurable completion conditions

All numbers below are **targets to verify by running**, never to be quoted in documentation unless produced by an actual run saved under `benchmarks/results/`.

## A. Correctness & invariants (maps to 35%)
| ID | Criterion | Verification |
|---|---|---|
| C-01 | Every day-count function matches independently derived hand-calculated cases (incl. leap years, Feb end-of-month, 31st days). | `tests/golden/test_daycount_golden.py` with derivations in comments |
| C-02 | Schedules: dates strictly increasing; last payment = (adjusted) maturity; Σ principal = face × redemption; stub rules obeyed; EOM rule obeyed. | `tests/invariants/test_schedule_invariants.py` + Hypothesis |
| C-03 | Round trip: `price(yield(P)) == P` within 1e-10 per 100 face (Decimal) for ≥ 10,000 generated bonds. | property test |
| C-04 | Price strictly decreasing in yield for positive-cash-flow bonds; convexity > 0 for bullets. | property test |
| C-05 | Par identity: yield = coupon on a coupon date (regular period) ⇒ clean price = 100 (redemption 100). | golden |
| C-06 | `dirty = clean + accrued`; `dirty = Σ PV(cashflows)` exactly in reference engine. | invariant |
| C-07 | Analytic duration/convexity match central finite differences within stated tolerance. | property |
| C-08 | Curve: DF(0)=1, DF non-increasing for non-negative rates; interpolation reproduces pillar points exactly. | invariant |
| C-09 | z-spread round trip within 1e-10 price units. | property |
| C-10 | Fast engine vs reference: report max & p99 relative error on ≥ 100,000 random bonds; bound ≤ 1e-9 (relative) or document the actual measured bound with explanation. | `tests/differential/` |
| C-11 | Determinism: two runs in separate processes and with 1 vs N workers give identical output hash. | `tests/invariants/test_determinism.py` |
| C-12 | Batch error isolation: batch with injected bad rows returns all good rows correct + structured errors for bad rows. | adversarial |
| C-13 | Elasticity parameter recovery: on synthetic bid books with known ε, fitted CI covers true ε in ≈ 95% (accept 90–99%) of ≥ 200 seeded trials. | `tests/statistical/` |
| C-14 | Cut-off logic: allotted quantity ≤ target size; allotment at cut-off never exceeds bid; monotonic in size. | invariant |

## B. Engineering rigor (25%)
| ID | Criterion |
|---|---|
| E-01 | `make run` on a clean machine/container finishes in ≤ 180 s (target ≤ 90 s) and prints a pass/fail verification summary. |
| E-02 | Docker build is reproducible: exact pins, lockfile committed, no `latest` tags, no network at runtime. |
| E-03 | `ruff`, `mypy --strict`, `pytest` all green; coverage ≥ 90% for `dates/ pricing/ curves/ demand/`. |
| E-04 | Repo matches the mandated structure (README, SUBMISSION, Dockerfile, src/, tests/). |
| E-05 | README has architecture flow + the single run command; SUBMISSION.md ≤ 800 words, all 8 sections. |

## C. Performance & quantitative depth (20%)
| ID | Criterion |
|---|---|
| P-01 | Benchmark harness with warm-up, ≥ 30 timed repetitions, p50/p95/p99, environment recorded (CPU, cores, OS, Python/NumPy versions). |
| P-02 | Report reference-engine vs fast-engine throughput (bonds/sec) and speed-up with the measured numbers. Target (unverified): fast path ≥ 20,000 bonds/s on a laptop-class CPU; report whatever is true. |
| P-03 | Scaling test at 1k / 10k / 100k / 1M bonds; identify the real bottleneck by profiling (not guessing). |
| P-04 | Latency percentiles for single-bond API calls reported. |

## D. Defense readiness (20%)
| ID | Criterion |
|---|---|
| D-01 | DECISIONS_LOG has a rationale + alternatives for every major decision. |
| D-02 | "Modified constraint" drills documented (e.g., add a day-count, change compounding, double batch size) with the files to touch. |
| D-03 | `docs/AI_AUDIT_LOG.md` contains ≥ 1 *genuine* AI-error incident captured during the build. |

## Definition of "project complete"
All P0 criteria above verified by evidence in `docs/PHASE_REPORTS/`, ACCEPTANCE_CHECKLIST.md fully ticked with evidence links, and frozen commit SHA recorded.
