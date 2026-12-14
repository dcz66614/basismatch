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
