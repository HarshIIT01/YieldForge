# SYSTEM_ARCHITECTURE.md

## 1. Layered view
```
            ┌──────────── Interfaces ────────────┐
            │  CLI (demo)   REST API   Web UI    │
            └──────────────┬─────────────────────┘
                           │ typed requests (pydantic)
            ┌──────────────▼─────────────────────┐
            │  Application services (orchestration)│  run manifest, batching, persistence
            └──┬──────────┬───────────┬──────────┘
               │          │           │
      ┌────────▼───┐ ┌────▼─────┐ ┌───▼────────┐
      │ dates/     │ │ curves/  │ │ demand/    │   pure domain logic, no I/O
      │ daycount   │ │ zero     │ │ bookbuild  │
      │ calendar   │ │ interp   │ │ elasticity │
      │ schedule   │ │ spread   │ │ bootstrap  │
      └────────┬───┘ └────┬─────┘ └───┬────────┘
               │          │           │
            ┌──▼──────────▼───────────▼──┐
            │ pricing/ (reference, Decimal)│  authoritative truth
            └──────────────┬──────────────┘
                           │ parity-tested
            ┌──────────────▼──────────────┐
            │ fast/ (NumPy, float64)       │  throughput path
            └──────────────────────────────┘
   storage/ (sqlite3) and io/ (CSV/JSON) sit at the edge; core never imports them.
```
**Dependency rule:** arrows only point downward/inward. `domain/`, `dates/`, `pricing/`, `curves/`, `demand/`, `fast/` must not import `api/`, `storage/`, `io/`, `cli/`.
**Import matrix:**
- `dates` → `domain`
- `pricing` → `domain`, `dates` (never imports `fast`)
- `curves` → `domain`, `dates`, `pricing`
- `demand` → `domain`, `dates`, `pricing`
- `fast` → `domain`, `dates`, `pricing.cashflows` (never `services`, `api`, `storage`, `io`)
- `services` → composes all core/io/storage
- `api` / `cli` → `services` only

## 2. Core data flow (price one bond)
1. Request → validated `TermSheet` (strict pydantic + domain validators).
2. `dates.schedule.build_schedule(term_sheet, calendar)` → ordered `Period` list (accrual start/end, pay date, DCF, principal, coupon rate).
3. `pricing.cashflows.build_cashflows(schedule)` → `CashFlow` list.
4. Given `settlement`, locate the current period; compute accrued; compute time-to-cash-flow for each future cash flow from day-count fractions.
5. Discount: yield path (periodic compounding at coupon frequency) or curve path (DF × exp(−z·t)).
6. Output: clean, dirty, accrued, risk measures, plus the full PV table (auditable).

## 3. Two engines, one truth
| | Reference | Fast |
|---|---|---|
| Arithmetic | `Decimal`, context prec ≥ 40 | float64 NumPy |
| Purpose | Define correct, audit, golden tests | Throughput |
| Structure | per-bond Python | flattened cash-flow arrays + `np.add.reduceat` segments |
| Guarantee | exact identities (dirty = Σ PV) | |Δ| vs reference bounded and reported |
Schedules are generated once per bond (pure Python dates), packed into contiguous arrays (`packing.py`), then priced vectorized. Schedule cache is keyed by canonical term-sheet hash.
> **Note (`fast/packing.py`):** Guard zero-length segments before calling `np.add.reduceat`, because `np.add.reduceat` returns the next element when `indices[i] >= indices[i+1]` instead of `0`. Test with a bond having no future cash flows.

## 4. Determinism model
- No wall-clock, randomness, locale, or dict-order dependence in results.
- Randomness only in elasticity bootstrap, via explicit seed → `Generator(PCG64(seed))`.
- Batch output is sorted by input index; parallel chunks are merged by index; floating-point reductions are within a bond (never across bonds), so worker count cannot change results.
- Canonical JSON (sorted keys, Decimals as fixed strings, ISO dates) → SHA-256 `output_hash` in the run manifest.

## 5. Numeric policy
- Reference: `Decimal` end to end; fractional powers via `Decimal.__pow__` at context precision; **never** `Decimal(float)`.
- Rounding only at output boundary, documented per field (price to 8 dp default; configurable). Intermediate values unrounded.
- Fast: float64; no `float32`; no fast-math; fixed operation order; document tolerance.

## 6. Solvers
Brent's method with bracketing on `[y_lo, y_hi]` (y_lo > −frequency), monotonic price in yield guarantees a unique root; max iterations and tolerance configurable; failure → typed error `SOLVER_NO_BRACKET` / `SOLVER_NO_CONVERGENCE`. Newton is not used for the authoritative path.

## 7. Concurrency
- Core functions are pure and stateless ⇒ thread-safe.
- Batch: split into index-ordered chunks → `ProcessPoolExecutor` for schedule generation (pure Python, GIL-bound); NumPy pricing per chunk. Worker count configurable; `workers=1` must equal `workers=N` bit-for-bit.
- API: stateless handlers; SQLite writes serialized via a single connection/lock per process with WAL mode.

## 8. Error model
Typed exceptions in `errors.py` → mapped to structured API errors `{code, message, details, index?}`. Batch errors are per-row; the batch status is `completed_with_errors` if any row failed.

## 9. Observability
Structured JSON logs (no PII/secrets), per-run manifest, timing spans for schedule/pack/price stages (used by benchmarks).

## 10. Scale-out proposal (documentation only, for SUBMISSION §7)
Bottleneck at 10×: schedule generation (Python date arithmetic) and result serialization, not discounting. Remedy: cache/memoize schedules by term-sheet hash, persist packed arrays (Arrow/NPY), shard by instrument id across workers, stream NDJSON, optionally port schedule generation to a compiled language. *Only claim measured bottlenecks that profiling confirmed.*
