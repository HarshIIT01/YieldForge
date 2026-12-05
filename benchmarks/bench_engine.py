"""End-to-end benchmark harness for reference vs fast engine with stage breakdown."""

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
    EngineType,
    Frequency,
)
from yieldforge.domain.models import TermSheet
from yieldforge.fast.batch_engine import price_batch_yield
from yieldforge.fast.packing import pack_bonds
from yieldforge.io.canonical import canonical_dumps
from yieldforge.services.batch_service import BatchItem, run_batch


def _generate_batch_items(n: int, seed: int = 42) -> list[BatchItem]:
    rng = random.Random(seed)
    day_counts = list(DayCount)
    freqs = list(Frequency)
    base_issue = date(2023, 1, 1)
    items: list[BatchItem] = []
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
        items.append(BatchItem(ts, settle, yield_decimal=Decimal("0.06")))
    return items


def _percentiles_ms(ns_list: list[int]) -> dict[str, float]:
    ms = np.asarray(ns_list, dtype=np.float64) / 1e6
    return {
        "p50_ms": round(float(np.percentile(ms, 50)), 3),
        "p95_ms": round(float(np.percentile(ms, 95)), 3),
        "p99_ms": round(float(np.percentile(ms, 99)), 3),
    }


def _bench_fast_e2e(items: list[BatchItem], reps: int) -> dict[str, Any]:
    n_bonds = len(items)
    pairs = [(it.term_sheet, it.settlement_date) for it in items]
    yields = np.asarray([float(it.yield_decimal or 0) for it in items], dtype=np.float64)

    # Warm-up (3 runs discarded)
    for _ in range(min(3, reps)):
        p = pack_bonds(pairs)
        price_batch_yield(p, yields)

    pack_ns: list[int] = []
    disc_ns: list[int] = []
    ser_ns: list[int] = []
    e2e_ns: list[int] = []

    for _ in range(reps):
        t0 = time.perf_counter_ns()
        packed = pack_bonds(pairs)
        t1 = time.perf_counter_ns()
        out = price_batch_yield(packed, yields)
        t2 = time.perf_counter_ns()
        _ = canonical_dumps(
            {
                "clean": [round(float(x), 8) for x in out.clean_price],
                "dirty": [round(float(x), 8) for x in out.dirty_price],
            }
        )
        t3 = time.perf_counter_ns()
        pack_ns.append(t1 - t0)
        disc_ns.append(t2 - t1)
        ser_ns.append(t3 - t2)
        e2e_ns.append(t3 - t0)

    e2e_stats = _percentiles_ms(e2e_ns)
    disc_stats = _percentiles_ms(disc_ns)
    pack_stats = _percentiles_ms(pack_ns)
    ser_stats = _percentiles_ms(ser_ns)

    e2e_p50_s = e2e_stats["p50_ms"] / 1000.0
    disc_p50_s = disc_stats["p50_ms"] / 1000.0
    return {
        "n_bonds": n_bonds,
        "reps": reps,
        "pack_ms": pack_stats,
        "discount_ms": disc_stats,
        "serialize_ms": ser_stats,
        "end_to_end_ms": e2e_stats,
        "discount_only_bonds_per_sec": round(n_bonds / disc_p50_s, 1) if disc_p50_s > 0 else 0.0,
        "end_to_end_bonds_per_sec": round(n_bonds / e2e_p50_s, 1) if e2e_p50_s > 0 else 0.0,
    }


def _bench_reference_e2e(items: list[BatchItem], reps: int) -> dict[str, Any]:
    n_bonds = len(items)
    for _ in range(min(2, reps)):
        run_batch(items, engine=EngineType.REFERENCE, workers=1)

    e2e_ns: list[int] = []
    for _ in range(reps):
        t0 = time.perf_counter_ns()
        res = run_batch(items, engine=EngineType.REFERENCE, workers=1)
        _ = canonical_dumps([r.to_canonical_dict() for r in res.results])
        t1 = time.perf_counter_ns()
        e2e_ns.append(t1 - t0)

    stats = _percentiles_ms(e2e_ns)
    p50_s = stats["p50_ms"] / 1000.0
    return {
        "n_bonds": n_bonds,
        "reps": reps,
        "end_to_end_ms": stats,
        "end_to_end_bonds_per_sec": round(n_bonds / p50_s, 1) if p50_s > 0 else 0.0,
    }


def run_benchmarks(
    out_path: Path = Path("benchmarks/results/bench_results.json"),
) -> dict[str, Any]:
    """Run warm-up + timed end-to-end benchmarks and cProfile bottleneck analysis."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    env_info = {
        "os": platform.platform(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "logical_cores": os.cpu_count(),
        "in_docker": Path("/.dockerenv").exists(),
    }

    items_1k = _generate_batch_items(1_000)
    items_10k = _generate_batch_items(10_000)
    items_100k = _generate_batch_items(100_000)

    fast_scaling = [
        _bench_fast_e2e(items_1k, reps=30),
        _bench_fast_e2e(items_10k, reps=30),
        _bench_fast_e2e(items_100k, reps=5),
    ]
    ref_scaling = [
        _bench_reference_e2e(items_1k, reps=30),
        _bench_reference_e2e(items_10k, reps=5),
    ]

    # Parallel worker scaling on 10k items (end-to-end run_batch)
    worker_scaling: list[dict[str, Any]] = []
    for w in (1, 2, 4):
        run_batch(items_10k, engine=EngineType.FAST, workers=w)  # warm-up
        w_ns: list[int] = []
        for _ in range(5):
            t0 = time.perf_counter_ns()
            run_batch(items_10k, engine=EngineType.FAST, workers=w)
            w_ns.append(time.perf_counter_ns() - t0)
        w_stats = _percentiles_ms(w_ns)
        worker_scaling.append(
            {
                "workers": w,
                "n_bonds": 10_000,
                "end_to_end_ms": w_stats,
                "end_to_end_bonds_per_sec": round(10_000 / (w_stats["p50_ms"] / 1000.0), 1),
            }
        )

    # cProfile end-to-end 5,000 bonds
    prof_items = _generate_batch_items(5_000)
    prof_pairs = [(it.term_sheet, it.settlement_date) for it in prof_items]
    prof_yields = np.asarray([float(it.yield_decimal or 0) for it in prof_items], dtype=np.float64)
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
        "reference_scaling": ref_scaling,
        "fast_scaling": fast_scaling,
        "worker_scaling_10k": worker_scaling,
        "profile_5k_top": top_funcs,
    }
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    res = run_benchmarks()
    print(json.dumps(res, indent=2))
