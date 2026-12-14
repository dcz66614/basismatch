"""Calculate cumulative and diagnostic returns under book §6.4."""

from collections.abc import Iterable
from decimal import Decimal

from .decimal_math import arithmetic_sum, geometric_cumulative, spread
from .models import SeriesContract


def cumulative(returns: Iterable[Decimal], method: str) -> Decimal:
    """Apply a geometric or diagnostic arithmetic convention."""
    if method == "geometric":
        return geometric_cumulative(returns)
    if method == "arithmetic_sum":
        return arithmetic_sum(returns)
    raise ValueError(f"Unsupported cumulative method {method!r}")


def convention_of(contract: SeriesContract) -> str:
    return contract.reported_cumulative_method or "geometric"


def spread_under_conventions(
    strategy_returns: Iterable[Decimal],
    benchmark_returns: Iterable[Decimal],
    strategy_contract: SeriesContract,
    benchmark_contract: SeriesContract,
) -> Decimal:
    """Compare declared reporting conventions for diagnostics."""
    return spread(
        cumulative(strategy_returns, convention_of(strategy_contract)),
        cumulative(benchmark_returns, convention_of(benchmark_contract)),
    )
