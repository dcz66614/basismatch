# Review Pack 10

## `tests/e2e/test_app_flow.py`
```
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
```


## `tests/e2e/test_charts.py`
```
"""Check chart and evidence values against the synthetic audits."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from basismatch import io
from basismatch.audit import normalize_pair
from basismatch.decimal_math import cumulative_series
from basismatch.presets import examples_dir
from basismatch.ui_components import (
    build_curve_data,
    curves_figure,
    evidence_rows,
    waterfall_figure,
)

_SOURCE = Path(__file__).resolve().parents[2] / "src" / "basismatch"
_TOL = Decimal("1e-10")


def _audit(preset: str):
    directory = examples_dir() / preset
    inputs = [(directory / filename).read_text() for filename in ("returns.csv", "contract.json")]
    result, report, normalized_csv = io.run_audit(*inputs)
    return io.load_bundle(*inputs), result, report, normalized_csv


def _run_app(preset: str) -> AppTest:
    app = AppTest.from_file(str(_SOURCE / "app.py"), default_timeout=60).run()
    app.selectbox(key="source").select(preset).run()
    next(button for button in app.button if button.label == "Run audit").click().run()
    assert not app.exception
    return app


def test_raw_cumulatives_do_not_supply_period_returns() -> None:
    cumulatives = [Decimal("0.1"), Decimal("0.21")]
    data = build_curve_data(
        None, cumulatives, cumulatives, [date(2025, 1, 3), date(2025, 1, 6)],
    )
    for series in data["series"].values():
        assert series["period_return"] is None
    figure = curves_figure(data)
    assert len(figure.data) == 2
    assert [row[0] for row in figure.data[0].customdata] == ["Unavailable", "Unavailable"]


def test_bm_a_curves_and_evidence() -> None:
    bundle, result, _, _ = _audit("BM-A")
    rows = normalize_pair(bundle)
    raw_s, raw_b = (
        cumulative_series(row.period_return for row in series_rows)
        for series_rows in (bundle.strategy_rows, bundle.benchmark_rows)
    )
    data = build_curve_data(rows, raw_s, raw_b)
    assert data["series"]["normalized_strategy"]["rebased"][-1] == Decimal("102.4060048375")
    assert data["series"]["normalized_benchmark"]["rebased"][-1] == Decimal("102.5585088")
    figure = curves_figure(data)
    assert [trace.name for trace in figure.data] == [
        "Strategy · normalized", "Benchmark · normalized", "Strategy · raw", "Benchmark · raw",
    ]
    assert figure.data[0].customdata[0] == ["1.1500%", "1.1500%", "-0.0500 pp"]
    assert figure.data[0].x[0] == rows[0].date.isoformat()
    evidence = evidence_rows(result, rows)
    assert len(evidence) == 3
    assert evidence[0]["active_spread"] == "-0.0005"
    assert all(isinstance(value, str) for row in evidence for value in row.values())


def test_bm_a_waterfall_closes_in_exact_and_display_values() -> None:
    _, result, _, _ = _audit("BM-A")
    figure, data = waterfall_figure(
        result.waterfall, result.raw_spread, result.normalized_spread,
        raw_spread_comparable=result.raw_spread_comparable,
    )
    assert data["labels"] == [
        "Raw spread (source-basis diagnostic)", "Dividend basis", "Withholding", "Fee", "FX",
        "Compounding",
        "Normalized spread",
    ]
    assert data["display_pp"][0] == "+0.4566"
    assert data["display_pp"][1] == "-0.6091"
    assert data["display_pp"][-1] == "-0.1525"
    for key, tolerance in (("pp", _TOL), ("display_pp", Decimal("1e-6"))):
        values = list(map(Decimal, data[key]))
        assert abs(sum(values[:-1]) - values[-1]) <= tolerance
    trace, = figure.data
    assert trace.type == "waterfall"
    assert len(trace.x) == len(trace.y) == 7
    assert trace.measure == ("absolute", "relative", "relative", "relative", "relative",
                             "relative", "total")
    assert trace.y == pytest.approx([float(value) for value in data["pp"]], abs=1e-9)
    assert trace.text == tuple(f"{value} pp" for value in data["display_pp"])


def test_bm_c_has_empty_states_and_no_charts() -> None:
    _, result, _, normalized_csv = _audit("BM-C")
    assert result.raw_spread is None
    assert normalized_csv is None
    assert curves_figure(build_curve_data(None)) is None
    figure, _ = waterfall_figure(
        result.waterfall, result.raw_spread, result.normalized_spread,
        raw_spread_comparable=result.raw_spread_comparable,
    )
    assert figure is None
    assert evidence_rows(result, None) == []
    app = _run_app("BM-C")
    assert not app.get("plotly_chart")
    assert any("Normalized curves are unavailable" in item.value for item in app.info)
    assert any("Waterfall attribution is unavailable" in item.value for item in app.info)


def test_bm_g_chart_matches_json_report() -> None:
    bundle, result, report, _ = _audit("BM-G")
    data = build_curve_data(normalize_pair(bundle))
    spread = data["series"]["normalized_strategy"]["spread"][-1]
    assert abs(spread - Decimal(report["cumulative"]["normalized_spread"])) <= _TOL
    _, waterfall = waterfall_figure(
        result.waterfall, result.raw_spread, result.normalized_spread,
        raw_spread_comparable=result.raw_spread_comparable,
    )
    fx_pp = Decimal(waterfall["pp"][waterfall["labels"].index("FX")])
    assert fx_pp != 0
    fx_step = next(step for step in report["waterfall"]["steps"] if step["step"] == "fx")
    assert fx_pp / 100 == Decimal(fx_step["effect"])
    assert abs(Decimal(waterfall["pp"][-1]) / 100 - spread) <= _TOL
    assert abs(sum(map(Decimal, waterfall["pp"][:-1])) - Decimal(waterfall["pp"][-1])) <= _TOL
    app = _run_app("BM-G")
    curves, attribution = app.get("plotly_chart")
    assert [trace["name"] for trace in json.loads(curves.proto.spec)["data"]] == [
        "Strategy · normalized", "Benchmark · normalized",
    ]
    assert (
        json.loads(attribution.proto.spec)["data"][0]["x"][0]
        == "Source spread (source-basis diagnostic)"
    )
    assert any(
        item.value == "Attribution effects depend on the frozen step order "
        "(dividend basis → withholding → fee → FX → compounding); effects are not order-independent."
        for item in app.caption
    )


def test_bm_a_app_renders_charts_divergence_and_sortable_evidence() -> None:
    app = _run_app("BM-A")
    assert len(app.get("plotly_chart")) == 2
    assert any("First divergence date · 2025-01-03" == item.value for item in app.caption)
    assert any(
        item.value == "Raw curves use each source's declared return definition "
        "(source-basis diagnostic); the definitions differ."
        for item in app.caption
    )
    assert list(app.dataframe[-1].value["active_spread"])[0] == "-0.0005"


def test_ui_source_avoids_upstream_truth_claim() -> None:
    for filename in ("app.py", "ui_components.py"):
        assert "verified true" not in (_SOURCE / filename).read_text().lower()
```


## `tests/fixtures/iso4217_list_one_2026-01-01.txt`
```
# ISO 4217 List One alphabetic codes (178), pinned reference.
# Source: SIX Group ISO 4217 List One (current currencies and funds,
# Table A.1), including amendments through Amendment 180
# (effective 2026-01-01).
# Amendment facts: ANG moved to List Three by Amendment 176
# (withdrawn 2025-03-31, replaced by XCG); XAD (Arab Accounting
# Dinar, numeric 396, Arab Monetary Fund) added by Amendment 179;
# BGN moved to List Three by Amendment 180 (withdrawn 2026-01-01,
# Bulgaria euro adoption). CUC (Cuban convertible peso) is likewise
# a List Three historic code (withdrawn 2021-06) and is excluded.
# Verification (2026-12-13): codes cross-checked for exact set
# equality against the SIX List One XML
# (https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml,
# accessed 2026-12-13) and SIX List Three XML (same host,
# lists/list-three.xml, accessed 2026-12-13; ANG 2025-03,
# BGN 2026-01, CUC 2021-06), and against two SIX-based references:
# Wikipedia ISO 4217 active codes as of 2026-01-01
# (https://en.wikipedia.org/wiki/ISO_4217) and iban.com currency
# codes following the SIX list published 2026-09-17
# (https://www.iban.com/currency-codes). All sources agree on the
# 178-code set below. One code per line, sorted; lines starting
# with # are comments.
AED
AFN
ALL
AMD
AOA
ARS
AUD
AWG
AZN
BAM
BBD
BDT
BHD
BIF
BMD
BND
BOB
BOV
BRL
BSD
BTN
BWP
BYN
BZD
CAD
CDF
CHE
CHF
CHW
CLF
CLP
CNY
COP
COU
CRC
CUP
CVE
CZK
DJF
DKK
DOP
DZD
EGP
ERN
ETB
EUR
FJD
FKP
GBP
GEL
GHS
GIP
GMD
GNF
GTQ
GYD
HKD
HNL
HTG
HUF
IDR
ILS
INR
IQD
IRR
ISK
JMD
JOD
JPY
KES
KGS
KHR
KMF
KPW
KRW
KWD
KYD
KZT
LAK
LBP
LKR
LRD
LSL
LYD
MAD
MDL
MGA
MKD
MMK
MNT
MOP
MRU
MUR
MVR
MWK
MXN
MXV
MYR
MZN
NAD
NGN
NIO
NOK
NPR
NZD
OMR
PAB
PEN
PGK
PHP
PKR
PLN
PYG
QAR
RON
RSD
RUB
RWF
SAR
SBD
SCR
SDG
SEK
SGD
SHP
SLE
SOS
SRD
SSP
STN
SVC
SYP
SZL
THB
TJS
TMT
TND
TOP
TRY
TTD
TWD
TZS
UAH
UGX
USD
USN
UYI
UYU
UYW
UZS
VED
VES
VND
VUV
WST
XAD
XAF
XAG
XAU
XBA
XBB
XBC
XBD
XCD
XCG
XDR
XOF
XPD
XPF
XPT
XSU
XTS
XUA
XXX
YER
ZAR
ZMW
ZWG
```


## `tests/integration/.gitkeep`
```
```


## `tests/integration/test_e2e_flow.py`
```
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
```
