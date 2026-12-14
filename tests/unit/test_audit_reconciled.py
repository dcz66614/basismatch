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
