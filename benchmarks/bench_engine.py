"""Benchmark harness for reference vs fast engine with environment capture."""

from __future__ import annotations

import cProfile
from datetime import date, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import platform
import pstats
import random
import time
from typing import Any

import numpy as np

from yieldforge.domain.enums import (
    BondStructure,
    BusinessDayConvention,
    DayCount,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.fast.batch_engine import price_batch_yield
from yieldforge.fast.packing import pack_bonds
from yieldforge.pricing.reference import price_bond


def _generate_bonds(n: int, seed: int = 42) -> list[tuple[TermSheet, date, Decimal]]:
    rng = random.Random(seed)
    day_counts = list(DayCount)
    freqs = list(Frequency)
    base_issue = date(2023, 1, 1)
    items: list[tuple[TermSheet, date, Decimal]] = []
    for _ in range(n):
        issue = base_issue + timedelta(days=rng.randint(0, 365))
        maturity = issue + timedelta(days=rng.randint(365, 1825))
        settle = issue + timedelta(days=rng.randint(1, (maturity - issue).days - 1))
        ts = TermSheet(
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.065"),
            structure=BondStructure.FIXED,
            frequency=rng.choice(freqs),
            day_count=rng.choice(day_counts),
            business_day=BusinessDayConvention.UNADJUSTED,
            issue_date=issue,
            maturity_date=maturity,
        )
        items.append((ts, settle, Decimal("0.06")))
    return items


def _percentiles_ms(ns_list: list[int]) -> dict[str, float]:
    ms = np.asarray(ns_list, dtype=np.float64) / 1e6
    return {
        "p50_ms": float(np.percentile(ms, 50)),
        "p95_ms": float(np.percentile(ms, 95)),
        "p99_ms": float(np.percentile(ms, 99)),
    }


def run_benchmarks(
    out_path: Path = Path("benchmarks/results/bench_results.json"),
) -> dict[str, Any]:
    """Run warm-up + timed benchmarks and cProfile bottleneck analysis."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    env_info = {
        "os": platform.platform(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "logical_cores": os.cpu_count(),
        "in_docker": Path("/.dockerenv").exists(),
    }

    sizes = [(1_000, 30), (10_000, 30), (100_000, 5)]
    scaling: list[dict[str, Any]] = []

    for n_bonds, reps in sizes:
        items = _generate_bonds(n_bonds)
        pairs = [(ts, s) for ts, s, _ in items]
        yields = np.asarray([float(y) for _, _, y in items], dtype=np.float64)

        # Measure packing once + discount reps
        t0 = time.perf_counter_ns()
        packed = pack_bonds(pairs)
        pack_ms = (time.perf_counter_ns() - t0) / 1e6

        for _ in range(3):
            price_batch_yield(packed, yields)

        disc_ns: list[int] = []
        for _ in range(reps):
            s_ns = time.perf_counter_ns()
            price_batch_yield(packed, yields)
            disc_ns.append(time.perf_counter_ns() - s_ns)

        stats = _percentiles_ms(disc_ns)
        p50_s = stats["p50_ms"] / 1000.0
        discount_throughput = n_bonds / p50_s if p50_s > 0 else 0.0
        total_ms = pack_ms + stats["p50_ms"]
        e2e_throughput = n_bonds / (total_ms / 1000.0) if total_ms > 0 else 0.0

        scaling.append(
            {
                "n_bonds": n_bonds,
                "reps": reps,
                "pack_ms": round(pack_ms, 3),
                "discount_latency": {k: round(v, 3) for k, v in stats.items()},
                "discount_bonds_per_sec": round(discount_throughput, 1),
                "end_to_end_bonds_per_sec": round(e2e_throughput, 1),
            }
        )

    # Reference engine comparison on 1,000 bonds (3 reps)
    ref_items = _generate_bonds(1_000)
    ref_ns: list[int] = []
    for _ in range(3):
        s_ns = time.perf_counter_ns()
        for ts, settle, y in ref_items:
            price_bond(ts, settle, y)
        ref_ns.append(time.perf_counter_ns() - s_ns)
    ref_p50_ms = float(np.median(np.asarray(ref_ns, dtype=np.float64) / 1e6))
    ref_throughput = 1_000.0 / (ref_p50_ms / 1000.0)

    # cProfile end-to-end 5,000 bonds to identify true bottleneck
    prof_items = _generate_bonds(5_000)
    prof_pairs = [(ts, s) for ts, s, _ in prof_items]
    prof_yields = np.asarray([float(y) for _, _, y in prof_items], dtype=np.float64)
    profiler = cProfile.Profile()
    profiler.enable()
    p_pack = pack_bonds(prof_pairs)
    price_batch_yield(p_pack, prof_yields)
    profiler.disable()

    ps = pstats.Stats(profiler)
    ps.sort_stats("cumtime")
    top_funcs = []
    for func_key, stat_val in list(ps.stats.items())[:8]:  # type: ignore[attr-defined]
        filename, lineno, funcname = func_key
        _cc, nc, _tt, ct, _callers = stat_val
        top_funcs.append(
            {
                "func": f"{Path(filename).name}:{lineno}:{funcname}",
                "ncalls": nc,
                "cumtime_s": round(ct, 4),
            }
        )

    result = {
        "environment": env_info,
        "reference_1k": {
            "p50_ms": round(ref_p50_ms, 2),
            "bonds_per_sec": round(ref_throughput, 1),
        },
        "fast_scaling": scaling,
        "profile_5k_top": top_funcs,
    }
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    res = run_benchmarks()
    print(json.dumps(res, indent=2))
