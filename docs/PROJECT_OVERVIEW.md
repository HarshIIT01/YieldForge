# PROJECT_OVERVIEW.md

## Project name
**YieldForge** — a deterministic, high-throughput, auditable bond pricing engine with a demand-elasticity module.

## Context
Submission for the **Yubi Engineering Campus Challenge**, **Problem 1 – High-Precision Bond Pricing Engine**.
Official problem text (verbatim intent): *"Construct a deterministic, high-throughput bond pricing engine that handles market data, complex term-sheet conventions, day-count fractions, cash-flow schedules, price elasticity of demand."*

The work is judged on: Correctness & Invariants (35%), Engineering Rigor (25%), Performance & Quantitative Depth (20%), Live Technical Defense (20%).

## The problem in one paragraph
Given a bond's term sheet (coupon, frequency, day count, business-day rules, stubs, amortization, maturity) and market data (a yield curve), the system must produce the exact cash-flow schedule and compute clean/dirty price, accrued interest, yield, spread and risk numbers — identically every time, for one bond or hundreds of thousands. It must also model how investor demand responds to price (price elasticity of demand) so that an issuer/desk can see how a price or yield move changes subscription.

## What we build (deliverables)
1. **Convention-correct date/schedule engine** (day counts, business-day adjustment, stubs, EOM).
2. **Reference pricing engine** (Python `Decimal`, authoritative, slow, auditable).
3. **Fast vectorized engine** (NumPy, throughput path) proven numerically equal to the reference within a stated tolerance.
4. **Curve & spread module** (zero curve, interpolation, discounting, z-spread).
5. **Demand/elasticity module** (bid book → demand curve → elasticity with confidence interval → cut-off price/yield).
6. **Interfaces**: one-command CLI demo, REST API, small web UI.
7. **Evidence**: invariant/property tests, benchmarks with recorded environment, honest write-up (`SUBMISSION.md`, ≤ 800 words).

## Why this problem (summary — full record in DECISIONS_LOG.md ADR-001)
Only Problem 1 has a mathematically checkable ground truth, which maximizes the 35% correctness pillar, needs no proprietary data or live opponents, and can be delivered honestly in the available time. Other problems depend on data/simulators/tournament protocols the PDF does not provide.

## Guiding principles
- **Truth over appearance.** Nothing is faked, hard-coded, mocked-to-pass, or benchmarked by invention.
- **Two engines, one truth.** The Decimal reference defines correct; the fast path must match it.
- **Determinism is a feature.** Same input + config ⇒ byte-identical output.
- **Defensible.** Every design choice is recorded with a rationale so the candidate can defend it live.

## Document map
See `ANTIGRAVITY.md` (master instructions) first, then the numbered docs in `docs/`.
