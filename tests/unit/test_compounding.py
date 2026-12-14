from decimal import Decimal

from basismatch.compounding import convention_of, cumulative, spread_under_conventions
from basismatch.presets import load_preset


def test_bm_e_benchmark_geometric_and_arithmetic_cumulative():
    returns = [Decimal("0.012"), Decimal("-0.018"), Decimal("0.025")]
    assert cumulative(returns, "geometric") == Decimal("0.0186286")
    assert cumulative(returns, "arithmetic_sum") == Decimal("0.019")


def test_bm_e_spread_uses_each_declared_convention():
    strategy, benchmark = load_preset("BM-E").bundle.series_inputs()
    assert convention_of(strategy.contract) == "geometric"
    assert convention_of(benchmark.contract) == "arithmetic_sum"
    assert spread_under_conventions(
        (row.period_return for row in strategy.rows),
        (row.period_return for row in benchmark.rows),
        strategy.contract,
        benchmark.contract,
    ) == Decimal("0.024947") - Decimal("0.019")


def test_undeclared_convention_defaults_to_geometric():
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    assert convention_of(strategy.contract) == "geometric"
