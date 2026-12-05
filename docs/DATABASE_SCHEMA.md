# DATABASE_SCHEMA.md — SQLite (stdlib `sqlite3`, WAL mode)

The pricing core never touches the DB. Persistence exists for **auditability and reproducibility** of runs (FR-43, P1). Money/rates are stored as **TEXT decimal strings**, never REAL.

## Conventions
- IDs: INTEGER PRIMARY KEY for local rows; run ids are UUID4 TEXT (generated at the service edge, *not* used inside any hashed output).
- Timestamps: ISO-8601 UTC TEXT; **never** part of `output_hash`.
- Foreign keys ON (`PRAGMA foreign_keys=ON`). Migrations are plain SQL files applied in order and recorded in `schema_migrations`.

## DDL (migration 001_init.sql)
```sql
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);

CREATE TABLE instruments (
  id INTEGER PRIMARY KEY,
  external_ref TEXT,                        -- caller's id, free text, not unique
  term_sheet_json TEXT NOT NULL,            -- canonical JSON
  term_sheet_hash TEXT NOT NULL UNIQUE,     -- sha256 of canonical JSON
  created_at TEXT NOT NULL
);

CREATE TABLE calendars (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  is_sample INTEGER NOT NULL DEFAULT 0      -- 1 = synthetic/sample, not official
);
CREATE TABLE calendar_holidays (
  calendar_id INTEGER NOT NULL REFERENCES calendars(id) ON DELETE CASCADE,
  holiday_date TEXT NOT NULL,               -- YYYY-MM-DD
  PRIMARY KEY (calendar_id, holiday_date)
);

CREATE TABLE curves (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  as_of_date TEXT NOT NULL,
  compounding TEXT NOT NULL CHECK (compounding IN ('CONTINUOUS')),
  interpolation TEXT NOT NULL CHECK (interpolation IN ('LINEAR_ZERO','LOGLINEAR_DF')),
  flat_extrapolation INTEGER NOT NULL DEFAULT 0,
  curve_hash TEXT NOT NULL UNIQUE,
  is_sample INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE curve_points (
  curve_id INTEGER NOT NULL REFERENCES curves(id) ON DELETE CASCADE,
  tenor_years TEXT NOT NULL,                -- decimal string
  zero_rate TEXT NOT NULL,                  -- decimal string, continuously compounded
  PRIMARY KEY (curve_id, tenor_years)
);

CREATE TABLE pricing_runs (
  run_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('single','batch','demand')),
  engine TEXT NOT NULL CHECK (engine IN ('reference','fast')),
  input_hash TEXT NOT NULL,
  output_hash TEXT NOT NULL,
  config_json TEXT NOT NULL,
  code_version TEXT NOT NULL,
  n_items INTEGER NOT NULL,
  n_errors INTEGER NOT NULL,
  duration_ms INTEGER,                      -- informational only
  status TEXT NOT NULL CHECK (status IN ('completed','completed_with_errors','failed')),
  created_at TEXT NOT NULL
);

CREATE TABLE pricing_results (
  run_id TEXT NOT NULL REFERENCES pricing_runs(run_id) ON DELETE CASCADE,
  item_index INTEGER NOT NULL,
  instrument_id INTEGER REFERENCES instruments(id),
  settlement_date TEXT,
  clean_price TEXT, dirty_price TEXT, accrued TEXT, yield TEXT, z_spread TEXT,
  mod_duration TEXT, mac_duration TEXT, convexity TEXT, dv01 TEXT,
  error_code TEXT, error_message TEXT,
  PRIMARY KEY (run_id, item_index)
);

CREATE TABLE bid_books (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  book_hash TEXT NOT NULL UNIQUE,
  is_synthetic INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE bids (
  book_id INTEGER NOT NULL REFERENCES bid_books(id) ON DELETE CASCADE,
  bid_index INTEGER NOT NULL,
  bid_yield TEXT NOT NULL,
  quantity TEXT NOT NULL,
  PRIMARY KEY (book_id, bid_index)
);

CREATE TABLE elasticity_results (
  run_id TEXT PRIMARY KEY REFERENCES pricing_runs(run_id) ON DELETE CASCADE,
  book_id INTEGER NOT NULL REFERENCES bid_books(id),
  epsilon TEXT NOT NULL, ci_low TEXT NOT NULL, ci_high TEXT NOT NULL,
  r_squared TEXT NOT NULL, fit_warning TEXT,
  seed INTEGER NOT NULL, n_bootstrap INTEGER NOT NULL,
  cutoff_yield TEXT, cutoff_price TEXT, oversubscription TEXT,
  wa_allotment_yield TEXT, proceeds TEXT
);

CREATE INDEX idx_results_run ON pricing_results(run_id);
CREATE INDEX idx_runs_created ON pricing_runs(created_at);
```

## Integrity rules
1. `output_hash` is computed from canonical JSON of results only (no run_id, timestamps, durations).
2. Re-running with identical input + config must produce the same `output_hash`; a repeat run with a different hash is a **bug**.
3. DB file lives in `./out/` (git-ignored); tests use temp DBs; `make run` does not require a DB.
