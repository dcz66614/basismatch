"""Time audit, normalization and report build on seeded synthetic rows."""

import os
import platform
import sys
from datetime import date, timedelta
from decimal import Decimal
from random import Random
from statistics import median
from time import perf_counter

from basismatch.audit import audit_bundle, normalize_pair
from basismatch.decimal_math import within_tolerance
from basismatch.io import build_report
from basismatch.models import AuditBundle, ReturnRow
from basismatch.presets import load_preset

try:
    import resource
except ImportError:
    resource = None

SEED = 49
REPETITIONS = 3
TARGET_SECONDS = 3.0
UNIT = Decimal("0.000001")
TAX_RATE = Decimal("0.20")


def synthetic_bundle(rows_per_series: int) -> AuditBundle:
    # BM-G declares a EUR net total-return strategy and a USD gross price benchmark.
    contract = load_preset("BM-G").contract
    random = Random(SEED)
    day = date(1970, 1, 1)
    fx_start = Decimal("1.10")
    rows = []
    for _ in range(rows_per_series):
        fx_end = Decimal("1.10") + random.randint(-1000, 1000) * UNIT
        for series_id in ("strategy", "benchmark"):
            price = random.randint(-500, 500) * UNIT
            dividend = random.randint(10, 50) * UNIT
            fee = random.randint(5, 15) * UNIT
            is_strategy = series_id == "strategy"
            period = price + dividend * (1 - TAX_RATE) - fee if is_strategy else price
            rows.append(ReturnRow(
                date=day,
                series_id=series_id,
                period_return=period,
                price_return=price,
                gross_dividend_yield=dividend,
                withholding_tax_rate=TAX_RATE,
                fx_rate_start=fx_start if is_strategy else Decimal(1),
                fx_rate_end=fx_end if is_strategy else Decimal(1),
                fee_drag=fee,
            ))
        day += timedelta(days=1)
        fx_start = fx_end
    return AuditBundle(contract=contract, returns=rows)


def peak_rss_bytes() -> int | None:
    if resource is None:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform.startswith("linux"):
        return peak * 1024
    if sys.platform == "darwin":
        return peak
    return None


def benchmark(rows_per_series: int) -> float:
    bundle = synthetic_bundle(rows_per_series)
    peak_before = peak_rss_bytes()
    timings = []
    for _ in range(REPETITIONS):
        started = perf_counter()
        result = audit_bundle(bundle)
        rows = normalize_pair(bundle)
        report = build_report(bundle, result, rows)
        timings.append(perf_counter() - started)

        if result.verdict != "RECONCILED" or len(rows) != rows_per_series:
            raise RuntimeError(f"Benchmark failed to reconcile {rows_per_series:,} rows per series")
        steps = report["waterfall"]["steps"]
        if [step["step"] for step in steps] != report["waterfall"]["order"]:
            raise RuntimeError("Benchmark did not execute every waterfall step")
        spread = Decimal(report["cumulative"]["normalized_spread"])
        if not within_tolerance(spread, rows[-1].active_spread):
            raise RuntimeError("Benchmark normalized spread differs from the report")
        del result, rows, report

    peak_after = peak_rss_bytes()
    memory = "unavailable"
    if peak_before is not None and peak_after is not None:
        memory = f"{(peak_after - peak_before) / (1024 ** 2):.2f} MiB"
    median_seconds = median(timings)
    print(f"{rows_per_series:,} rows/series ({2 * rows_per_series:,} input rows)")
    print("  Repetitions (s): " + ", ".join(f"{elapsed:.6f}" for elapsed in timings))
    print(f"  Min: {min(timings):.6f} s | Median: {median_seconds:.6f} s")
    print(f"  Process peak RSS increase over pre-timing high-water mark: {memory}")
    return median_seconds


def main() -> None:
    print(f"Python {platform.python_version()} | {platform.platform()} | CPUs: {os.cpu_count()}")
    print(f"Seed {SEED}; {REPETITIONS} repetitions per size; input generation excluded")
    median_seconds = benchmark(10_000)
    target_met = median_seconds <= TARGET_SECONDS
    outcome = "PASS" if target_met else "FAIL (TARGET_MISSED)"
    print(f"  10,000-row median target <= {TARGET_SECONDS:g} s: {outcome}")
    benchmark(20_000)
    print("  20,000-row run is informational")
    sys.exit(0 if target_met else 1)


if __name__ == "__main__":
    main()
