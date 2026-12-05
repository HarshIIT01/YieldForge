# AI Audit Log

Every real AI-generated error encountered during development (wrong formula, bad assumption, subtle bug, flaky test) is appended below using the format:

- **Date / Phase:**
- **What was generated:**
- **Why it was wrong:**
- **How it was detected:**
- **The fix:**
- **Regression test:**

---

### Incident 1 — Non-root Docker container cache permission failure
- **Date / Phase:** 2026-12-05 / Phase 0
- **What was generated:** Initial `Dockerfile` switched to non-root user `yieldforge` (`uid=10001`) with `WORKDIR /app` owned by `root`, without configuring writable cache directories for `ruff`, `mypy`, or `coverage`.
- **Why it was wrong:** Running `ruff check src tests` inside the container attempted to write `/app/.ruff_cache` and failed with `Permission denied (os error 13)`.
- **How it was detected:** Executing the Phase 0 gate inside `yieldforge:phase0` failed immediately on `ruff check`.
- **The fix:** Set `RUFF_CACHE_DIR=/tmp/.ruff_cache`, `MYPY_CACHE_DIR=/tmp/.mypy_cache`, and `COVERAGE_FILE=/tmp/.coverage` in `Dockerfile` (keeping `/app` read-only-friendly), and passed `-o cache_dir=/tmp/.pytest_cache` to `pytest`.
- **Regression test:** Re-ran `docker build` and `docker run --rm yieldforge:phase0 sh -c "id && ruff check src tests && ruff format --check src tests && mypy --strict src tests && pytest -o cache_dir=/tmp/.pytest_cache --cov=yieldforge && python -m yieldforge.cli.main"` — exited 0 as `uid=10001(yieldforge)`.

### Incident 2 — Exception class shadowing Python builtin `TimeoutError`
- **Date / Phase:** 2026-12-05 / Phase 0
- **What was generated:** `class TimeoutError(YieldForgeError)` in `src/yieldforge/errors.py`.
- **Why it was wrong:** Shadowed the Python built-in `TimeoutError` (`ruff` rule `A001`), which risks catching or raising the wrong exception type in concurrent/batch timeout handling.
- **How it was detected:** `ruff check src tests` in the Phase 0 gate flagged `A001 Variable TimeoutError is shadowing a Python builtin`.
- **The fix:** Renamed the class to `BatchTimeoutError` in `src/yieldforge/errors.py`.
- **Regression test:** `ruff check src tests` and `mypy --strict src tests` passed with 0 errors.

### Incident 3 — Formatting and import-order violations in initial Phase 0 files
- **Date / Phase:** 2026-12-05 / Phase 0
- **What was generated:** A 103-character line in `src/yieldforge/money.py` (exceeding the 100-char limit) and unsorted stdlib imports in `tests/unit/test_phase0_smoke.py` (`from decimal import Decimal` before `import decimal`).
- **Why it was wrong:** Violated `CODING_STANDARDS.md` line-length (100) and `ruff` `E501` / `I001` / `ruff format` rules.
- **How it was detected:** `ruff check src tests` and `ruff format --check src tests` failed during Phase 0 gate runs.
- **The fix:** Wrapped the long string in `src/yieldforge/money.py` and reordered imports in `tests/unit/test_phase0_smoke.py`.
- **Regression test:** `ruff check src tests` and `ruff format --check src tests` both passed across all 21 files.

### Incident 4 — Golden test expected values computed at default 28-digit Decimal precision
- **Date / Phase:** 2026-12-05 / Phase 1
- **What was generated:** `BASIC_GOLDEN_CASES` in `tests/golden/test_daycount_golden.py` evaluated `Decimal(181) / Decimal(365)` at module import time (default 28-digit `Decimal` context), then asserted `<= 1e-35` against `year_fraction(...)` (which runs at 40-digit `decimal_context()`).
- **Why it was wrong:** 28-digit division differs from 40-digit division at `~1e-29`, causing 25 false failures against the `1e-35` assertion.
- **How it was detected:** `pytest` Phase 1 gate run failed 25 parameterized cases in `test_basic_daycount_golden`.
- **The fix:** Stored exact rational `fractions.Fraction` values in `BASIC_GOLDEN_CASES` and converted `Decimal(num) / Decimal(den)` inside `decimal_context()`.
- **Regression test:** All parameterized cases in `tests/golden/test_daycount_golden.py` pass within `1e-35`.

### Incident 5 — `YieldForgeError` unpicklable across `spawn` `ProcessPoolExecutor`
- **Date / Phase:** 2026-12-05 / Phase 4
- **What was generated:** `YieldForgeError.__init__(self, code, message, details=None)` called `super().__init__(message)` without defining `__reduce__`.
- **Why it was wrong:** Python's `BaseException.__reduce__` reconstructs exceptions using `self.args` (`(message,)`), which fails with `TypeError: missing 1 required positional argument: 'message'` when unpickled in a `spawn` worker process.
- **How it was detected:** `tests/adversarial/test_batch_adversarial.py::test_batch_error_isolation` with `workers=2` crashed with `BrokenProcessPool` in the Phase 4 test run.
- **The fix:** Added `YieldForgeError.__reduce__` returning `(self.__class__, (self.code, self.message, self.details))`.
- **Regression test:** `tests/adversarial/test_batch_adversarial.py::test_batch_error_isolation` with `workers=2` passes.

### Incident 6 — Truncated Pareto DGP in synthetic elasticity test biased OLS slope
- **Date / Phase:** 2026-12-05 / Phase 5
- **What was generated:** `_synthetic_pareto_priced_bids` in `tests/statistical/test_elasticity_recovery.py` drew `u = rng.uniform(0.02, 1.0)`.
- **Why it was wrong:** Truncating `u >= 0.02` caps reservation prices and bends `ln D(P)` sharply downward at high prices (`D(P) ∝ (P_min/P)^ε − 0.02`), biasing `ε̂` upward (`2.28` vs `2.00`) and reducing 95% CI coverage to `78.5%`.
- **How it was detected:** `test_elasticity_parameter_recovery_and_ci_coverage` failed with `mean_est=2.2805` and `coverage=0.785`.
- **The fix:** Used untruncated `u = 1.0 - rng.random(size=n_bids)` so the DGP obeys `D(P) ∝ P^(−ε)` across the support.
- **Regression test:** `tests/statistical/test_elasticity_recovery.py` re-run to verify unbiased recovery and CI coverage.

### Incident 7 — Synthetic bid-book generator clamped 121/200 bids at `0.010000`
- **Date / Phase:** 2026-12-05 / Hardening
- **What was generated:** `_write_bidbook_sample` in `scripts/generate_sample_data.py` converted Pareto prices via a linear proxy clamped to `max(0.01, ...)`.
- **Why it was wrong:** 121 of 200 bids (`6,629,000` of `11,041,000` quantity) piled up at `0.010000`, causing `cutoff_yield` to hit the artificial `0.010000` clamp.
- **How it was detected:** Post-Phase 6 audit of `cutoff_yield=0.010000` in demo output.
- **The fix:** Inverted exact prices via `yield_from_price` with `p_min=92.0`, `true_epsilon=4.0`, and no artificial `0.01` clamp.
- **Regression test:** `tests/unit/test_phase0_smoke.py::test_cli_demo_phase0` asserts `cutoff_yield=0.010000` does not occur.

### Incident 8 — Mutation-sanity edits left un-reverted in `8dc0112`
- **Date / Phase:** 2026-12-05 / Post-Hardening Verification
- **What was generated:** Deliberate mutation-test edits in `daycount.py`, `schedule.py`, `accrued.py`, `risk.py`, and `cutoff.py` were not reverted before committing `8dc0112`.
- **Why it was wrong:** Left broken financial math in `src/yieldforge/` (`periods[:-1]`, `accrued=0`, `-mac_dur`, `pro_rata=1`, `d1=start.day`).
- **How it was detected:** Running `docker build -t yieldforge:local . && docker run --rm yieldforge:local` failed with `ValidationError: settlement_date outside schedule.`, and `ruff` + `git grep MUTATION` flagged all 5 edits.
- **The fix:** Reverted all 5 mutations and re-verified with `docker build`, `ruff`, `mypy --strict`, and `pytest`.
- **Regression test:** Full `ruff`, `mypy --strict`, `pytest`, and `docker run --rm yieldforge:local` pass cleanly.
