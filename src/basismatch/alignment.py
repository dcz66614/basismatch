"""Compare complete date sets without filling or dropping observations."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .models import ReturnRow
from .validation import _validate_series_rows


@dataclass(frozen=True)
class AlignmentResult:
    """Date differences and the full span covered by either series."""

    ok: bool
    strategy_only: list[date]
    benchmark_only: list[date]
    first_date: date
    last_date: date
    strategy_count: int
    benchmark_count: int


def check_exact_date_sets(
    strategy_rows: Sequence[ReturnRow], benchmark_rows: Sequence[ReturnRow]
) -> AlignmentResult:
    """Require identical date coverage under book §5.4."""
    _validate_series_rows(strategy_rows, "strategy")
    _validate_series_rows(benchmark_rows, "benchmark")
    strategy_dates = {row.date for row in strategy_rows}
    benchmark_dates = {row.date for row in benchmark_rows}
    return AlignmentResult(
        ok=strategy_dates == benchmark_dates,
        strategy_only=sorted(strategy_dates - benchmark_dates),
        benchmark_only=sorted(benchmark_dates - strategy_dates),
        first_date=min(strategy_rows[0].date, benchmark_rows[0].date),
        last_date=max(strategy_rows[-1].date, benchmark_rows[-1].date),
        strategy_count=len(strategy_rows),
        benchmark_count=len(benchmark_rows),
    )
