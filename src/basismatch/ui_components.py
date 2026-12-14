"""Display data, Plotly charts, and Streamlit views for an audit."""

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from itertools import repeat

import plotly.graph_objects as go

from basismatch.decimal_math import quantize_for_report, spread
from basismatch.io import _redact_local_paths, _sanitize_url_field
from basismatch.models import AuditResult, NormalizedRow, SeriesContract, WaterfallStep

_UNKNOWN = "UNKNOWN / NEEDS DATA"
_CARD_FIELDS = {
    "return_basis": "Return basis (dividends)",
    "fee_basis": "Fee basis",
    "currency": "Currency",
    "fx_fixing": "FX fixing",
    "calendar_id": "Calendar",
    "valuation_cutoff": "Valuation cutoff",
    "source_name": "Source",
    "reported_cumulative_method": "Reported compounding",
}
_EVIDENCE_COLUMNS = {
    "date": "Period end",
    "strategy_return": "Strategy period return",
    "benchmark_return": "Benchmark period return",
    "strategy_cumulative": "Strategy cumulative return",
    "benchmark_cumulative": "Benchmark cumulative return",
    "active_spread": "Active spread",
}
_STEP_LABELS = {
    "dividend_basis": "Dividend basis",
    "withholding": "Withholding",
    "fee": "Fee",
    "fx": "FX",
    "compounding": "Compounding",
}


def evidence_rows(
    result: AuditResult, normalized_rows: Sequence[NormalizedRow] | None,
) -> list[dict[str, str]]:
    if result.verdict not in ("RECONCILED", "MATCH_DECLARED"):
        return []
    return [
        {
            "date": row.date.isoformat(),
            **{
                field: quantize_for_report(getattr(row, field))
                for field in _EVIDENCE_COLUMNS if field != "date"
            },
        }
        for row in normalized_rows or ()
    ]


def build_curve_data(
    normalized_rows: Sequence[NormalizedRow] | None,
    raw_s: Sequence[Decimal] | None = None,
    raw_b: Sequence[Decimal] | None = None,
    dates: Sequence[date] | None = None,
    *,
    raw_period_returns: tuple[Sequence[Decimal], Sequence[Decimal]] | None = None,
) -> dict:
    """Prepare Decimal return and rebased values without rounding to floats."""
    rows = normalized_rows or ()
    date_values = dates if dates is not None else [row.date for row in rows]
    data = {"dates": [day.isoformat() for day in date_values], "series": {}}
    if rows:
        if list(date_values) != [row.date for row in rows]:
            raise ValueError("Curve dates must match the normalized dates.")
        for series in ("strategy", "benchmark"):
            data["series"][f"normalized_{series}"] = _curve_series(
                [getattr(row, f"{series}_return") for row in rows],
                [getattr(row, f"{series}_cumulative") for row in rows],
                [row.active_spread for row in rows],
            )
    if raw_s is not None and raw_b is not None:
        if len(raw_s) != len(date_values) or len(raw_b) != len(date_values):
            raise ValueError("Raw curves must have one cumulative value per date.")
        if date_values:
            raw_spreads = [spread(left, right) for left, right in zip(raw_s, raw_b, strict=True)]
            for index, (series, cumulative) in enumerate(
                (("strategy", raw_s), ("benchmark", raw_b))
            ):
                periods = raw_period_returns[index] if raw_period_returns is not None else None
                if periods is not None and len(periods) != len(date_values):
                    raise ValueError("Raw curves must have one period return per date.")
                data["series"][f"raw_{series}"] = _curve_series(periods, cumulative, raw_spreads)
    return data


def _curve_series(
    periods: Sequence[Decimal] | None, cumulative: Sequence[Decimal], spreads: list[Decimal],
) -> dict[str, list | None]:
    return {
        "period_return": list(periods) if periods is not None else None,
        "cumulative": list(cumulative),
        "rebased": [100 * (1 + value) for value in cumulative],
        "spread": spreads,
    }


def curves_figure(data: dict) -> go.Figure | None:
    if not data["series"]:
        return None

    figure = go.Figure()
    for name, series in data["series"].items():
        basis, role = name.split("_")
        periods = series["period_return"]
        if periods is None:
            periods = repeat(None, len(series["cumulative"]))
        hover_values = [
            [f"{period:.4%}" if period is not None else "Unavailable",
             f"{cumulative:.4%}", format_pp(active_spread)]
            for period, cumulative, active_spread in zip(
                periods, series["cumulative"], series["spread"], strict=True
            )
        ]
        figure.add_scatter(
            x=data["dates"], y=[float(value) for value in series["rebased"]],
            name=f"{role.title()} · {basis}",
            mode="lines+markers" if len(data["dates"]) == 1 else "lines",
            line={
                "color": "#2481cb" if role == "strategy" else "#bc6513",
                "dash": "solid" if basis == "normalized" else "dash",
            },
            customdata=hover_values,
            hovertemplate=(
                "%{x|%Y-%m-%d}<br>Period return %{customdata[0]}"
                "<br>Cumulative return %{customdata[1]}<br>Spread %{customdata[2]}"
                "<extra>%{fullData.name}</extra>"
            ),
        )
    figure.add_hline(y=100, line_color="#808080", line_dash="dot")
    figure.update_layout(
        xaxis={"title": "Period end", "type": "date"}, yaxis_title="Indexed value",
        legend={"orientation": "h", "y": 1.02}, margin={"t": 50},
    )
    return figure


def waterfall_figure(
    waterfall_steps: Sequence[WaterfallStep],
    raw_spread: Decimal | None,
    normalized_spread: Decimal | None,
    *,
    raw_spread_comparable: bool = False,
) -> tuple[go.Figure | None, dict]:
    """Plot the audit's frozen attribution steps using unrounded pp values."""
    if not waterfall_steps or normalized_spread is None:
        return None, {}

    baseline = waterfall_steps[0].spread_before
    baseline_label = "Raw spread" if raw_spread == baseline else "Source spread"
    if not raw_spread_comparable:
        baseline_label += " (source-basis diagnostic)"
    labels = [
        baseline_label,
        *(_STEP_LABELS[step.step] for step in waterfall_steps),
        "Normalized spread",
    ]
    values = [baseline, *(step.effect for step in waterfall_steps), normalized_spread]
    pp = [value * 100 for value in values]
    data = {
        "labels": labels,
        "pp": [quantize_for_report(value) for value in pp],
        "display_pp": [f"{value:+.4f}" for value in pp],
    }
    figure = go.Figure(go.Waterfall(
        x=labels,
        y=[float(value) for value in pp],
        measure=["absolute", *(["relative"] * len(waterfall_steps)), "total"],
        text=[f"{value} pp" for value in data["display_pp"]],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>%{text}<extra></extra>",
        increasing={"marker": {"color": "#168366"}},
        decreasing={"marker": {"color": "#c44e52"}},
        totals={"marker": {"color": "#51769b"}},
        connector={"line": {"color": "#808080"}},
    ))
    figure.update_layout(yaxis_title="Spread (pp)", margin={"t": 32, "b": 80})
    return figure, data


def contract_card_data(contract: SeriesContract) -> dict[str, str | None]:
    return {field: getattr(contract, field) for field in _CARD_FIELDS}


def difference_rows(result: AuditResult) -> list[dict[str, str]]:
    # Required evidence describes each dimension. The engine separately names
    # missing components in warnings, including which series is affected.
    missing = set()
    for warning in result.warnings:
        match = re.fullmatch(r"The (?:strategy|benchmark) series is missing (.+)\.", warning)
        if match:
            missing.update(match[1].split(", "))

    rows = []
    for diff in result.differences:
        evidence = ", ".join(_redact_local_paths(item) for item in diff.required_evidence)
        if evidence and (not diff.normalizable or missing.intersection(diff.required_evidence)):
            evidence = f"{_UNKNOWN} · {evidence}"
        sanitize_value = _sanitize_url_field if diff.field == "methodology_url" else _redact_local_paths
        rows.append({
            "field": _redact_local_paths(diff.field),
            "strategy_value": (
                sanitize_value(diff.strategy_value) if diff.strategy_value is not None else _UNKNOWN
            ),
            "benchmark_value": (
                sanitize_value(diff.benchmark_value) if diff.benchmark_value is not None else _UNKNOWN
            ),
            "severity": diff.severity,
            "normalizable": "Yes" if diff.normalizable else "No",
            "required_evidence": evidence or "—",
        })
    return rows


def format_pp(value: Decimal | None) -> str:
    return "—" if value is None else f"{value * 100:+.4f} pp"


def verdict_display(result: AuditResult) -> dict[str, str]:
    raw_spread = result.raw_spread if result.verdict in ("RECONCILED", "MATCH_DECLARED") else None
    raw_spread_label = "Raw spread"
    if raw_spread is not None and not result.raw_spread_comparable:
        raw_spread_label = "Raw spread (source-basis diagnostic — definitions differ, not comparable)"
    return {
        "headline": result.verdict,
        "caption": (
            "MATCH_DECLARED means the declarations agree; it does not verify upstream truth."
            if result.verdict == "MATCH_DECLARED" else ""
        ),
        "evidence_level": result.evidence_level,
        "raw_spread": format_pp(raw_spread),
        "raw_spread_label": raw_spread_label,
        "normalized_spread": format_pp(result.normalized_spread),
    }


def render_contract_cards(strategy: SeriesContract, benchmark: SeriesContract) -> None:
    import streamlit as st

    strategy_data = contract_card_data(strategy)
    benchmark_data = contract_card_data(benchmark)
    for column, name, data in zip(
        st.columns(2), ("Strategy", "Benchmark"), (strategy_data, benchmark_data), strict=True
    ):
        with column.container(border=True):
            st.subheader(name)
            for field, label in _CARD_FIELDS.items():
                label_column, value_column = st.columns(2)
                badge = " :orange[DIFFERS]" if strategy_data[field] != benchmark_data[field] else ""
                label_column.markdown(f"**{label}**{badge}")
                value_column.text(_redact_local_paths(data[field] or "—"))


def render_difference_matrix(result: AuditResult) -> None:
    import streamlit as st

    st.subheader("Difference matrix")
    rows = difference_rows(result)
    if rows:
        st.dataframe(
            rows,
            hide_index=True,
            column_config={
                "field": "Field",
                "strategy_value": "Strategy value",
                "benchmark_value": "Benchmark value",
                "severity": "Severity",
                "normalizable": "Normalizable",
                "required_evidence": "Required evidence",
            },
        )
    elif result.verdict in ("UNKNOWN", "INVALID"):
        st.info("See the evidence section for input diagnostics.")
    else:
        st.info("No contract differences reported.")


def render_verdict(result: AuditResult) -> None:
    import streamlit as st

    display = verdict_display(result)
    if result.verdict == "INVALID":
        banner = st.error
    elif result.verdict in ("UNKNOWN", "MISMATCH_UNRESOLVED"):
        banner = st.warning
    else:
        banner = st.success

    with st.container(border=True):
        banner(f"**{display['headline']}** · Evidence level: `{display['evidence_level']}`")
        raw, normalized = st.columns(2)
        raw.markdown(f"{display['raw_spread_label']} **{display['raw_spread']}**")
        normalized.markdown(f"Normalized spread **{display['normalized_spread']}**")
        if display["caption"]:
            st.caption(display["caption"])


def render_evidence(
    result: AuditResult,
    max_abs_error: str | None,
    normalized_rows: Sequence[NormalizedRow] | None = None,
) -> None:
    import streamlit as st

    first_date = result.first_divergence_date
    st.subheader("Evidence")
    st.table([
        {"Evidence": "First divergence date", "Value": first_date.isoformat() if first_date else "—"},
        {"Evidence": "Maximum absolute reconstruction error", "Value": max_abs_error or "—"},
    ])
    rows = evidence_rows(result, normalized_rows)
    if rows:
        st.dataframe(rows, hide_index=True, column_config=_EVIDENCE_COLUMNS)
    st.markdown("**Warnings**")
    if result.warnings:
        for warning in result.warnings:
            st.text(f"• {_redact_local_paths(warning)}")
    else:
        st.text("None reported.")
    required = sorted({field for diff in result.differences for field in diff.required_evidence})
    st.markdown("**Required evidence**")
    st.text(", ".join(_redact_local_paths(item) for item in required) if required else "None listed.")
