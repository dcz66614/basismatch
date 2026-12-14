"""Exercise the local Streamlit flow with synthetic inputs."""

import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from basismatch import io
from basismatch.audit import audit_bundle
from basismatch.models import AuditResult
from basismatch.presets import examples_dir, load_preset
from basismatch.ui_components import difference_rows, format_pp, verdict_display

_APP_PATH = Path(__file__).resolve().parents[2] / "src" / "basismatch" / "app.py"


def _button(app: AppTest, label: str):
    return next(button for button in app.button if button.label == label)


def _displayed_text(app: AppTest) -> str:
    return "\n".join(
        item.value
        for elements in (app.markdown, app.text, app.caption, app.success, app.warning, app.error)
        for item in elements
    )


@pytest.fixture
def app() -> AppTest:
    # The first table render imports pandas and Arrow in the script runner.
    return AppTest.from_file(str(_APP_PATH), default_timeout=60).run()


def test_initial_page(app: AppTest) -> None:
    assert not app.exception
    assert app.title[0].value == "BasisMatch — Return-Definition Contract Auditor"
    assert "LOCAL / NO TELEMETRY" in _displayed_text(app)
    assert "NO AUDIT YET" in _displayed_text(app)
    assert app.session_state["phase"] == "EMPTY"
    assert _button(app, "Run audit").proto.disabled


@pytest.mark.parametrize(
    ("preset", "verdict", "detail"),
    [
        ("BM-F", "MATCH_DECLARED", "does not verify upstream truth"),
        ("BM-C", "MISMATCH_UNRESOLVED", "fx_rate_start"),
        ("BM-A", "RECONCILED", "Normalized spread **-0.1525 pp**"),
    ],
)
def test_preset_audit(app: AppTest, preset: str, verdict: str, detail: str) -> None:
    app.selectbox(key="source").select(preset).run()
    assert app.session_state["phase"] == "READY"
    assert "NO AUDIT YET" in _displayed_text(app)

    _button(app, "Run audit").click().run()
    assert not app.exception
    assert app.session_state["phase"] == "RESULT"
    assert verdict in _displayed_text(app)
    assert detail in _displayed_text(app)
    # R-14 prepares audit downloads only on explicit request.
    _button(app, "Prepare export files").click().run()
    downloads = {element.label: element.proto.disabled for element in app.get("download_button")}
    assert downloads["Download audit_report.json"] is False
    assert downloads["Download normalized_returns.csv"] is (preset == "BM-C")
    if preset == "BM-C":
        assert "UNKNOWN / NEEDS DATA" in app.dataframe[0].value.to_string()
    if preset == "BM-A":
        difference_labels = [item.value for item in app.markdown if "DIFFERS" in item.value]
        assert any(":orange[DIFFERS]" in label for label in difference_labels)


def test_r14_serializes_exports_only_when_prepared(app: AppTest, monkeypatch) -> None:
    report_to_json = Mock(wraps=io.report_to_json)
    rows_to_csv = Mock(wraps=io.normalized_to_csv_text)
    monkeypatch.setattr(io, "report_to_json", report_to_json)
    monkeypatch.setattr(io, "normalized_to_csv_text", rows_to_csv)

    app.selectbox(key="source").select("BM-A").run()
    _button(app, "Run audit").click().run()

    assert not app.exception
    assert (report_to_json.call_count, rows_to_csv.call_count) == (0, 0)
    assert app.get("plotly_chart")
    assert "Download audit_report.json" not in [item.label for item in app.get("download_button")]

    _button(app, "Prepare export files").click().run()
    assert not app.exception
    report_to_json.assert_called_once_with(app.session_state["audit"].report)
    rows_to_csv.assert_called_once_with(app.session_state["audit"].normalized_rows)
    prepared = app.session_state["prepared_exports"]
    assert json.loads(prepared.report_json)["verdict"] == "RECONCILED"
    assert prepared.normalized_csv.startswith("date,strategy_return,benchmark_return,")
    app.run()
    assert (report_to_json.call_count, rows_to_csv.call_count) == (1, 1)


def test_changing_preset_keeps_previous_audit_stale_until_rerun(app: AppTest) -> None:
    app.selectbox(key="source").select("BM-A").run()
    _button(app, "Run audit").click().run()
    _button(app, "Prepare export files").click().run()
    assert "prepared_exports" in app.session_state
    app.selectbox(key="source").select("BM-C").run()

    assert not app.exception
    assert app.session_state["stale"] is True
    shown = _displayed_text(app)
    assert "Inputs changed — results are stale. Run audit again." in shown
    assert "RECONCILED (STALE)" in shown
    assert "-0.1525 pp" in shown
    assert "prepared_exports" not in app.session_state
    assert _button(app, "Prepare export files").proto.disabled
    download_labels = {element.label for element in app.get("download_button")}
    assert download_labels.isdisjoint({"Download audit_report.json", "Download normalized_returns.csv"})

    _button(app, "Run audit").click().run()
    assert not app.exception
    assert app.session_state["stale"] is False
    assert "MISMATCH_UNRESOLVED" in _displayed_text(app)
    assert "0.1525 pp" not in _displayed_text(app)


def test_r05_invalid_upload_has_a_report_and_resets(app: AppTest) -> None:
    directory = examples_dir() / "BM-F"
    app.file_uploader(key="returns_0").upload("returns.csv", (directory / "returns.csv").read_bytes())
    app.file_uploader(key="contract_0").upload("contract.json", b"{").run()
    assert not app.exception
    # R-05 makes malformed uploads auditable.
    assert app.session_state["phase"] == "READY"
    _button(app, "Run audit").click().run()
    assert not app.exception
    assert app.session_state["phase"] == "RESULT"
    assert "INVALID" in app.error[0].value
    assert "invalid JSON" in _displayed_text(app)

    contract_bytes = (directory / "contract.json").read_bytes()
    app.file_uploader(key="contract_0").set_value(
        ("contract.json", contract_bytes, "application/json")
    ).run()
    _button(app, "Run audit").click().run()
    assert not app.exception
    assert "MATCH_DECLARED" in _displayed_text(app)

    app.file_uploader(key="returns_0").clear().run()
    assert app.session_state["stale"] is True
    assert "MATCH_DECLARED (STALE)" in _displayed_text(app)
    _button(app, "Reset").click().run()
    assert not app.exception
    assert app.session_state["phase"] == "EMPTY"
    assert app.session_state["stale"] is False
    assert "NO AUDIT YET" in _displayed_text(app)
    assert _button(app, "Run audit").proto.disabled


def test_match_declared_explains_scope_of_verdict() -> None:
    result = AuditResult(verdict="MATCH_DECLARED", evidence_level="declaration_only")
    display = verdict_display(result)
    assert "does not verify" in display["caption"]
    assert "verified true" not in " ".join(display.values())


def test_r07_fee_mismatch_hides_raw_spread_and_curves(app: AppTest) -> None:
    directory = examples_dir() / "BM-F"
    contract = json.loads((directory / "contract.json").read_text())
    contract["series"]["benchmark"]["fee_basis"] = "gross"
    app.file_uploader(key="returns_0").upload("returns.csv", (directory / "returns.csv").read_bytes())
    app.file_uploader(key="contract_0").upload("contract.json", json.dumps(contract).encode()).run()
    _button(app, "Run audit").click().run()

    assert not app.exception
    assert "MISMATCH_UNRESOLVED" in app.warning[0].value
    assert "Raw spread **—**" in _displayed_text(app)
    assert not app.get("plotly_chart")


def test_difference_rows_show_missing_fx_evidence() -> None:
    rows = difference_rows(audit_bundle(load_preset("BM-C").bundle))
    currency = next(row for row in rows if row["field"] == "currency")
    assert "fx_rate_start" in currency["required_evidence"]
    assert "UNKNOWN / NEEDS DATA" in currency["required_evidence"]


def test_format_percentage_points() -> None:
    assert format_pp(None) == "—"
    assert format_pp(Decimal("0.004566048375")) == "+0.4566 pp"


def test_r05_incomplete_upload_renders_unknown_result(app: AppTest) -> None:
    directory = examples_dir() / "BM-F"
    contract = json.loads((directory / "contract.json").read_text())
    del contract["series"]["strategy"]["currency"]
    app.file_uploader(key="returns_0").upload("returns.csv", (directory / "returns.csv").read_bytes())
    app.file_uploader(key="contract_0").upload("contract.json", json.dumps(contract).encode()).run()
    _button(app, "Run audit").click().run()

    assert not app.exception
    assert app.session_state["phase"] == "RESULT"
    assert "UNKNOWN" in app.warning[0].value
    assert "series.strategy.currency" in app.dataframe[0].value.to_string()
    assert "series.strategy.currency" in _displayed_text(app)


@pytest.mark.parametrize("audited", [False, True], ids=["preview", "audit"])
def test_r04_upload_redacts_metadata_in_streamlit(app: AppTest, audited: bool) -> None:
    directory = examples_dir() / "BM-F"
    contract = json.loads((directory / "contract.json").read_text())
    contract["series"]["strategy"]["calendar_id"] = "${HOME}SECRET"
    url = "https://user:pass@example.org/home/guide"
    masked_url = "https://redacted@example.org/home/guide"
    contract["series"]["strategy"]["source_name"] = url
    contract["series"]["benchmark"]["source_name"] = f"see ~/O'Brien (SECRET)/data.csv and {url}"
    app.file_uploader(key="returns_0").upload("returns.csv", (directory / "returns.csv").read_bytes())
    app.file_uploader(key="contract_0").upload("contract.json", json.dumps(contract).encode()).run()
    if audited:
        _button(app, "Run audit").click().run()
        matrix = app.dataframe[0].value
        row = matrix[matrix["field"] == "calendar_id"].iloc[0]
        assert row["strategy_value"] == "[redacted-path]"

    assert not app.exception
    shown = _displayed_text(app)
    assert all(marker not in shown for marker in ("SECRET", "Private", "user:pass"))
    assert any(item.value == "[redacted-path]" for item in app.text)
    assert any(item.value == masked_url for item in app.text)
    assert f"see [redacted-path] {masked_url}" in shown


def test_rr3_02_streamlit_reconstruction_warning_is_value_free(app: AppTest) -> None:
    directory = examples_dir() / "BM-A"
    returns = (directory / "returns.csv").read_bytes()
    returns = returns.replace(b"0.0115", b"0.011500000101", 1)
    app.file_uploader(key="returns_0").upload("returns.csv", returns)
    app.file_uploader(key="contract_0").upload("contract.json", (directory / "contract.json").read_bytes()).run()
    _button(app, "Run audit").click().run()

    assert not app.exception
    assert "INVALID" in app.error[0].value
    assert any(item.value == "Evidence" for item in app.subheader)
    warnings = [item.value for item in app.text if item.value.startswith("• ")]
    for marker in ("2025-01-03", "1.01E-10", "0.011500000101"):
        assert all(marker not in warning for warning in warnings)
    assert "• Reconstruction contradiction detected; see reconstruction evidence." in warnings


def test_r04_streamlit_redacts_warning_and_evidence_text(app: AppTest, monkeypatch) -> None:
    run_audit = io.run_audit_data
    url = "https://example.org/home/guide"
    path_text = rf"see \\server\Private Share\Report.v2 SECRET and {url}"

    def audit_with_text(*inputs):
        result, report, output = run_audit(*inputs)
        result.warnings.append(path_text)
        result.differences[0].required_evidence.append(path_text)
        return result, report, output

    monkeypatch.setattr(io, "run_audit_data", audit_with_text)
    app.selectbox(key="source").select("BM-C").run()
    _button(app, "Run audit").click().run()

    assert not app.exception
    expected = f"see [redacted-path] {url}"
    shown = _displayed_text(app)
    assert all(marker not in shown for marker in ("SECRET", "Private"))
    assert shown.count(expected) == 2
    matrix = app.dataframe[0].value.to_string()
    assert expected in matrix
    assert all(marker not in matrix for marker in ("SECRET", "Private"))
