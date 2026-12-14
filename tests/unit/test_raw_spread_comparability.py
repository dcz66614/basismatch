"""FIX-R1-03: raw spread must carry explicit comparability metadata.

GPT final review R1 (P2): the raw spread was published under differing
return definitions with no non-comparability label, while PROJECT_BOOK
§7.3 allows raw cumulative returns only "when comparable". The waterfall
source baseline stays, but it is a source-basis diagnostic whenever the
two series' return definitions differ.
"""

import json
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator

from basismatch import io, ui_components
from basismatch.contract_diff import raw_spread_comparable
from basismatch.models import AuditTarget, SeriesContract
from basismatch.presets import examples_dir

DIAGNOSTIC_LABEL = "Raw spread (source-basis diagnostic — definitions differ, not comparable)"
REPORT_SCHEMA = (
    Path(__file__).resolve().parents[2] / "schemas" / "basismatch.report.v1.schema.json"
)


def _audit(preset_id: str):
    directory = examples_dir() / preset_id
    return io.run_audit_data(
        (directory / "returns.csv").read_text(encoding="utf-8"),
        (directory / "contract.json").read_text(encoding="utf-8"),
    )


def test_bm_a_raw_spread_is_labelled_non_comparable_and_unchanged() -> None:
    result, report, _ = _audit("BM-A")
    cumulative = report["cumulative"]
    assert cumulative["raw_spread"] == "0.004566048375"
    assert cumulative["raw_spread_comparable"] is False
    assert cumulative["raw_spread_basis"] == "source_basis_diagnostic"
    assert result.raw_spread_comparable is False
    assert result.raw_spread_basis == "source_basis_diagnostic"
    # Waterfall math and the BM anchor must not move.
    assert result.waterfall[0].spread_before == Decimal("0.004566048375")
    assert result.normalized_spread == Decimal("-0.001525039625")


def test_bm_f_same_definition_raw_spread_is_comparable() -> None:
    result, report, _ = _audit("BM-F")
    cumulative = report["cumulative"]
    assert cumulative["raw_spread"] == "0.001998954"
    assert cumulative["raw_spread_comparable"] is True
    assert cumulative["raw_spread_basis"] == "comparable"
    assert result.raw_spread_comparable is True
    assert result.raw_spread_basis == "comparable"


def test_fee_only_difference_is_non_comparable() -> None:
    # BM-D: gross_total/net vs gross_total/gross — only the fee basis differs.
    result, report, _ = _audit("BM-D")
    assert result.verdict == "RECONCILED"
    assert report["cumulative"]["raw_spread"] == "-0.003060677"
    assert report["cumulative"]["raw_spread_comparable"] is False
    assert report["cumulative"]["raw_spread_basis"] == "source_basis_diagnostic"


def test_dividend_only_difference_is_non_comparable() -> None:
    # BM-B: gross_total/gross vs net_total/gross — only the dividend basis differs.
    result, report, _ = _audit("BM-B")
    assert result.verdict == "RECONCILED"
    assert report["cumulative"]["raw_spread_comparable"] is False
    assert report["cumulative"]["raw_spread_basis"] == "source_basis_diagnostic"


def test_reported_compounding_method_alone_stays_comparable() -> None:
    # BM-E differs only in reported_cumulative_method. The raw cumulative is
    # always a geometric recomputation from period returns (book §6.4), so
    # the reported method does not change the raw spread's definition.
    result, report, _ = _audit("BM-E")
    assert result.verdict == "MATCH_DECLARED"
    assert report["cumulative"]["raw_spread_comparable"] is True
    assert report["cumulative"]["raw_spread_basis"] == "comparable"


def test_cross_currency_raw_spread_stays_absent_and_non_comparable() -> None:
    result, report, _ = _audit("BM-G")
    assert result.raw_spread is None
    assert report["cumulative"]["raw_spread"] is None
    assert report["cumulative"]["raw_spread_comparable"] is False
    assert report["cumulative"]["raw_spread_basis"] == "source_basis_diagnostic"


def _contract(**overrides) -> SeriesContract:
    fields = {
        "return_basis": "net_total",
        "fee_basis": "net",
        "currency": "USD",
        "calendar_id": "NYSE",
        "valuation_cutoff": "NYSE_CLOSE",
        "source_name": "synthetic",
        "fx_fixing": None,
    }
    fields.update(overrides)
    return SeriesContract(**fields)


_TARGET = AuditTarget(base_currency="USD", return_basis="net_total", fee_basis="net")


def test_comparability_rule_dimensions() -> None:
    base = _contract()
    assert raw_spread_comparable(base, _contract(), _TARGET) is True
    assert raw_spread_comparable(base, _contract(return_basis="price"), _TARGET) is False
    assert raw_spread_comparable(base, _contract(fee_basis="gross"), _TARGET) is False
    assert raw_spread_comparable(base, _contract(currency="EUR"), _TARGET) is False
    assert raw_spread_comparable(base, _contract(calendar_id="LSE"), _TARGET) is False
    assert raw_spread_comparable(base, _contract(valuation_cutoff="LSE_CLOSE"), _TARGET) is False
    # FX fixing cannot affect base-currency raw returns.
    assert raw_spread_comparable(
        _contract(fx_fixing="WM"), _contract(fx_fixing="ECB"), _TARGET
    ) is True
    # Same non-base currency with different fixings: declarations disagree.
    assert raw_spread_comparable(
        _contract(currency="EUR", fx_fixing="WM"),
        _contract(currency="EUR", fx_fixing="ECB"),
        _TARGET,
    ) is False
    # Reported compounding method is a source diagnostic, not a definition change.
    assert raw_spread_comparable(
        base, _contract(reported_cumulative_method="arithmetic_sum"), _TARGET
    ) is True


def test_ui_labels_raw_spread_by_comparability() -> None:
    bm_a, _, _ = _audit("BM-A")
    display = ui_components.verdict_display(bm_a)
    assert display["raw_spread"] == "+0.4566 pp"
    assert display["raw_spread_label"] == DIAGNOSTIC_LABEL

    bm_f, _, _ = _audit("BM-F")
    assert ui_components.verdict_display(bm_f)["raw_spread_label"] == "Raw spread"


def test_waterfall_baseline_label_marks_diagnostic() -> None:
    bm_a, _, _ = _audit("BM-A")
    _, data = ui_components.waterfall_figure(
        bm_a.waterfall, bm_a.raw_spread, bm_a.normalized_spread,
        raw_spread_comparable=bm_a.raw_spread_comparable,
    )
    assert data["labels"][0] == "Raw spread (source-basis diagnostic)"
    assert data["display_pp"][0] == "+0.4566"

    bm_g, _, _ = _audit("BM-G")
    _, data = ui_components.waterfall_figure(
        bm_g.waterfall, bm_g.raw_spread, bm_g.normalized_spread,
        raw_spread_comparable=bm_g.raw_spread_comparable,
    )
    assert data["labels"][0] == "Source spread (source-basis diagnostic)"


def test_report_schema_requires_comparability_metadata() -> None:
    schema = json.loads(REPORT_SCHEMA.read_text(encoding="utf-8"))
    required = schema["properties"]["cumulative"]["required"]
    assert "raw_spread_comparable" in required
    assert "raw_spread_basis" in required
    _, report, _ = _audit("BM-A")
    Draft202012Validator(schema).validate(report)
