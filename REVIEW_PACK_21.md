# Review Pack 21

## `tests/unit/test_alignment.py`
```
"""Date coverage and row limits from project book §§4.3 and 5.4."""

from datetime import date, timedelta

import pytest

from basismatch.alignment import AlignmentResult, check_exact_date_sets
from basismatch.models import ReturnRow, SeriesId
from basismatch.validation import InvalidInputError

_START = date(2025, 1, 1)


def _rows(series_id: SeriesId, offsets: list[int] | range) -> list[ReturnRow]:
    return [
        ReturnRow(date=_START + timedelta(days=offset), series_id=series_id, period_return=0)
        for offset in offsets
    ]


def test_exact_date_sets():
    assert check_exact_date_sets(_rows("strategy", [0, 3]), _rows("benchmark", [0, 3])) == (
        AlignmentResult(True, [], [], _START, date(2025, 1, 4), 2, 2)
    )


def test_unequal_date_sets_keep_full_coverage_details():
    result = check_exact_date_sets(_rows("strategy", [0, 1, 3]), _rows("benchmark", [1, 2]))

    assert result == AlignmentResult(
        ok=False,
        strategy_only=[_START, date(2025, 1, 4)],
        benchmark_only=[date(2025, 1, 3)],
        first_date=_START,
        last_date=date(2025, 1, 4),
        strategy_count=3,
        benchmark_count=2,
    )


@pytest.mark.parametrize(
    ("offsets", "message"),
    [([], "empty"), ([0, 0], "Duplicate date"), ([1, 0], "strictly increasing")],
)
@pytest.mark.parametrize("series_id", ["strategy", "benchmark"])
def test_invalid_date_sequence_raises(offsets, message, series_id):
    strategy_rows = _rows("strategy", offsets if series_id == "strategy" else [0])
    benchmark_rows = _rows("benchmark", offsets if series_id == "benchmark" else [0])

    with pytest.raises(InvalidInputError, match=message):
        check_exact_date_sets(strategy_rows, benchmark_rows)


def test_row_limit_is_inclusive_and_applies_to_each_series():
    strategy_rows = _rows("strategy", range(20_000))
    benchmark_rows = _rows("benchmark", range(20_000))
    assert check_exact_date_sets(strategy_rows, benchmark_rows).ok

    for rows, series_id in ((strategy_rows, "strategy"), (benchmark_rows, "benchmark")):
        rows.append(_rows(series_id, [20_000])[0])
        with pytest.raises(InvalidInputError, match=f"{series_id} series exceeds the 20,000-row limit"):
            check_exact_date_sets(strategy_rows, benchmark_rows)
        rows.pop()
```


## `tests/unit/test_attribution.py`
```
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
```


## `tests/unit/test_audit_reconciled.py`
```
import ast
from datetime import date
from decimal import Decimal
from math import prod
from pathlib import Path

import pytest

from basismatch.audit import audit_bundle, normalize_pair, normalize_series
from basismatch.io import build_report
from basismatch.presets import load_preset

_TOLERANCE = Decimal("1e-10")


def test_bm_a_reconciles_dividend_basis():
    result = audit_bundle(load_preset("BM-A").bundle)
    assert result.verdict == "RECONCILED"
    assert result.evidence_level == "component_reconciled"
    assert result.max_reconstruction_error == Decimal(0)
    assert result.raw_spread == Decimal("0.004566048375")
    assert result.normalized_spread == Decimal("-0.001525039625")
    assert result.first_divergence_date == date(2025, 1, 3)
    delta = result.normalized_spread - result.raw_spread
    assert abs(sum(step.effect for step in result.waterfall) - delta) <= _TOLERANCE
    assert "Attribution effects depend on the frozen step order." in result.warnings
    assert (
        "Fee drag is a simplified beginning-NAV rate, not transaction-cost attribution."
        in result.warnings
    )


def test_bm_b_reconciles_withholding():
    result = audit_bundle(load_preset("BM-B").bundle)
    assert result.verdict == "RECONCILED"
    assert result.normalized_spread == Decimal(0)


def test_bm_c_reports_missing_fx_evidence():
    result = audit_bundle(load_preset("BM-C").bundle)
    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert result.evidence_level == "insufficient"
    difference = next(diff for diff in result.differences if diff.field == "currency")
    assert {"fx_rate_start", "fx_rate_end"} <= set(difference.required_evidence)
    assert result.normalized_spread is None


def test_bm_c_reconciles_after_fx_rates_are_supplied():
    bundle = load_preset("BM-C").bundle
    for row in bundle.benchmark_rows:
        row.fx_rate_start = Decimal("1.10")
        row.fx_rate_end = Decimal("1.10")
    result = audit_bundle(bundle)
    assert result.verdict == "RECONCILED"
    assert result.normalized_spread is not None


def test_bm_d_reconciles_fee_basis():
    result = audit_bundle(load_preset("BM-D").bundle)
    assert result.verdict == "RECONCILED"
    assert result.normalized_spread == Decimal("-0.001223543504")


def test_bm_e_preserves_declaration_match_and_arithmetic_warning():
    result = audit_bundle(load_preset("BM-E").bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"
    assert any("arithmetic sum" in warning for warning in result.warnings)


def test_bm_f_remains_declaration_only():
    result = audit_bundle(load_preset("BM-F").bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "declaration_only"


def test_bm_g_reconciles_combined_basis_changes_and_omits_cross_currency_raw_spread():
    result = audit_bundle(load_preset("BM-G").bundle)
    assert result.verdict == "RECONCILED"
    assert abs(result.normalized_spread - Decimal("0.015729127102311887152777778")) <= _TOLERANCE
    assert result.raw_spread is None
    assert any("source currencies differ" in warning for warning in result.warnings)


@pytest.mark.parametrize("preset_id", ["BM-A", "BM-E"])
def test_contradicted_source_return_is_invalid(preset_id):
    bundle = load_preset(preset_id).bundle
    row = bundle.benchmark_rows[1]
    row.period_return += Decimal("0.001")

    result = audit_bundle(bundle)
    assert result.verdict == "INVALID"
    assert result.evidence_level == "invalid"
    assert result.first_divergence_date == row.date
    assert all("0.001" not in warning for warning in result.warnings)
    assert "Reconstruction contradiction detected; see reconstruction evidence." in result.warnings
    assert result.normalized_spread is None


@pytest.mark.parametrize("benchmark_error", [Decimal(0), Decimal("0.03")])
def test_audit_and_report_keep_largest_reconstruction_error_and_earliest_date(benchmark_error):
    bundle = load_preset("BM-E").bundle
    first, second, *_ = bundle.strategy_rows
    first.period_return += Decimal("0.001")
    second.period_return -= Decimal("0.02")
    bundle.benchmark_rows[2].period_return += benchmark_error
    expected_max = max(Decimal("0.02"), benchmark_error)

    result = audit_bundle(bundle)
    report = build_report(bundle, result, None)

    assert result.verdict == "INVALID"
    assert result.first_divergence_date == first.date
    assert report["reconciliation"]["first_divergence_date"] == first.date.isoformat()
    assert result.max_reconstruction_error == expected_max
    assert Decimal(report["reconciliation"]["max_abs_error"]) == expected_max


def test_match_rejects_strategy_contradiction_with_missing_benchmark_price():
    bundle = load_preset("BM-E").bundle
    invalid_row = bundle.strategy_rows[0]
    invalid_row.period_return = Decimal("0.016")
    bundle.benchmark_rows[0].price_return = None

    result = audit_bundle(bundle)

    assert result.verdict == "INVALID"
    assert result.first_divergence_date == invalid_row.date
    assert result.max_reconstruction_error == Decimal("0.001")
    assert result.normalized_spread is None


def test_match_rejects_contradiction_between_partially_checkable_rows():
    bundle = load_preset("BM-F").bundle
    checked = bundle.strategy_rows[:2]
    for row in checked:
        row.price_return = row.period_return
        row.gross_dividend_yield = row.withholding_tax_rate = row.fee_drag = Decimal(0)
    checked[1].period_return += Decimal("0.001")

    result = audit_bundle(bundle)

    assert result.verdict == "INVALID"
    assert result.first_divergence_date == checked[1].date


def test_match_uses_earliest_contradiction_across_both_series():
    bundle = load_preset("BM-E").bundle
    bundle.strategy_rows[1].period_return -= Decimal("0.02")
    bundle.benchmark_rows[0].period_return += Decimal("0.001")

    result = audit_bundle(bundle)

    assert result.verdict == "INVALID"
    assert result.first_divergence_date == bundle.benchmark_rows[0].date
    assert result.max_reconstruction_error == Decimal("0.02")


def test_match_warns_when_supplied_components_are_only_partial():
    bundle = load_preset("BM-F").bundle
    bundle.strategy_rows[0].price_return = bundle.strategy_rows[0].period_return

    result = audit_bundle(bundle)

    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "declaration_only"
    assert any("Partial reconstruction evidence" in warning for warning in result.warnings)


def test_bm_a_without_dividend_components_is_unresolved():
    bundle = load_preset("BM-A").bundle
    for row in bundle.returns:
        row.price_return = row.gross_dividend_yield = None

    result = audit_bundle(bundle)
    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert result.evidence_level == "insufficient"
    assert result.normalized_spread is None
    assert any(
        "benchmark series is missing gross_dividend_yield, price_return" in warning
        for warning in result.warnings
    )


@pytest.mark.parametrize(
    ("preset_id", "series_id", "field"),
    [
        ("BM-G", "strategy", "fee_drag"),
        ("BM-A", "benchmark", "withholding_tax_rate"),
        ("BM-A", "strategy", "withholding_tax_rate"),
    ],
)
def test_reconciliation_requires_components_to_verify_both_sources(preset_id, series_id, field):
    bundle = load_preset(preset_id).bundle
    for row in bundle.returns:
        if row.series_id == series_id:
            setattr(row, field, None)

    result = audit_bundle(bundle)

    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert result.evidence_level == "insufficient"
    assert result.normalized_spread is None
    assert any(field in difference.required_evidence for difference in result.differences)
    with pytest.raises(ValueError, match=field):
        normalize_pair(bundle)


def test_bm_a_normalize_pair_matches_reported_normalized_spread():
    bundle = load_preset("BM-A").bundle
    rows = normalize_pair(bundle)
    assert len(rows) == 3
    assert rows[-1].active_spread == audit_bundle(bundle).normalized_spread
    assert rows[-1].strategy_cumulative == Decimal("0.024060048375")


def test_normalize_pair_raises_for_missing_evidence():
    with pytest.raises(ValueError, match="fx_rate_end, fx_rate_start"):
        normalize_pair(load_preset("BM-C").bundle)


def test_normalize_series_requires_matching_target_currency():
    bundle = load_preset("BM-A").bundle
    with pytest.raises(ValueError, match="base_currency must equal target.base_currency"):
        normalize_series(
            bundle.strategy_rows,
            bundle.contract.series.strategy,
            bundle.contract.to_audit_target(),
            "EUR",
        )


def test_matching_declarations_can_be_reexpressed_to_target():
    bundle = load_preset("BM-E").bundle
    bundle.contract.target.fee_basis = "gross"

    result = audit_bundle(bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"
    assert result.normalized_spread == normalize_pair(bundle)[-1].active_spread
    assert result.normalized_spread != result.raw_spread
    assert len(result.waterfall) == 5


def test_matching_declarations_with_components_can_be_reexpressed_to_price():
    bundle = load_preset("BM-F").bundle
    bundle.contract.target.return_basis = "price"
    bundle.contract.target.fee_basis = "gross"
    for row in bundle.returns:
        row.gross_dividend_yield = Decimal("0.002")
        row.withholding_tax_rate = Decimal("0.1")
        row.fee_drag = Decimal("0.0003")
        row.price_return = row.period_return - Decimal("0.0018") + row.fee_drag

    result = audit_bundle(bundle)

    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"
    strategy_growth = prod(1 + row.price_return for row in bundle.strategy_rows)
    benchmark_growth = prod(1 + row.price_return for row in bundle.benchmark_rows)
    assert result.normalized_spread == strategy_growth - benchmark_growth
    assert result.waterfall[-1].spread_after == result.normalized_spread


def test_matching_declarations_with_missing_target_evidence_remain_declared():
    bundle = load_preset("BM-F").bundle
    bundle.contract.target.return_basis = "price"

    result = audit_bundle(bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "declaration_only"
    assert result.raw_spread == Decimal("0.001998954")
    assert result.normalized_spread is None
    assert result.waterfall == []
    assert result.differences[0].field == "return_basis"
    assert "price_return" in result.differences[0].required_evidence
    for side in ("strategy", "benchmark"):
        assert any(f"{side} series is missing" in warning for warning in result.warnings)


def test_dividend_reexpression_requires_source_drag_even_when_fees_stay_net():
    bundle = load_preset("BM-E").bundle
    bundle.contract.target.return_basis = "gross_total"
    bundle.strategy_rows[0].fee_drag = None

    result = audit_bundle(bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "declaration_only"
    assert result.normalized_spread is None
    assert result.differences[0].field == "return_basis"
    assert "fee_drag" in result.differences[0].required_evidence
    assert any("strategy series is missing fee_drag" in warning for warning in result.warnings)


def test_first_divergence_prefers_normalization_change_over_earlier_active_spread():
    bundle = load_preset("BM-D").bundle
    bundle.benchmark_rows[0].fee_drag = Decimal(0)

    result = audit_bundle(bundle)
    assert result.verdict == "RECONCILED"
    assert result.first_divergence_date == date(2025, 1, 6)


def test_a_normalized_return_at_minus_one_is_invalid():
    bundle = load_preset("BM-D").bundle
    bundle.benchmark_rows[0].fee_drag = Decimal("1.014")

    result = audit_bundle(bundle)
    assert result.verdict == "INVALID"
    assert result.normalized_spread is None
    assert any("normalized return <= -1" in warning for warning in result.warnings)
    assert all(bundle.benchmark_rows[0].date.isoformat() not in warning for warning in result.warnings)


@pytest.mark.parametrize("module", ["fees", "compounding", "attribution", "audit"])
def test_t007_sources_do_not_use_binary_floating_point(module):
    source = Path(__file__).resolve().parents[2] / "src" / "basismatch" / f"{module}.py"
    for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
        assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))
        if isinstance(node, ast.Call):
            assert not (isinstance(node.func, ast.Name) and node.func.id == "float")
            assert not (
                isinstance(node.func, ast.Attribute) and node.func.attr in {"float", "from_float"}
            )
```


## `tests/unit/test_audit_verdicts.py`
```
"""Verdict ordering from implementation plan §4.4 and preset outcomes from book §10.1."""

from datetime import date
from decimal import Decimal

import pytest

from basismatch.audit import audit_bundle
from basismatch.presets import load_preset


@pytest.fixture
def bundle():
    return load_preset("BM-F").bundle


def _assert_unavailable_spreads(result):
    assert result.raw_spread is None
    assert result.normalized_spread is None
    assert result.first_divergence_date is None
    assert result.waterfall == []


@pytest.mark.parametrize(
    ("error", "message"),
    [
        ("duplicate", "Duplicate date"),
        ("out_of_order", "strictly increasing"),
        ("empty", "strategy series is empty"),
    ],
)
def test_invalid_structure_is_priority_one(bundle, error, message):
    # Plan §4.4.1 rejects invalid structure before auditing either declaration.
    strategy_rows = bundle.strategy_rows
    if error == "duplicate":
        strategy_rows[1] = strategy_rows[0]
    elif error == "out_of_order":
        strategy_rows.reverse()
    else:
        strategy_rows.clear()
    bundle.returns = strategy_rows + bundle.benchmark_rows

    result = audit_bundle(bundle)

    assert result.verdict == "INVALID"
    assert result.evidence_level == "invalid"
    assert len(result.warnings) == 1
    assert message in result.warnings[0]
    assert all(row.date.isoformat() not in result.warnings[0] for row in bundle.returns)
    _assert_unavailable_spreads(result)


def test_missing_fx_fixing_is_priority_two(bundle):
    # Plan §4.4.2 classifies missing key metadata as UNKNOWN ahead of date mismatch.
    bundle.contract.series.benchmark.currency = "EUR"
    bundle.returns.pop()

    result = audit_bundle(bundle)

    assert result.verdict == "UNKNOWN"
    assert result.evidence_level == "insufficient"
    assert "fx_fixing" in result.warnings[0]
    _assert_unavailable_spreads(result)


def test_duplicate_date_takes_priority_over_missing_fx_fixing(bundle):
    # Plan §4.4.1 precedes §4.4.2 even if the structural error is on the other side.
    bundle.contract.series.strategy.currency = "EUR"
    bundle.returns.append(bundle.benchmark_rows[-1])

    result = audit_bundle(bundle)

    assert result.verdict == "INVALID"
    assert "Duplicate date" in result.warnings[0]
    _assert_unavailable_spreads(result)


@pytest.mark.parametrize("contract_mismatch", [False, True])
def test_date_mismatch_takes_priority_over_contract_comparison(bundle, contract_mismatch):
    # Plan §4.4.3 and book §5.4 prohibit silently intersecting unequal date sets.
    bundle.returns.remove(bundle.benchmark_rows[1])
    if contract_mismatch:
        bundle.contract.series.benchmark.return_basis = "price"

    result = audit_bundle(bundle)

    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert result.evidence_level == "insufficient"
    _assert_unavailable_spreads(result)
    difference = result.differences[0]
    assert difference.field == "date_set"
    assert difference.severity == "high"
    assert difference.normalizable is False
    assert difference.required_evidence == ["matching_date_coverage"]
    assert "Date coverage differs between the strategy and benchmark series." in result.warnings


@pytest.mark.parametrize(
    ("field", "value"), [("calendar_id", "LSE"), ("valuation_cutoff", "LSE_CLOSE")]
)
def test_calendar_and_cutoff_mismatches_block_comparability(bundle, field, value):
    # Plan §4.4.3 and book §5.4 require common calendar and valuation metadata.
    setattr(bundle.contract.series.benchmark, field, value)

    result = audit_bundle(bundle)

    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert result.evidence_level == "insufficient"
    assert result.differences[0].field == field
    assert result.differences[0].required_evidence == ["resampled_same_calendar_data"]
    assert result.raw_spread == Decimal("0.001998954")
    assert result.normalized_spread is None
    assert result.first_divergence_date == date(2025, 1, 3)


def test_bm_f_clean_declaration_match(bundle):
    # Plan §4.4.4 and book §§2.3 and 10.1 distinguish declaration from verification.
    result = audit_bundle(bundle)

    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "declaration_only"
    assert result.raw_spread == result.normalized_spread == Decimal("0.001998954")
    assert result.first_divergence_date == date(2025, 1, 3)
    assert "Declarations match; upstream truth is not verified." in result.warnings


def test_declared_match_outside_target_has_no_normalized_spread(bundle):
    bundle.contract.target.return_basis = "price"

    result = audit_bundle(bundle)

    assert result.verdict == "MATCH_DECLARED"
    assert result.raw_spread == Decimal("0.001998954")
    assert result.normalized_spread is None
    assert any("target needs component" in warning for warning in result.warnings)


def test_bm_e_reports_arithmetic_and_uses_geometric_returns():
    # Book §§6.4 and 10.1 use arithmetic sums only for diagnostics.
    result = audit_bundle(load_preset("BM-E").bundle)

    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"
    assert result.raw_spread == result.normalized_spread == Decimal("0.0063184")
    assert any("arithmetic" in warning and "Geometric" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    ("declared", "reported"),
    [
        ("geometric", Decimal("0.019")),
        ("arithmetic_sum", Decimal("0.0186286")),
    ],
)
def test_reported_cumulative_warns_when_only_the_opposite_method_matches(declared, reported):
    bundle = load_preset("BM-E").bundle
    contract = bundle.contract.series.benchmark
    contract.reported_cumulative_method = declared
    contract.reported_cumulative_return = reported

    result = audit_bundle(bundle)

    assert all(declared not in warning for warning in result.warnings)
    assert (
        "benchmark: reported_cumulative_return contradicts reported_cumulative_method."
        in result.warnings
    )


@pytest.mark.parametrize(
    ("reported", "method", "expected_warning"),
    [
        (None, "geometric", "Incomplete reported-cumulative"),
        (Decimal(0), None, "Incomplete reported-cumulative"),
        (Decimal(0), "geometric", "inconsistent"),
    ],
)
def test_reported_cumulative_diagnostics_survive_date_mismatch(
    bundle, reported, method, expected_warning
):
    bundle.contract.series.strategy.reported_cumulative_return = reported
    bundle.contract.series.strategy.reported_cumulative_method = method
    bundle.returns.pop()

    result = audit_bundle(bundle)

    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert any(expected_warning in warning for warning in result.warnings)


def test_bm_c_missing_fx_evidence():
    # Plan §4.4.6 requires the missing evidence and book §10.1 defines BM-C.
    result = audit_bundle(load_preset("BM-C").bundle)

    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert result.evidence_level == "insufficient"
    difference = next(difference for difference in result.differences if difference.field == "currency")
    assert difference.required_evidence == ["fx_rate_start", "fx_rate_end"]
    assert any(
        "benchmark series is missing fx_rate_end, fx_rate_start" in warning
        for warning in result.warnings
    )
    assert result.raw_spread is None
    assert result.normalized_spread is None
    assert result.first_divergence_date == date(2025, 1, 3)


def test_bm_a_reconciles_with_component_normalization():
    # T007 completes reconstruction and reconciliation under plan §4.4.5.
    result = audit_bundle(load_preset("BM-A").bundle)

    assert result.verdict == "RECONCILED"
    assert result.evidence_level == "component_reconciled"
    assert result.raw_spread == Decimal("0.004566048375")
    assert result.normalized_spread == Decimal("-0.001525039625")
    assert len(result.waterfall) == 5
    assert result.first_divergence_date == date(2025, 1, 3)
    assert "Attribution effects depend on the frozen step order." in result.warnings
    assert any(diff.field == "return_basis" and diff.severity == "high" for diff in result.differences)


@pytest.mark.parametrize("calendar_mismatch", [False, True])
@pytest.mark.parametrize(
    ("second_return", "expected_date"),
    [(Decimal(0), None), (Decimal("0.0000000001"), date(2025, 1, 6))],
)
def test_first_divergence_uses_inclusive_tolerance_on_geometric_cumulatives(
    bundle, calendar_mismatch, second_return, expected_date
):
    # Book §6.6 uses an inclusive 1e-10 tolerance.
    for row in bundle.returns:
        row.period_return = Decimal(0)
    bundle.strategy_rows[0].period_return = Decimal("0.0000000001")
    bundle.strategy_rows[1].period_return = second_return
    if calendar_mismatch:
        bundle.contract.series.benchmark.calendar_id = "LSE"

    result = audit_bundle(bundle)

    assert result.first_divergence_date == expected_date
```


## `tests/unit/test_benchmark_runtime.py`
```
"""Verify the benchmark command's exit status without running timed audits."""

from pathlib import Path
from runpy import run_path
from unittest.mock import Mock, call

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "benchmark_runtime.py"


@pytest.mark.parametrize(("median_seconds", "exit_code"), [(4.0, 1), (3.0, 0)])
def test_main_exits_with_status_for_10k_median(monkeypatch, median_seconds, exit_code):
    main = run_path(str(_SCRIPT))["main"]
    benchmark = Mock(side_effect=[median_seconds, 5.0])
    monkeypatch.setitem(main.__globals__, "benchmark", benchmark)

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == exit_code
    assert benchmark.call_args_list == [call(10_000), call(20_000)]
```


## `tests/unit/test_compounding.py`
```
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
```


## `tests/unit/test_contract_diff.py`
```
"""Pairwise contract differences and target evidence from plan §§4.4 and 6.2."""

from datetime import date
from decimal import Decimal

import pytest

from basismatch.contract_diff import (
    contracts_match,
    diff_contracts,
    required_evidence_for_normalization,
)
from basismatch.models import AuditTarget, ReturnRow, SeriesContract


@pytest.fixture
def contract():
    return SeriesContract(
        return_basis="price",
        fee_basis="gross",
        currency="USD",
        calendar_id="NYSE",
        valuation_cutoff="NYSE_CLOSE",
        source_name="synthetic",
    )


@pytest.fixture
def target():
    return AuditTarget(return_basis="price", fee_basis="gross", base_currency="USD")


@pytest.fixture
def row():
    return ReturnRow(date=date(2025, 1, 3), series_id="strategy", period_return=0)


@pytest.mark.parametrize(
    ("field", "value", "severity", "normalizable", "required_evidence"),
    [
        ("return_basis", "gross_total", "high", True, ["price_return", "gross_dividend_yield"]),
        (
            "return_basis", "net_total", "high", True,
            ["price_return", "gross_dividend_yield", "withholding_tax_rate"],
        ),
        ("fee_basis", "net", "medium", True, ["fee_drag"]),
        ("currency", "EUR", "high", True, ["fx_rate_start", "fx_rate_end"]),
        ("calendar_id", "LSE", "high", False, ["resampled_same_calendar_data"]),
        ("valuation_cutoff", "LSE_CLOSE", "high", False, ["resampled_same_calendar_data"]),
    ],
)
def test_diff_contracts(contract, target, field, value, severity, normalizable, required_evidence):
    benchmark = contract.model_copy(update={field: value})
    differences = diff_contracts(contract, benchmark, target)

    assert len(differences) == 1
    difference = differences[0]
    assert difference.field == field
    assert difference.strategy_value == getattr(contract, field)
    assert difference.benchmark_value == value
    assert difference.severity == severity
    assert difference.normalizable is normalizable
    assert difference.required_evidence == required_evidence
    assert not contracts_match(contract, benchmark, target)


def test_net_total_target_adds_tax_evidence_to_return_basis_difference(contract, target):
    benchmark = contract.model_copy(update={"return_basis": "gross_total"})
    target = target.model_copy(update={"return_basis": "net_total"})

    assert diff_contracts(contract, benchmark, target)[0].required_evidence == [
        "price_return", "gross_dividend_yield", "withholding_tax_rate"
    ]
    assert diff_contracts(contract, contract, target) == []


def test_fx_fixing_is_not_verdict_relevant_for_shared_base_currency(contract, target):
    strategy = contract.model_copy(update={"fx_fixing": "ECB_REFERENCE"})
    benchmark = strategy.model_copy(update={"fx_fixing": "LSE_CLOSE"})

    differences = diff_contracts(strategy, benchmark, target)
    [difference] = [d for d in differences if d.field == "fx_fixing"]
    assert difference.strategy_value == "ECB_REFERENCE"
    assert difference.benchmark_value == "LSE_CLOSE"
    assert difference.severity == "low"
    assert difference.normalizable is True
    assert difference.required_evidence == []
    verdict_relevant = [
        d for d in differences
        if d.field == "fx_fixing" and (d.severity in ("medium", "high") or d.required_evidence)
    ]
    assert verdict_relevant == []
    assert contracts_match(strategy, benchmark, target)


def test_fx_fixing_matters_for_shared_non_base_currency(contract, target):
    strategy = contract.model_copy(update={"currency": "EUR", "fx_fixing": "ECB_REFERENCE"})
    benchmark = strategy.model_copy(update={"fx_fixing": "LSE_CLOSE"})

    [difference] = diff_contracts(strategy, benchmark, target)
    assert difference.field == "fx_fixing"
    assert difference.strategy_value == "ECB_REFERENCE"
    assert difference.benchmark_value == "LSE_CLOSE"
    assert difference.severity == "medium"
    assert difference.normalizable is True
    assert difference.required_evidence == ["fx_rate_start", "fx_rate_end"]
    assert contracts_match(strategy, strategy, target)
    assert not contracts_match(strategy, benchmark, target)


def test_fx_fixing_difference_is_reported_when_currencies_differ(contract, target):
    strategy = contract.model_copy(update={"fx_fixing": "LSE_CLOSE"})
    benchmark = contract.model_copy(update={"currency": "EUR", "fx_fixing": "ECB_REFERENCE"})

    assert [difference.field for difference in diff_contracts(strategy, benchmark, target)] == [
        "currency", "fx_fixing"
    ]


@pytest.mark.parametrize(
    ("source_updates", "target_updates", "expected"),
    [
        (
            {}, {"return_basis": "net_total"},
            ["gross_dividend_yield", "price_return", "withholding_tax_rate"],
        ),
        ({"return_basis": "gross_total"}, {}, ["gross_dividend_yield", "price_return"]),
        # R-03 requires source price reconstruction even for fee-only or FX-only changes.
        ({}, {"fee_basis": "net"}, ["fee_drag", "price_return"]),
        ({"currency": "EUR"}, {}, ["fx_rate_end", "fx_rate_start", "price_return"]),
        (
            {"return_basis": "net_total", "fee_basis": "net"},
            {"return_basis": "net_total", "fee_basis": "net"},
            [],
        ),
        (
            {"return_basis": "net_total", "fee_basis": "net", "currency": "EUR"},
            {"return_basis": "net_total", "fee_basis": "net"},
            # R-03 requires a source fee drag even when both fee bases stay net.
            ["fee_drag", "fx_rate_end", "fx_rate_start", "gross_dividend_yield", "price_return",
             "withholding_tax_rate"],
        ),
    ],
)
def test_required_evidence_for_normalization(
    contract, target, row, source_updates, target_updates, expected
):
    source = contract.model_copy(update=source_updates)
    target = target.model_copy(update=target_updates)
    assert required_evidence_for_normalization([row], source, target) == expected


def test_components_are_required_on_every_row_and_zero_is_present(contract, target, row):
    target = target.model_copy(update={"fee_basis": "net"})
    # R-03 requires price evidence, including on a fee-only change.
    complete = row.model_copy(update={"price_return": Decimal(0), "fee_drag": Decimal(0)})
    partial = complete.model_copy(update={"date": date(2025, 1, 6), "fee_drag": None})

    assert required_evidence_for_normalization([complete], contract, target) == []
    assert required_evidence_for_normalization([complete, partial], contract, target) == ["fee_drag"]
```
