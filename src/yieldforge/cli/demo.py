"""One-command end-to-end demo pipeline writing ./out/ and printing PASS/FAIL summary."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
import json
from pathlib import Path

from yieldforge.curves.spread import price_from_curve, z_spread_from_price
from yieldforge.demand.bookbuild import build_demand_curve, price_bids
from yieldforge.demand.bootstrap import bootstrap_elasticity_ci
from yieldforge.demand.cutoff import compute_cutoff
from yieldforge.demand.elasticity import fit_elasticity
from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    EngineType,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.fast.parity import verify_parity_yield
from yieldforge.io.canonical import canonical_dumps
from yieldforge.io.loaders import (
    load_bidbook_csv,
    load_bonds_csv,
    load_curve_csv,
    sanitize_csv_cell,
)
from yieldforge.pricing.reference import price_bond
from yieldforge.services.batch_service import BatchItem, run_batch


def run_demo(
    sample_dir: Path = Path("data/sample"),
    out_dir: Path = Path("out"),
) -> str:
    """Execute end-to-end sample pipeline, write ./out/ artifacts, and return summary."""
    out_dir.mkdir(parents=True, exist_ok=True)
    bonds_path = sample_dir / "bonds.csv"
    curve_path = sample_dir / "curve.csv"
    bids_path = sample_dir / "bidbook.csv"

    items = load_bonds_csv(bonds_path)
    valid_items = [it for it in items if isinstance(it, BatchItem) and it.yield_decimal is not None]

    # 1. Batch fast vs determinism
    res_w1 = run_batch(items, engine=EngineType.FAST, workers=1)
    res_w2 = run_batch(items, engine=EngineType.FAST, workers=2)
    det_ok = res_w1.manifest.output_hash == res_w2.manifest.output_hash

    # 2. Parity on sample bonds
    parity = verify_parity_yield(
        [
            (it.term_sheet, it.settlement_date, it.yield_decimal or Decimal("0"))
            for it in valid_items
        ],
        ref_clean_pricer=lambda ts, s, y: price_bond(ts, s, y).clean_price,
        tolerance=1e-9,
    )

    # 3. Curve & z-spread check on real US Treasury 2025-12-31 curve & CUSIP 91282CPH8
    curve = load_curve_csv(curve_path, as_of=date(2025, 12, 31), flat_extrapolation=True)
    sample_ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.01125"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.FOLLOWING,
        issue_date=date(2025, 12, 31),
        maturity_date=date(2030, 10, 15),
        external_ref="91282CPH8",
    )
    settle_dt = date(2026, 2, 2)
    curve_priced = price_from_curve(sample_ts, settle_dt, curve, z_spread=Decimal("0.005"))
    z_solved = z_spread_from_price(sample_ts, settle_dt, curve, curve_priced.clean_price)
    curve_ok = abs(z_solved.z_spread - Decimal("0.005")) <= Decimal("1e-10")

    # 4. Demand elasticity & cut-off on real auction tranches (target = total_accepted)
    bids = load_bidbook_csv(bids_path)
    priced_bids = price_bids(sample_ts, settle_dt, bids)
    d_curve = build_demand_curve(priced_bids)
    fit = fit_elasticity(d_curve)
    ci = bootstrap_elasticity_ci(priced_bids, seed=42, n_bootstrap=200)
    cutoff = compute_cutoff(priced_bids, Decimal("26557802400"))
    demand_ok = cutoff.allotted > Decimal("0")

    # Write ./out/batch_results.csv (with CSV injection guard) & ./out/demo_summary.json
    with (out_dir / "batch_results.csv").open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            ["index", "clean_price", "dirty_price", "accrued_interest", "yield", "dv01"]
        )
        for row in res_w1.results:
            writer.writerow(
                [
                    sanitize_csv_cell(str(row.index)),
                    str(row.clean_price),
                    str(row.dirty_price),
                    str(row.accrued_interest),
                    str(row.yield_decimal),
                    str(row.dv01),
                ]
            )

    summary = {
        "batch": {
            "n_items": res_w1.n_items,
            "n_errors": res_w1.n_errors,
            "output_hash": res_w1.manifest.output_hash,
            "determinism_w1_eq_w2": det_ok,
        },
        "parity": {
            "n_items": parity.n_items,
            "max_rel_error": parity.max_rel_error,
            "p99_rel_error": parity.p99_rel_error,
            "passed": parity.passed,
        },
        "curve_zspread_roundtrip_ok": curve_ok,
        "demand": {
            "epsilon": fit.epsilon,
            "ci_low": ci.ci_low,
            "ci_high": ci.ci_high,
            "cutoff_yield": cutoff.cutoff_yield,
            "cutoff_price": cutoff.cutoff_price,
            "allotted": cutoff.allotted,
            "passed": demand_ok,
        },
    }
    (out_dir / "demo_summary.json").write_text(
        json.dumps(json.loads(canonical_dumps(summary)), indent=2) + "\n",
        encoding="utf-8",
    )

    checks = [
        ("batch_parity", parity.passed),
        ("determinism_w1_eq_w2", det_ok),
        ("curve_zspread_roundtrip", curve_ok),
        ("demand_elasticity_cutoff", demand_ok),
    ]
    lines = ["YieldForge Demo Verification Summary:"]
    for name, ok in checks:
        lines.append(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    lines.append(f"  output_hash: {res_w1.manifest.output_hash}")
    lines.append(f"  max_rel_error: {parity.max_rel_error:.3e} (p99={parity.p99_rel_error:.3e})")
    lines.append(f"  elasticity: eps={fit.epsilon}, cutoff_yield={cutoff.cutoff_yield}")
    return "\n".join(lines)
