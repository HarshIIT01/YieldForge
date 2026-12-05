# TESTING_STRATEGY.md

Goal: tests that would **fail if the code were wrong**. Passing is meaningless unless the test can fail.

## 1. Test pyramid and locations
| Layer | Folder | Tooling | Purpose |
|---|---|---|---|
| Unit | `tests/unit` | pytest | Each function in isolation |
| Golden | `tests/golden` | pytest | Independently derived expected values |
| Invariant | `tests/invariants` | pytest | Always-true identities & determinism & concurrency |
| Property | `tests/property` | Hypothesis | Generated valid/invalid inputs |
| Differential | `tests/differential` | pytest | Reference vs fast; optional QuantLib oracle |
| Statistical | `tests/statistical` | pytest, seeds | Elasticity recovery & CI coverage |
| Adversarial | `tests/adversarial` | pytest | Malformed, extreme, hostile input |
| Integration | `tests/integration` | pytest + httpx | API, CLI, DB end-to-end |

## 2. Golden-test derivation rule
Each golden case contains a comment block showing how the expected number was derived **without running our code** (hand arithmetic, closed form, or an external reference such as a published standard's worked example you can state precisely). Example derivations:
- Zero-coupon, 1 year, annual compounding, yield 8%: price = 100 / 1.08.
- Par bond identity: coupon = yield on a coupon date ⇒ clean = 100.
- ACT/365F Feb-leap case: days / 365 exactly.
If an expected value cannot be derived independently, mark the test `oracle`-based and cross-check with a second independent method (e.g., brute-force summation implemented separately in the test file).

## 3. Invariants to encode (non-exhaustive; map to SUCCESS_CRITERIA)
Schedule: strictly increasing dates; first period starts at issue; last accrual end = unadjusted maturity; pay date ≥ accrual end; Σ principal = face×redemption; EOM obeyed; no period with non-positive length; DCF > 0.
Pricing: dirty = clean + accrued; dirty = Σ PV; price ↓ in yield; round trip; accrued ≥ 0 and ≤ next coupon amount; at maturity-1day dirty ≈ redemption + final coupon discounted correctly; zero-coupon accrued = 0 (or per stated convention); duration ≤ time to maturity for bullets; DV01 sign.
Curve: DF(0)=1; pillar exactness; monotone DF for non-negative rates; extrapolation policy enforced.
Batch: output length = input length; ordering stable; error isolation; worker-count independence.
Elasticity: ε recovery; CI coverage; cutoff allotment ≤ target; Σ allotted ≤ Σ bids; monotone in target size.

## 4. Adversarial catalogue (must all be tested)
Dates: leap day maturity (29 Feb), 31st-of-month starts, EOM schedules, issue = settlement, settlement = coupon date, settlement = maturity−1 day, settlement ≥ maturity, settlement < issue, 1-day bond, 100-year bond, holiday-adjacent dates, holiday on maturity, weekend maturity under each BDC, MF crossing month end.
Numbers: yield = 0, negative yield (> −frequency), yield at/below −frequency, 1000% yield, price ≈ 0, price huge, tiny coupons, 0 coupon FIXED, face 1e-6 and 1e12, 12-per-year frequency.
Structure: stepped with unsorted steps, amortization summing to ≠100%, duplicate dates, empty schedule.
Batch: 100k rows with 1% poison rows (bad enums, bad dates, NaN-like strings, huge numbers, injection strings), duplicate ids, empty batch, 1-row batch.
Curve: single point, non-monotone tenors, negative tenor, duplicate tenors, extrapolation beyond last pillar, rates at bounds.
Elasticity: empty book, one bid, all bids same yield, all quantities equal, huge quantity skew (one whale), target > total demand, target = 0, bids outside curve range, ties.
API: oversized body, wrong content-type, unknown fields, SQL/CSV/formula injection strings, Unicode edge cases, concurrent identical requests (same hash).
Concurrency: N threads pricing the same sheet; `workers=1` vs `workers=N`; run in two processes.

## 5. Property-test generators
Hypothesis strategies build **valid** term sheets by construction (issue < maturity, frequency-aligned maturity or explicit stub, calendars from a fixed set) and separately **invalid** ones by mutation. Settings: `max_examples` ≥ 200 locally, ≥ 1,000 in `make test-full`; `derandomize=True` for CI determinism, seed printed on failure.

## 6. Coverage and mutation sanity
- `pytest --cov` ≥ 90% line (and branch where feasible) for `dates/ pricing/ curves/ demand/`.
- Manual mutation sanity (Phase 7): deliberately break 5 formulas (e.g., swap day-count, off-by-one period) and confirm tests fail; record in the phase report. (`mutmut` allowed only if it installs cleanly.)

## 7. Honesty rules for tests
- Do not weaken a failing test; fix the code or document a justified spec correction in DECISIONS_LOG.
- Never snapshot our own output as "expected" without independent derivation.
- Report the full test count, skips and xfails in every phase report.

## 8. Commands
`make test` (fast), `make test-full` (property-heavy, statistical), `make lint`, `make typecheck`, `make bench`.
