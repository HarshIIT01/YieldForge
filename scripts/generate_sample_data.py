"""Seeded generator for SYNTHETIC sample datasets (bonds, curve, bidbook, holidays)."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import random

import numpy as np

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
    StubRule,
)
from yieldforge.domain.models import TermSheet


def generate_all_samples(out_dir: Path, seed: int = 42) -> None:
    """Generate all SYNTHETIC sample files under out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_holidays_sample(out_dir / "holidays_sample.csv")
    _write_curve_sample(out_dir / "curve.csv")
    _write_bonds_sample(out_dir / "bonds.csv", n_rows=1000, seed=seed)
    _write_bidbook_sample(out_dir / "bidbook.csv", out_dir / "bidbook.truth.json", seed=seed)
    _write_readme(out_dir / "README.md")


def _write_holidays_sample(path: Path) -> None:
    rows = [
        ("2025-01-01", "New Year Day (SYNTHETIC SAMPLE)"),
        ("2025-05-01", "Labour Day (SYNTHETIC SAMPLE)"),
        ("2025-12-25", "Holiday (SYNTHETIC SAMPLE)"),
        ("2026-01-01", "New Year Day (SYNTHETIC SAMPLE)"),
    ]
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# SYNTHETIC SAMPLE ONLY - NOT AN OFFICIAL CALENDAR\n")
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["date", "description"])
        for d, desc in rows:
            writer.writerow([d, desc])


def _write_curve_sample(path: Path) -> None:
    # Smooth upward-sloping Nelson-Siegel synthetic zero curve
    tenors = ["0.25", "0.5", "1.0", "2.0", "3.0", "5.0", "7.0", "10.0"]
    b0, b1, b2, tau = 0.075, -0.025, 0.01, 2.0
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# SYNTHETIC Nelson-Siegel curve; as_of=2025-01-15\n")
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["tenor_years", "zero_rate"])
        for t_str in tenors:
            t = float(t_str)
            factor = (1.0 - float(np.exp(-t / tau))) / (t / tau)
            r = b0 + b1 * factor + b2 * (factor - float(np.exp(-t / tau)))
            writer.writerow([t_str, f"{r:.6f}"])


def _write_bonds_sample(path: Path, n_rows: int, seed: int) -> None:
    rng = random.Random(seed)
    day_counts = [dc.value for dc in DayCount]
    bdcs = [b.value for b in BusinessDayConvention]
    freqs = [int(f) for f in Frequency]
    stubs = [s.value for s in StubRule]
    base_issue = date(2023, 1, 1)

    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# SYNTHETIC SAMPLE BONDS\n")
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "id",
                "structure",
                "face_value",
                "coupon_rate",
                "frequency",
                "day_count",
                "business_day",
                "calendar",
                "end_of_month",
                "issue_date",
                "first_coupon_date",
                "maturity_date",
                "settlement_date",
                "stub",
                "redemption_pct",
                "yield",
                "clean_price",
            ]
        )
        for i in range(n_rows):
            issue = base_issue + timedelta(days=rng.randint(0, 365))
            maturity = issue + timedelta(days=rng.randint(365, 1825))
            settle = issue + timedelta(days=rng.randint(1, (maturity - issue).days - 1))
            is_zero = rng.random() < 0.15
            struct = BondStructure.ZERO.value if is_zero else BondStructure.FIXED.value
            coupon = "0" if is_zero else f"{rng.uniform(0.03, 0.09):.4f}"
            y_val = f"{rng.uniform(0.03, 0.10):.6f}"
            writer.writerow(
                [
                    f"SYNTH-{i:05d}",
                    struct,
                    "100.00",
                    coupon,
                    str(rng.choice(freqs)),
                    rng.choice(day_counts),
                    rng.choice(bdcs),
                    "WEEKENDS",
                    "true" if rng.random() < 0.2 else "false",
                    issue.isoformat(),
                    "",
                    maturity.isoformat(),
                    settle.isoformat(),
                    rng.choice(stubs),
                    "100",
                    y_val,
                    "",
                ]
            )


def _write_bidbook_sample(path: Path, truth_path: Path, seed: int) -> None:
    from yieldforge.pricing.reference import yield_from_price

    true_eps = 4.0
    sample_ts = TermSheet(
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.065"),
        structure=BondStructure.FIXED,
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCount.ACT_ACT_ICMA,
        business_day=BusinessDayConvention.UNADJUSTED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2029, 1, 15),
    )
    settle = date(2025, 6, 1)
    rng = np.random.Generator(np.random.PCG64(seed))
    u = 1.0 - rng.random(size=200)
    prices = 92.0 * np.power(u, -1.0 / true_eps)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# SYNTHETIC BID BOOK\n")
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["bid_yield", "quantity"])
        for p in prices:
            y = yield_from_price(sample_ts, settle, Decimal(f"{float(p):.6f}")).yield_decimal
            qty = Decimal(str(int(rng.integers(10, 100)) * 1000))
            writer.writerow([f"{y:.8f}", str(qty)])

    truth_path.write_text(
        json.dumps({"synthetic": True, "true_epsilon": true_eps, "seed": seed}, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_readme(path: Path) -> None:
    path.write_text(
        "# Synthetic Sample Data\n\n"
        "All files in `data/sample/` are **SYNTHETIC** (seeded via "
        "`scripts/generate_sample_data.py`, seed=42). They are not market data.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    generate_all_samples(Path("data/sample"))
