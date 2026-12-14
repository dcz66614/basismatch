"""Exercise plan §6.4 from local input texts through UI data and exports."""

import csv
import json
from contextlib import nullcontext
from decimal import Decimal
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

from jsonschema import Draft202012Validator, FormatChecker

from basismatch import app, io, ui_components
from basismatch.audit import normalize_pair
from basismatch.models import NormalizedRow
from basismatch.presets import examples_dir

TOLERANCE = Decimal("1e-10")
REPORT_SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "basismatch.report.v1.schema.json"


def preset_texts(preset_id: str) -> tuple[str, str]:
    directory = examples_dir() / preset_id
    return (
        (directory / "returns.csv").read_text(encoding="utf-8"),
        (directory / "contract.json").read_text(encoding="utf-8"),
    )


def test_clean_match_displays_declaration_only():
    result, report, _ = io.run_audit(*preset_texts("BM-F"))
    display = ui_components.verdict_display(result)
    assert display["headline"] == report["verdict"] == "MATCH_DECLARED"
    assert display["evidence_level"] == report["evidence_level"] == "declaration_only"
    assert ui_components.difference_rows(result) == []


def test_stripped_dividends_display_missing_evidence():
    returns, contract = preset_texts("BM-A")
    bundle = io.load_bundle(returns, contract)
    for row in bundle.benchmark_rows:
        row.gross_dividend_yield = None

    result, report, normalized_csv = io.run_audit(io.returns_to_csv_text(bundle.returns), contract)
    assert result.verdict == report["verdict"] == "MISMATCH_UNRESOLVED"
    difference = next(
        row for row in ui_components.difference_rows(result) if row["field"] == "return_basis"
    )
    assert "UNKNOWN / NEEDS DATA" in difference["required_evidence"]
    assert "gross_dividend_yield" in difference["required_evidence"]
    assert report["cumulative"]["normalized_spread"] is None
    assert normalized_csv is None


def test_full_dividend_components_reconcile_and_reverse_the_spread():
    result, report, normalized_csv = io.run_audit(*preset_texts("BM-A"))
    display = ui_components.verdict_display(result)
    assert display["headline"] == report["verdict"] == "RECONCILED"
    raw = Decimal(report["cumulative"]["raw_spread"])
    normalized = Decimal(report["cumulative"]["normalized_spread"])
    assert raw > 0 > normalized
    assert abs(raw - Decimal("0.004566048375")) <= TOLERANCE
    assert abs(normalized - Decimal("-0.001525039625")) <= TOLERANCE
    assert (display["raw_spread"], display["normalized_spread"]) == ("+0.4566 pp", "-0.1525 pp")
    assert normalized_csv is not None


def test_missing_fx_displays_evidence_gap_until_fx_is_supplied():
    returns, contract = preset_texts("BM-C")
    missing, missing_report, missing_csv = io.run_audit(returns, contract)
    assert missing.verdict == missing_report["verdict"] == "MISMATCH_UNRESOLVED"
    assert missing_csv is None
    currency = next(
        row for row in ui_components.difference_rows(missing) if row["field"] == "currency"
    )
    assert "UNKNOWN / NEEDS DATA" in currency["required_evidence"]
    assert all(field in currency["required_evidence"] for field in ("fx_rate_start", "fx_rate_end"))

    bundle = io.load_bundle(returns, contract)
    for row in bundle.benchmark_rows:
        row.fx_rate_start = row.fx_rate_end = Decimal("1.10")
    result, report, normalized_csv = io.run_audit(io.returns_to_csv_text(bundle.returns), contract)
    assert ui_components.verdict_display(result)["headline"] == report["verdict"] == "RECONCILED"
    assert report["cumulative"]["normalized_spread"] is not None
    assert normalized_csv is not None


def test_combined_waterfall_closes_from_source_to_normalized_spread():
    result, report, _ = io.run_audit(*preset_texts("BM-G"))
    assert result.verdict == report["verdict"] == "RECONCILED"
    assert result.raw_spread is None
    assert report["cumulative"]["raw_spread"] is None
    steps = report["waterfall"]["steps"]
    assert [step["step"] for step in steps] == report["waterfall"]["order"]
    assert len(steps) == 5
    source = Decimal(steps[0]["spread_before"])
    running = source
    for step in steps:
        assert abs(Decimal(step["spread_before"]) - running) <= TOLERANCE
        running += Decimal(step["effect"])
        assert abs(Decimal(step["spread_after"]) - running) <= TOLERANCE
    normalized = Decimal(report["cumulative"]["normalized_spread"])
    assert abs(running - normalized) <= TOLERANCE

    figure, data = ui_components.waterfall_figure(
        result.waterfall, result.raw_spread, result.normalized_spread,
        raw_spread_comparable=result.raw_spread_comparable,
    )
    assert figure is not None
    assert data["labels"][0] == "Source spread (source-basis diagnostic)"
    displayed = [Decimal(value) / 100 for value in data["pp"]]
    expected = [source, *(Decimal(step["effect"]) for step in steps), normalized]
    for actual, target in zip(displayed, expected, strict=True):
        assert abs(actual - target) <= TOLERANCE


def test_upload_edit_keeps_audit_snapshot_stale_until_rerun(monkeypatch):
    class SessionState(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__

    state = SessionState()
    streamlit = SimpleNamespace(session_state=state, spinner=lambda _: nullcontext())
    monkeypatch.setattr(app, "st", streamlit)
    returns, contract = (text.encode("utf-8") for text in preset_texts("BM-F"))
    app._load_inputs(None, (returns, contract))
    assert state.phase == "READY"
    app._run_audit()
    original = state.audit
    assert state.stale is False
    assert original.result.verdict == "MATCH_DECLARED"

    edited = returns.replace(b",0.008,", b",0.009,")
    assert edited != returns
    app._load_inputs(None, (edited, contract))
    assert state.phase == "READY"
    assert state.stale is True
    assert state.audit is original
    app._run_audit()
    assert state.phase == "RESULT"
    assert state.stale is False
    assert state.audit.report["input_sha256"] != original.report["input_sha256"]


def test_downloads_validate_and_preserve_normalized_values():
    inputs = preset_texts("BM-G")
    result, report, normalized_csv = io.run_audit(*inputs)
    report_json = io.report_to_json(report)
    downloaded_report = json.loads(report_json)
    validator = Draft202012Validator(
        json.loads(REPORT_SCHEMA.read_text(encoding="utf-8")), format_checker=FormatChecker()
    )
    validator.validate(downloaded_report)
    assert io.report_to_json(io.run_audit(*inputs)[1]) == report_json
    assert normalized_csv is not None
    downloaded_rows = list(csv.DictReader(StringIO(normalized_csv)))
    expected_rows = normalize_pair(io.load_bundle(*inputs))
    assert downloaded_rows == ui_components.evidence_rows(result, expected_rows)
    assert [NormalizedRow.model_validate(row) for row in downloaded_rows] == expected_rows

    final = downloaded_rows[-1]
    cumulative = downloaded_report["cumulative"]
    assert Decimal(final["strategy_cumulative"]) == Decimal(cumulative["strategy_normalized"])
    assert Decimal(final["benchmark_cumulative"]) == Decimal(cumulative["benchmark_normalized"])
    assert Decimal(final["active_spread"]) == Decimal(cumulative["normalized_spread"])
