from decimal import Decimal
from math import prod

import pytest

from basismatch.attribution import build_waterfall, stage_returns
from basismatch.audit import audit_bundle
from basismatch.presets import PRESET_IDS, load_preset


def _geometric_spread(strategy_returns, benchmark_returns):
    strategy_growth = prod(1 + value for value in strategy_returns)
    benchmark_growth = prod(1 + value for value in benchmark_returns)
    return strategy_growth - benchmark_growth


def _waterfall_for(preset_id):
    bundle = load_preset(preset_id).bundle
    strategy, benchmark = bundle.series_inputs()
    steps = build_waterfall(strategy, benchmark, bundle.contract.to_audit_target())
    assert [step.step for step in steps] == [
        "dividend_basis", "withholding", "fee", "fx", "compounding"
    ]
    assert [step.spread_after for step in steps[:-1]] == [step.spread_before for step in steps[1:]]
    return steps, strategy, benchmark


def test_bm_a_dividend_waterfall_closes_against_independent_geometric_spreads():
    steps, strategy, benchmark = _waterfall_for("BM-A")
    strategy_source = [row.period_return for row in strategy.rows]
    benchmark_source = [row.period_return for row in benchmark.rows]
    benchmark_target = [value + Decimal("0.002") for value in benchmark_source]
    raw = _geometric_spread(strategy_source, benchmark_source)
    normalized = _geometric_spread(strategy_source, benchmark_target)

    assert raw == Decimal("0.004566048375")
    assert normalized == Decimal("-0.001525039625")
    assert steps[0].effect == normalized - raw == Decimal("-0.006091088000")
    assert all(step.effect == 0 for step in steps[1:])
    assert abs(sum(step.effect for step in steps) - (normalized - raw)) <= Decimal("1e-10")


def test_bm_g_fx_effect_is_nonzero_and_waterfall_closes():
    steps, strategy, benchmark = _waterfall_for("BM-G")
    strategy_source = [row.period_return for row in strategy.rows]
    benchmark_source = [row.period_return for row in benchmark.rows]
    strategy_target = [
        (1 + row.period_return) * row.fx_rate_end / row.fx_rate_start - 1 for row in strategy.rows
    ]
    benchmark_target = [value + Decimal("0.00225") for value in benchmark_source]
    expected_delta = _geometric_spread(strategy_target, benchmark_target) - _geometric_spread(
        strategy_source, benchmark_source
    )

    assert steps[3].effect != 0
    assert abs(sum(step.effect for step in steps) - expected_delta) <= Decimal("1e-10")


def test_bm_e_waterfall_keeps_compounding_step_at_zero():
    steps, _, _ = _waterfall_for("BM-E")
    assert all(step.effect == 0 for step in steps[:-1])
    # R-01 and book §6.4 use geometric cumulatives at both endpoints.
    assert steps[-1].effect == Decimal(0)


@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_waterfall_closes_against_published_spreads(preset_id):
    bundle = load_preset(preset_id).bundle
    if preset_id == "BM-E":
        bundle.contract.target.fee_basis = "gross"
    result = audit_bundle(bundle)
    if preset_id in ("BM-C", "BM-F"):
        assert not result.waterfall
        return

    baseline = result.raw_spread
    if preset_id == "BM-G":
        assert baseline is None
        baseline = _geometric_spread(
            (row.period_return for row in bundle.strategy_rows),
            (row.period_return for row in bundle.benchmark_rows),
        )
    assert result.waterfall[0].spread_before == baseline
    assert result.waterfall[-1].spread_after == result.normalized_spread
    assert abs(
        sum(step.effect for step in result.waterfall) - (result.normalized_spread - baseline)
    ) <= Decimal("1e-10")


@pytest.mark.parametrize("invalid_return", [Decimal("-1"), Decimal("NaN"), Decimal("Infinity")])
def test_stages_reject_invalid_source_return(invalid_return):
    bundle = load_preset("BM-F").bundle
    strategy, _ = bundle.series_inputs()
    strategy.rows[0] = strategy.rows[0].model_copy(update={"period_return": invalid_return})
    with pytest.raises(ValueError, match="normalized return <= -1 or non-finite at source"):
        stage_returns(strategy, bundle.contract.to_audit_target())
