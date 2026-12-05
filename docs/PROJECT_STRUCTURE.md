# PROJECT_STRUCTURE.md

Repository name: `yubi-challenge-<candidate-or-project>` (mandated top-level schema: README.md, SUBMISSION.md, Dockerfile, src/, tests/ — extras allowed).

```
yubi-challenge-yieldforge/
├── README.md                 # architecture flow + single run command + test/bench commands
├── SUBMISSION.md             # ≤ 800 words, 8-section template from the PDF (filled last, from real evidence)
├── ANTIGRAVITY.md            # master agent instructions (this doc pack)
├── Dockerfile                # multi-stage, pinned, non-root
├── Makefile                  # run | serve | test | test-full | lint | typecheck | bench | lock | clean
├── pyproject.toml            # exact == pins, tool config (ruff, mypy, pytest, coverage)
├── requirements.lock         # fully resolved, hashed
├── .dockerignore  .gitignore  .editorconfig
├── docs/                     # the 18+1 pack (PRD.md, SCOPE.md, ...)
│   ├── AI_AUDIT_LOG.md       # agent appends REAL incidents of AI errors as they happen
│   └── PHASE_REPORTS/        # phaseN.md: commands run, outputs, gate evidence
├── data/
│   ├── sample/               # SYNTHETIC samples (bonds.csv, curve.csv, bidbook.csv, holidays_sample.csv) + README on provenance
│   └── schemas/              # JSON Schemas / column specs for every input file
├── scripts/
│   ├── generate_sample_data.py   # seeded generator for synthetic data
│   └── verify_submission.py      # checks structure, pins, word count, placeholders, SHA
├── benchmarks/
│   ├── bench_engine.py       # harness (warm-up, reps, percentiles, env capture)
│   └── results/              # JSON outputs from real runs (committed as evidence)
├── src/yieldforge/
│   ├── __init__.py  config.py  errors.py  logging.py  version.py
│   ├── domain/               # enums.py (DayCount, BDC, Freq, StubRule), models.py (TermSheet, Period, CashFlow), money.py (Decimal ctx, rounding)
│   ├── dates/                # daycount.py, calendar.py, business_day.py, schedule.py, eom.py
│   ├── pricing/              # cashflows.py, accrued.py, discount.py, solver.py (Brent), risk.py, reference.py (facade)
│   ├── curves/               # zero_curve.py, interpolation.py, spread.py
│   ├── fast/                 # packing.py, batch_engine.py, parity.py
│   ├── demand/               # bookbuild.py, elasticity.py, bootstrap.py, cutoff.py
│   ├── io/                   # loaders.py (CSV/JSON), validators.py, canonical.py (canonical JSON + hashing)
│   ├── services/             # pricing_service.py, batch_service.py, demand_service.py, manifest.py
│   ├── storage/              # db.py, repository.py, migrations/001_init.sql
│   ├── api/                  # app.py, schemas.py, errors.py, routes/{pricing,schedule,curves,batch,demand,meta}.py
│   ├── cli/                  # main.py, demo.py (the one-command pipeline)
│   └── ui/static/            # index.html, app.js, styles.css
└── tests/
    ├── conftest.py
    ├── unit/                 # per-module
    ├── golden/               # independently derived expected values (derivation in comments)
    ├── invariants/           # schedule, pricing identities, determinism, concurrency
    ├── property/             # Hypothesis
    ├── differential/         # reference vs fast; optional QuantLib oracle (skip-if-missing, never required)
    ├── statistical/          # elasticity parameter recovery / CI coverage
    ├── adversarial/          # malformed input, extreme yields, boundary dates, injected bad batch rows
    ├── integration/          # API + CLI + DB end to end
    └── fixtures/
```

## Responsibility rules
- One responsibility per module; files > 400 lines must be split.
- `domain/` has no logic beyond validation and tiny helpers.
- `fast/` may import `pricing/` and `dates/` for packing, never the reverse.
- `services/` is the only layer that composes engines + I/O + storage.
- Tests mirror `src/` layout inside `unit/`.
