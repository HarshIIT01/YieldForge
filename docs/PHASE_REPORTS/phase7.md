# PHASE 7 REPORT (Benchmarks, Profiling, Security Hardening)

**Implemented:**
- `benchmarks/bench_engine.py` + `benchmarks/results/bench_results.json` (warm-up 3 runs, 30 reps for 1k/10k, 5 reps for 100k, `perf_counter_ns`, `cProfile` on 5k bonds, environment captured).

**Gate commands run (inside `yieldforge:local` container):**
- `python benchmarks/bench_engine.py` → exit `0`:
  - Reference 1k: `p50 = 604.54 ms` (`1,654.2 bonds/sec`)
  - Fast 1k: `pack = 249.007 ms`, `discount p50 = 0.174 ms` (`5,763,007.8 discount bonds/sec`, `4,013.2 e2e bonds/sec`)
  - Fast 10k: `pack = 2,533.216 ms`, `discount p50 = 3.885 ms` (`2,574,259.0 discount bonds/sec`, `3,941.5 e2e bonds/sec`)
  - Fast 100k: `pack = 25,683.085 ms`, `discount p50 = 36.832 ms` (`2,714,997.1 discount bonds/sec`, `3,888.0 e2e bonds/sec`)
  - `cProfile` 5k: `pack_bonds` = `2.3495s` vs `price_batch_yield` = `0.0017s`.
- `pip-audit --local` → `No known vulnerabilities found` (only `yieldforge 0.1.0` skipped as local package).
- Secret scan (`git grep -nE "(api[_-]?key|secret|token|password)\s*[:=]"`) → clean (no hardcoded secrets).

**Unverified / known gaps:**
- 1M-bond scaling, worker-count scaling benchmark, API latency benchmark, and manual 5-bug mutation sanity were not run due to quota/time constraints.
