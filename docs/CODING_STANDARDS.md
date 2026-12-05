# CODING_STANDARDS.md

## Language & tooling
- Python 3.12, full type hints, `mypy --strict` clean, `ruff check` + `ruff format` clean (config in `pyproject.toml`).
- Line length 100. Docstrings (Google style) on every public function/class stating **units, conventions, and error conditions**.

## Naming
- Modules/functions `snake_case`; classes `PascalCase`; constants `UPPER_SNAKE`; enums `PascalCase` with `UPPER_SNAKE` members matching API strings.
- Names carry meaning and units: `accrued_interest`, `yield_decimal` (0.08 = 8%), `dcf`, `t_years`, `bp`.

## Numeric rules (critical)
1. **Never** construct `Decimal` from a `float`. Use `Decimal(str)` or ints. A lint test greps for `Decimal(` with float literals.
2. Reference engine: no `float` anywhere in `dates/`, `pricing/`, `curves/` (reference path), `demand/` money math. Exception: `demand/` bootstrap/OLS uses NumPy float64 — convert at the boundary and document it.
3. One central `Decimal` context (precision ≥ 40, `ROUND_HALF_EVEN`) set via `money.py` using `decimal.localcontext()`; never mutate the global context.
4. Round only at output via `money.quantize_price()` etc. Never round intermediates to "make a test pass".
5. Tolerances are named constants in `config.py` with comments on why that magnitude.
6. Floating-point fast path: fixed operation order, no `fastmath`, no `float32`, no reductions across bonds.

## Date rules
- Use `datetime.date` only. No naive datetimes, no timezones, no `date.today()` in core (settlement/valuation dates are inputs).
- All day-count logic centralised in `dates/daycount.py`; no ad hoc `(d2-d1).days/365` anywhere else.

## Design rules
- Pure functions in the core; dataclasses `frozen=True, slots=True` for domain objects.
- No global mutable state. No singletons holding results. Caches are explicit, keyed by canonical hash, and bounded.
- Dependency direction per SYSTEM_ARCHITECTURE §1; enforced by an import-linter-style test.
- Functions ≤ 60 lines, modules ≤ 400 lines, cyclomatic complexity ≤ 10 (ruff `C901`).
- Errors: raise typed exceptions from `errors.py`; never `except Exception: pass`; never return `None` to signal failure.
- No `print` outside `cli/`. Use structured logging; never log payloads or secrets.
- No `eval/exec/pickle` on external data. No `subprocess` with shell. No `assert` for input validation (asserts are stripped under `-O`).

## Tests-as-code rules
- No test may assert a value that was simply copied from our own output. Expected values come from independent derivation (documented) or an independent oracle.
- No `pytest.skip` to hide failures; skips only for optional oracle with an explicit reason and a counted report.
- No `xfail` without a linked issue in DECISIONS_LOG.

## Git rules
- Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `perf:`, `refactor:`, `chore:`).
- One logical change per commit; tests in the same commit as the code.
- Tag `phase-N-complete` after the gate passes. Never rewrite published history after the submission SHA is communicated.

## Documentation rules
- Every convention implemented has a one-paragraph reference note (formula + source standard name) in `docs/CONVENTIONS.md` (create in Phase 1). Cite standard names (e.g., "ISDA 2006 Definitions 30/360 Bond Basis") only if you can state the rule precisely; never invent section numbers.
