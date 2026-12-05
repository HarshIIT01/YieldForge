# EVALUATION_PLAN.md — how quality and performance are measured

"AI quality" here means **numerical correctness, statistical calibration and measured performance**. Every number reported anywhere (README, SUBMISSION) must come from a file under `benchmarks/results/` produced by `make bench` (or a test report), with the environment captured.

## 1. Correctness evaluation
| Eval | Method | Metric / pass rule |
|---|---|---|
| Day-count golden | ≥ 40 hand-derived cases across all 6 conventions, incl. leap/EOM | exact equality |
| Schedule golden | ≥ 15 term sheets with hand-written expected schedules (stubs, EOM, holidays, MF/F/P) | exact date equality |
| Price/yield golden | Closed-form cases (par bond, zero-coupon, one-period bond, perpetuity limit sanity) | |Δ| ≤ 1e-10 |
| Property tests | Hypothesis generators for valid term sheets | round-trip, monotonicity, identities (SUCCESS_CRITERIA C-02…C-09) |
| Differential (internal) | Reference vs fast on ≥ 100k random valid bonds | report max, mean, p99 relative error + worst case; fail if > tolerance |
| Differential (external, optional) | QuantLib oracle on a sample, convention-matched | report agreement; investigate every disagreement (it may be our bug **or** a convention mismatch — document which) |
| Determinism | 3 runs × {1, 4 workers} × 2 processes | identical `output_hash` |
| Adversarial | See TESTING_STRATEGY §adversarial | no `INTERNAL_ERROR`, no crash, structured errors |

## 2. Statistical evaluation (elasticity)
- **Parameter recovery:** ≥ 200 seeded synthetic books with known ε across ε ∈ {0.5, 1, 2, 5, 10} and sizes N ∈ {50, 500, 5000}. Report bias, RMSE.
- **CI calibration:** empirical coverage of the 95% CI (target 90–99%); plot-free table is fine.
- **Misspecification test:** non-power-law DGP → `fit_warning` should fire in a measurable fraction; report rate.
- **Cut-off correctness:** compare against brute-force allotment computed independently in the test.

## 3. Performance evaluation
Protocol (`benchmarks/bench_engine.py`):
1. Record environment: CPU model, physical/logical cores, RAM, OS, Python, NumPy, Docker or bare metal, power mode if known.
2. Dataset: seeded synthetic bonds at N ∈ {1k, 10k, 100k, 1M}.
3. Warm-up 3 runs discarded; measure ≥ 30 runs (≥ 5 for 1M); use `perf_counter_ns`.
4. Report p50/p95/p99 latency, throughput (bonds/s), stage breakdown (schedule gen / packing / discount / serialize), speed-up of fast over reference **on the same data**.
5. Worker scaling: 1, 2, 4, … up to cores; report parallel efficiency honestly (including when it is poor).
6. API latency: single-bond `/v1/price` p50/p95/p99 over ≥ 1,000 requests (local, same machine; say so).
7. Profile (`cProfile` / `py-spy` if available) to name the true bottleneck before writing §7 of SUBMISSION.
8. Results saved as JSON + short Markdown table. Never edit by hand.

## 4. Engineering evaluation
`ruff`, `mypy --strict`, coverage report, `pip-audit`, Docker clean build time, `make run` wall time on a cold container (record).

## 5. Optional LLM extractor evaluation (only if FR-44 built)
Hand-labelled set (≥ 30), field-level precision/recall, hallucination rate, injection test cases (text containing "ignore previous instructions"), JSON-validity rate. If not built, state "not implemented".

## 6. Reporting rules
- Report failures and weak results honestly (e.g., "fast path max rel error 3.2e-12 on random bonds; worst case is X").
- Distinguish **measured** vs **estimated**; estimates are labelled "estimate" and justified.
- Keep raw outputs for the defense session.
