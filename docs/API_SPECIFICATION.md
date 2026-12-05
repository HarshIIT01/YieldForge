# API_SPECIFICATION.md

Base path `/v1`. JSON only. **All decimals are strings** (e.g. `"101.25000000"`), dates are `YYYY-MM-DD`. OpenAPI auto-generated at `/docs`; contract tests assert required fields, enums, and status codes on the generated OpenAPI schema plus example payload round-trips.

## Conventions
- Enums (uppercase strings): `day_count` ∈ `ACT_365F, ACT_360, THIRTY_360_BOND, THIRTY_E_360, ACT_ACT_ISDA, ACT_ACT_ICMA`; `business_day` ∈ `FOLLOWING, MODIFIED_FOLLOWING, PRECEDING, UNADJUSTED`; `frequency` ∈ `1,2,4,12` (payments/yr); `stub` ∈ `SHORT_FIRST, LONG_FIRST, SHORT_LAST, LONG_LAST`; `engine` ∈ `reference, fast` (default `reference` for single calls, `fast` for batch).
- Error shape (all non-2xx): `{"error":{"code":"...","message":"...","details":{...}}}`.
- Idempotent: every endpoint is a pure function of its body (no hidden state), except those that explicitly persist.
- Limits (configurable): max JSON body 10 MB, max JSON `/v1/batch` rows 10,000; large batches use `multipart/form-data` CSV (streamed to temp file, unlinked in `finally`, default max 1,000,000 rows / 500 MB) with NDJSON response; max bids 1,000,000.

## Shared objects
```jsonc
TermSheet = {
  "external_ref": "string?",
  "face_value": "100.00",
  "coupon_rate": "0.0825",              // annual, decimal fraction; "0" allowed for zero-coupon
  "structure": "FIXED | ZERO | STEPPED | AMORTIZING",
  "frequency": 2,
  "day_count": "ACT_ACT_ICMA",
  "business_day": "MODIFIED_FOLLOWING",
  "calendar": "WEEKENDS | <name of uploaded/sample calendar>",
  "end_of_month": false,
  "issue_date": "2024-03-15",
  "first_coupon_date": "2024-09-15",     // optional
  "maturity_date": "2029-03-15",
  "stub": "SHORT_FIRST",                 // optional, default SHORT_FIRST
  "redemption_pct": "100",
  "step_schedule": [{"from":"2026-03-15","rate":"0.09"}],            // STEPPED only
  "amortization": [{"date":"2027-03-15","principal_pct":"25"}]       // AMORTIZING only
}
CurveRef = { "curve_id": 1 } | { "points": [{"tenor_years":"0.5","zero_rate":"0.065"}, ...], "as_of":"2026-12-05", "interpolation":"LINEAR_ZERO", "flat_extrapolation": false }
Money rounding: price fields 8 dp by default (config), rates 12 dp.
```

## Endpoints

### `GET /health` → `{"status":"ok","version":"...","commit":"..."}`
### `GET /v1/conventions` → lists supported enums, rounding policy, solver tolerances.

### `POST /v1/schedule`
Req `{ "term_sheet": TermSheet }` → Res
```jsonc
{ "periods":[{"index":1,"accrual_start":"..","accrual_end":"..","payment_date":"..","dcf":"0.50000000",
              "coupon_rate":"0.0825","coupon_amount":"4.12500000","principal":"0","outstanding_before":"100"}],
  "cashflows":[{"date":"..","coupon":"..","principal":".."}],
  "input_hash":"sha256:..." }
```

### `POST /v1/price`  (yield → price)
Req `{ "term_sheet":TermSheet, "settlement_date":"2026-12-07", "yield":"0.0790", "engine":"reference" }`
Res
```jsonc
{ "clean_price":"..","dirty_price":"..","accrued_interest":"..","accrual_days":0,
  "risk":{"macaulay_duration":"..","modified_duration":"..","convexity":"..","dv01":".."},
  "pv_table":[{"date":"..","amount":"..","t":"..","df":"..","pv":".."}],
  "manifest":{"input_hash":"..","output_hash":"..","code_version":".."} }
```

### `POST /v1/yield`  (clean price → yield)
Req `{ "term_sheet", "settlement_date", "clean_price":"98.50" }` → Res `{ "yield":"..","iterations":int,"residual":"..", "price_check":"..", "manifest":{..} }`
Errors: `SOLVER_NO_BRACKET`, `SOLVER_NO_CONVERGENCE`.

### `POST /v1/price/curve`  (curve discounting)
Req `{ "term_sheet","settlement_date","curve":CurveRef,"z_spread":"0.0000" }` → price fields + `pv_table` with `df`.

### `POST /v1/spread`  (clean price → z-spread)
Req `{ "term_sheet","settlement_date","curve":CurveRef,"clean_price":".." }` → `{ "z_spread":"..","residual":".." }`

### `POST /v1/curves` (persist) / `GET /v1/curves/{id}`
Validates monotone tenors, positive tenor, rates in sane bounds; returns `curve_id`, `curve_hash`.

### `POST /v1/batch`
Two modes:
1. JSON (max 10,000 rows): `{ "items":[{"term_sheet","settlement_date","yield"|"clean_price"}...], "curve":CurveRef?, "z_spread":"0.0000"?, "engine":"fast", "workers":4 }`
2. `multipart/form-data` CSV upload (`data/schemas/bonds.schema.md`, streamed in chunks, default max 1,000,000 rows / 500 MB).
Res (streamed NDJSON via `Accept: application/x-ndjson`, required for > 10,000 rows; JSON capped at 10,000 rows):
```jsonc
{ "status":"completed_with_errors","n_items":10000,"n_errors":3,
  "results":[{"index":0,"clean_price":"..","dirty_price":"..","accrued_interest":"..","yield":"..","z_spread":null,"macaulay_duration":"..","modified_duration":"..","convexity":"..","dv01":".."}],
  "errors":[{"index":17,"code":"INVALID_DATE_ORDER","message":".."}],
  "manifest":{"input_hash":"..","output_hash":"..","engine":"fast","workers":4,"fallback_count":0,"code_version":".."} }
```
Index order is input order. Output must be identical for any `workers`.

### `POST /v1/batch/verify`  (parity)
Req same as batch (≤ configured sample size) → runs both engines, returns `{ "max_rel_error":"..","p99_rel_error":"..","worst_item":int,"tolerance":"..","passed":bool }`.

### `POST /v1/demand/elasticity`
Req
```jsonc
{ "term_sheet":TermSheet, "settlement_date":"..",
  "bids":[{"bid_yield":"0.0810","quantity":"250000"}],     // or {"book_id":1}
  "target_size":"5000000", "seed":42, "n_bootstrap":1000, "confidence":"0.95" }
```
Res
```jsonc
{ "demand_curve":[{"price":"..","yield":"..","cumulative_quantity":".."}],
  "elasticity":{"epsilon":"..","ci_low":"..","ci_high":"..","std_err":"..","r_squared":"..","n_points":int,"fit_warning":null},
  "local_elasticity":[{"price_from":"..","price_to":"..","arc_elasticity":".."}],
  "cutoff":{"yield":"..","price":"..","oversubscription":"..","wa_allotment_yield":"..","proceeds":"..","allotted":"..","insufficient_demand":false},
  "sensitivity":{"delta_demand_per_bp":"..","delta_demand_per_bp_model":".."},
  "manifest":{..} }
```
Errors: `EMPTY_BOOK` (4xx). Note: `INSUFFICIENT_DEMAND` is returned as a response flag (`insufficient_demand: true`, HTTP 200) with full allotment; `< 3` distinct price points or `ε̂ ≤ 0` returns HTTP 200 with `elasticity.epsilon/ci_* = null` and `fit_warning = "DEGENERATE_FIT"`.

### `POST /v1/batch/csv?engine=fast&workers=1`
Accepts `text/csv` or `multipart/form-data` CSV batch upload (`FIXED`/`ZERO`), returning the standard batch pricing response and persisting the run manifest to SQLite.

### `GET /v1/runs/{run_id}` / `GET /v1/runs?limit=20`
Lists or fetches SQLite-persisted run manifests (`404 NOT_FOUND` if missing).

## Error codes (stable)
`INVALID_TERM_SHEET, INVALID_DATE_ORDER, UNSUPPORTED_CONVENTION, SETTLEMENT_AFTER_MATURITY, SETTLEMENT_BEFORE_ISSUE, NEGATIVE_OR_ZERO_FACE, YIELD_OUT_OF_BOUNDS, SOLVER_NO_BRACKET, SOLVER_NO_CONVERGENCE, CURVE_INVALID, CURVE_EXTRAPOLATION_LIMIT, EMPTY_BOOK, PAYLOAD_TOO_LARGE, UNAUTHORIZED, NOT_FOUND, RATE_LIMITED, TIMEOUT, INTERNAL_ERROR`.
`INTERNAL_ERROR` must never be returned for user-input problems; tests fuzz for it.
