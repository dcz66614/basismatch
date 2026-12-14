"""Local Streamlit entry point for BasisMatch."""

from typing import NamedTuple

import streamlit as st

from basismatch import io
from basismatch.decimal_math import cumulative_series
from basismatch.models import AuditBundle, AuditResult, AuditTarget, ContractFile, NormalizedRow
from basismatch.presets import PRESET_IDS, examples_dir
from basismatch.ui_components import (
    build_curve_data,
    curves_figure,
    render_contract_cards,
    render_difference_matrix,
    render_evidence,
    render_verdict,
    waterfall_figure,
)

_TITLE = "BasisMatch — Return-Definition Contract Auditor"
_STALE_MESSAGE = "Inputs changed — results are stale. Run audit again."
_UPLOAD_OPTION = "Upload files"
_ORDER_CAPTION = (
    "Attribution effects depend on the frozen step order "
    "(dividend basis → withholding → fee → FX → compounding); effects are not order-independent."
)


class AuditSnapshot(NamedTuple):
    result: AuditResult
    report: dict
    contract: ContractFile | None
    normalized_rows: list[NormalizedRow] | None
    curve_data: dict


class PreparedExports(NamedTuple):
    report_json: str
    normalized_csv: str | None


def _reset() -> None:
    state = st.session_state
    state.upload_generation = state.get("upload_generation", 0) + 1
    state.source = _UPLOAD_OPTION
    for key in ("input_key", "inputs", "bundle", "audit", "prepared_exports", "error", "stale", "phase"):
        state.pop(key, None)


def _load_inputs(preset_id: str | None, uploads: tuple[bytes | None, bytes | None]) -> None:
    """Validate changed inputs and retain the last audit as a snapshot."""
    state = st.session_state
    input_key = preset_id, uploads
    if input_key == state.get("input_key"):
        return

    state.pop("prepared_exports", None)
    state.update(
        input_key=input_key, inputs=None, bundle=None, stale=state.get("audit") is not None,
        phase="EMPTY", error=None,
    )
    try:
        if preset_id is not None:
            directory = examples_dir() / preset_id
            returns_bytes = (directory / "returns.csv").read_bytes()
            contract_bytes = (directory / "contract.json").read_bytes()
        else:
            returns_bytes, contract_bytes = uploads
        if returns_bytes is None or contract_bytes is None:
            return

        inputs = tuple(contents.decode("utf-8", errors="surrogateescape")
                       for contents in (returns_bytes, contract_bytes))
        try:
            state.bundle = io.load_bundle(*inputs)
        except ValueError:
            # The audit turns input diagnostics into a downloadable report.
            pass
        state.inputs = inputs
        state.phase = "READY"
    except Exception:
        state.update(phase="ERROR", error="BasisMatch could not load the selected inputs.")


def _curve_data_for_audit(
    bundle: AuditBundle | None, normalized_rows: list[NormalizedRow], *, show_raw: bool,
) -> dict:
    if bundle is None or not show_raw:
        return build_curve_data(normalized_rows)
    strategy, benchmark = bundle.series_inputs()
    strategy_returns = [row.period_return for row in strategy.rows]
    benchmark_returns = [row.period_return for row in benchmark.rows]
    return build_curve_data(
        normalized_rows,
        cumulative_series(strategy_returns),
        cumulative_series(benchmark_returns),
        [row.date for row in strategy.rows],
        raw_period_returns=(strategy_returns, benchmark_returns),
    )


def _run_audit() -> None:
    state = st.session_state
    state.phase = "AUDITING"
    try:
        with st.spinner("Auditing locally…"):
            result, report, normalized_rows = io.run_audit_data(*state.inputs)
            curve_data = _curve_data_for_audit(
                state.bundle, normalized_rows or [],
                show_raw=report["cumulative"]["raw_spread"] is not None,
            )
    except Exception:
        state.update(
            phase="ERROR",
            error="The local audit could not finish. Check the inputs and run it again.",
        )
        return

    contract = state.bundle.contract if state.bundle is not None else None
    state.audit = AuditSnapshot(result, report, contract, normalized_rows, curve_data)
    state.pop("prepared_exports", None)
    state.update(phase="RESULT", stale=False, error=None)


def _render_sidebar() -> None:
    state = st.session_state
    with st.sidebar:
        st.header("Import")
        source = st.selectbox(
            "Input source / synthetic preset", (_UPLOAD_OPTION, *PRESET_IDS), key="source",
        )
        using_preset = source != _UPLOAD_OPTION
        generation = state.get("upload_generation", 0)
        returns_file = st.file_uploader(
            "returns.csv", type="csv", key=f"returns_{generation}",
            max_upload_size=5, disabled=using_preset,
        )
        contract_file = st.file_uploader(
            "contract.json", type="json", key=f"contract_{generation}",
            max_upload_size=5, disabled=using_preset,
        )
        uploads = (
            returns_file.getvalue() if returns_file is not None and not using_preset else None,
            contract_file.getvalue() if contract_file is not None and not using_preset else None,
        )
        _load_inputs(source if using_preset else None, uploads)

        if st.button("Run audit", type="primary", disabled=state.inputs is None):
            _run_audit()
        st.button("Reset", on_click=_reset)

        st.subheader("Templates")
        directory = examples_dir() / "templates"
        for filename, mime in (
            ("returns_template.csv", "text/csv"),
            ("contract_template.json", "application/json"),
        ):
            st.download_button(
                f"Download {filename}", (directory / filename).read_bytes(),
                file_name=filename, mime=mime, on_click="ignore",
            )


def _target_summary(target: AuditTarget) -> str:
    return (
        f"Base currency {target.base_currency} · Return basis {target.return_basis} · "
        f"Fee basis {target.fee_basis} · Compounding {target.compounding}"
    )


def _render_charts(audit: AuditSnapshot) -> None:
    result = audit.result
    st.subheader("Return curves")
    if not audit.normalized_rows:
        st.info("Normalized curves are unavailable for this audit. See Evidence for details.")
    curves = curves_figure(audit.curve_data)
    if curves is not None:
        st.caption("The return paths share a starting index of 100 for comparison.")
        if "raw_strategy" in audit.curve_data["series"] and not result.raw_spread_comparable:
            st.caption(
                "Raw curves use each source's declared return definition "
                "(source-basis diagnostic); the definitions differ."
            )
        if result.first_divergence_date is not None:
            marker = result.first_divergence_date.isoformat()
            curves.add_vline(x=marker, line_color="#808080", line_dash="dot")
            st.caption(f"First divergence date · {marker}")
        st.plotly_chart(curves, config={"displaylogo": False})

    st.subheader("Spread attribution")
    waterfall, _ = waterfall_figure(
        result.waterfall, result.raw_spread, result.normalized_spread,
        raw_spread_comparable=result.raw_spread_comparable,
    )
    if waterfall is None:
        st.info("Waterfall attribution is unavailable for this audit.")
        return
    st.plotly_chart(waterfall, config={"displaylogo": False})
    st.caption(_ORDER_CAPTION)
    if result.raw_spread is None:
        st.caption("Source spread is the attribution starting value in the source currencies.")
    elif result.raw_spread != result.waterfall[0].spread_before:
        st.caption("Source spread uses each source’s declared compounding convention.")


def _render_audit() -> None:
    state = st.session_state
    audit = state.audit
    result, report, contract = audit.result, audit.report, audit.contract
    if contract is not None:
        if state.stale:
            st.caption(f"Target for stale results · {_target_summary(contract.to_audit_target())}")
        render_contract_cards(contract.series.strategy, contract.series.benchmark)
    render_difference_matrix(result)
    render_verdict(result)
    _render_charts(audit)
    render_evidence(result, report["reconciliation"]["max_abs_error"], audit.normalized_rows or [])

    st.subheader("Downloads")
    if st.button("Prepare export files", disabled=state.stale) and not state.stale:
        rows = audit.normalized_rows
        state.prepared_exports = PreparedExports(
            io.report_to_json(report),
            io.normalized_to_csv_text(rows) if rows is not None else None,
        )
    prepared = state.get("prepared_exports")
    if prepared is not None and not state.stale:
        st.download_button(
            "Download audit_report.json", prepared.report_json, file_name="audit_report.json",
            mime="application/json", on_click="ignore",
        )
        st.download_button(
            "Download normalized_returns.csv", prepared.normalized_csv or "",
            file_name="normalized_returns.csv", mime="text/csv", on_click="ignore",
            disabled=prepared.normalized_csv is None,
        )
    if state.stale:
        st.caption("Run the audit again to enable downloads for the current inputs.")
    elif audit.normalized_rows is None:
        st.caption("Normalized returns are unavailable for this audit.")


def main() -> None:
    st.set_page_config(page_title=_TITLE, layout="wide")
    st.title(_TITLE)
    _render_sidebar()
    state = st.session_state

    audit = state.get("audit")
    status = audit.result.verdict if audit else "NO AUDIT YET"
    if state.stale:
        status = f"{status} (STALE)"
    st.markdown(f"**LOCAL / NO TELEMETRY** · **{status}**")
    if state.bundle is not None:
        st.caption(f"Current target · {_target_summary(state.bundle.contract.to_audit_target())}")
    else:
        st.caption("Current target · —")

    if state.stale:
        st.warning(_STALE_MESSAGE)
    if state.phase == "ERROR" and state.error:
        st.error(state.error)

    if audit:
        _render_audit()
    elif state.phase == "READY" and state.bundle is not None:
        series = state.bundle.contract.series
        render_contract_cards(series.strategy, series.benchmark)
    elif state.phase == "EMPTY":
        st.info("Upload returns.csv and contract.json or select a synthetic preset to start.")


if __name__ == "__main__":
    main()
