# SCOPE.md

## In scope
- Fixed-coupon bullet bonds, zero-coupon bonds (P0).
- Step-up/down coupons and amortizing principal given as explicit schedules (P1).
- Day counts: ACT/365F, ACT/360, 30/360 Bond Basis, 30E/360, ACT/ACT ISDA, ACT/ACT ICMA.
- Business-day adjustment with weekends + user-supplied holidays.
- Pricing from yield, yield from price, accrued interest, duration/convexity/DV01.
- Zero-curve discounting and z-spread.
- Reference (Decimal) and fast (NumPy) engines with parity proof.
- Bid-book demand curve and constant-elasticity estimation with confidence intervals; cut-off price/yield.
- CLI demo, REST API, small web UI, SQLite persistence (P1).
- Test suite (unit, property, invariant, differential, adversarial), benchmarks, SUBMISSION.md.

## Out of scope (do NOT build)
- Live market-data feeds, broker/exchange connectivity, order management.
- Floating-rate/inflation-linked/convertible/perpetual instruments.
- Credit modelling (default probability, recovery), option-adjusted spread, tax, withholding.
- Authentication/multi-tenant user management (only an optional static API key).
- Real investor data. All demo data is **synthetic and labelled as such**.
- GPU acceleration, distributed clusters (described as a scale-out *proposal* only).

## Stretch (only after every P0/P1 gate passes)
- Callable/puttable yield-to-worst (FR-15).
- LLM term-sheet extractor with schema validation and human confirmation (FR-44).

## Assumptions (must be confirmed or recorded in DECISIONS_LOG)
- A1: "Price elasticity of demand" means investor demand for a bond *issue/offer* as a function of its price (bid-book interpretation). If Yubi clarifies otherwise, adapt `demand/`.
- A2: Settlement date is supplied by the caller (T+n logic is not guessed).
- A3: No market-specific default conventions are assumed; every convention is explicit in the term sheet, with a documented fallback only for missing optional fields.
- A4: Holiday calendars are user-supplied; any sample holiday file is labelled SAMPLE and must not be presented as an official calendar.
