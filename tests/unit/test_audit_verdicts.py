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
