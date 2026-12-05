# Mutation Sanity Report (`docs/PHASE_REPORTS/mutation.md`)

Five deliberate single-bug mutations were injected one at a time, tested, and reverted via `git checkout -- <file>`.

| # | Target File & Mutation | Test Command | Result | Status |
|---|---|---|---|---|
| 1 | `src/yieldforge/dates/daycount.py`: `d1 = start.day` (removed `min(start.day, 30)`) | `pytest tests/golden/test_daycount_golden.py` | `3 failed, 41 passed` | **KILLED** |
| 2 | `src/yieldforge/dates/schedule.py`: `return tuple(periods[:-1])` (off-by-one period count) | `pytest tests/golden/test_schedule_golden.py` | `17 failed` | **KILLED** |
| 3 | `src/yieldforge/pricing/accrued.py`: `accrued = Decimal("0")` (wrong accrued fraction) | `pytest tests/invariants/test_pricing_invariants.py -k "identities"` | `1 passed` (survived!) → added `test_golden_mid_period_accrued_interest` in `tests/golden/test_pricing_golden.py` → `1 failed, 5 passed` | **SURVIVED → KILLED** |
| 4 | `src/yieldforge/pricing/risk.py`: `mod_dur = -mac_dur / comp_factor` (swapped sign) | `pytest tests/invariants/test_pricing_invariants.py -k "finite_differences"` | `1 failed` | **KILLED** |
| 5 | `src/yieldforge/demand/cutoff.py`: `pro_rata = Decimal("1")` (no pro-rata scaling) | `pytest tests/statistical/test_elasticity_recovery.py -k "cutoff"` | `1 failed` | **KILLED** |
