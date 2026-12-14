"""T002 preset tests: BM-A..BM-G load, verdicts, and hand-computed numbers.

Expected numbers are recomputed here with Decimal arithmetic written in the
test (book section 6 formulas), independently of any production math module
(none exists yet in T002). Exact-formula values assert to 1e-10; values the
book states with approx markers assert within 1e-6.
"""

from __future__ import annotations

from decimal import Decimal, getcontext

import pytest

from basismatch.models import date_set_differences
from basismatch.presets import PRESET_IDS, load_all_presets, load_preset

getcontext().prec = 28
D = Decimal
TOL_EXACT = D("1e-10")
TOL_APPROX = D("1e-6")

EXPECTED_VERDICTS = {
    "BM-A": "RECONCILED",
    "BM-B": "RECONCILED",
    "BM-C": "MISMATCH_UNRESOLVED",
    "BM-D": "RECONCILED",
    "BM-E": "MATCH_DECLARED",
    "BM-F": "MATCH_DECLARED",
    "BM-G": "RECONCILED",
}


def cumulative(returns: list[Decimal]) -> Decimal:
    product = D(1)
    for value in returns:
        product *= 1 + value
    return product - 1


def assert_close(actual: Decimal, expected: Decimal, tol: Decimal = TOL_EXACT) -> None:
    assert abs(actual - expected) <= tol, f"{actual} != {expected} (tol {tol})"


def normalized_period(row, target_basis: str, target_fee: str, base_currency: str, series_currency: str) -> Decimal:
    """Test-side reimplementation of book 6.1-6.3 for one period."""
    assert row.price_return is not None
    if target_basis == "price":
        value = row.price_return
    elif target_basis == "gross_total":
        assert row.gross_dividend_yield is not None
        value = row.price_return + row.gross_dividend_yield
    else:
        assert row.gross_dividend_yield is not None
        assert row.withholding_tax_rate is not None
        value = row.price_return + row.gross_dividend_yield * (1 - row.withholding_tax_rate)
    if target_fee == "net":
        assert row.fee_drag is not None
        value -= row.fee_drag
    if series_currency != base_currency:
        assert row.fx_rate_start is not None and row.fx_rate_end is not None
        value = (1 + value) * (row.fx_rate_end / row.fx_rate_start) - 1
    return value


def test_seven_presets_load() -> None:
    presets = load_all_presets()
    assert [p.preset_id for p in presets] == list(PRESET_IDS)
    for preset in presets:
        assert preset.rows, preset.preset_id
        assert preset.expected["preset_id"] == preset.preset_id


def test_expected_verdicts_match_book_table() -> None:
    for preset_id, verdict in EXPECTED_VERDICTS.items():
        preset = load_preset(preset_id)
        assert preset.expected["expected_verdict"] == verdict, preset_id


def test_preset_date_sets_are_equal() -> None:
    for preset in load_all_presets():
        strategy_only, benchmark_only = date_set_differences(preset.rows)
        assert strategy_only == [] and benchmark_only == [], preset.preset_id


def test_unknown_preset_rejected() -> None:
    with pytest.raises(ValueError):
        load_preset("BM-Z")


def test_bm_a_hand_computed_sample_exact() -> None:
    preset = load_preset("BM-A")
    strategy = preset.bundle.strategy_rows
    benchmark = preset.bundle.benchmark_rows
    strategy_cum = cumulative([r.period_return for r in strategy])
    benchmark_cum = cumulative([r.period_return for r in benchmark])
    assert_close(strategy_cum, D(preset.expected["strategy_cumulative"]))
    assert_close(benchmark_cum, D(preset.expected["benchmark_raw_cumulative"]))
    assert_close(strategy_cum - benchmark_cum, D(preset.expected["raw_spread"]))
    target = preset.contract.to_audit_target()
    bench_norm = cumulative(
        [
            normalized_period(r, target.return_basis, target.fee_basis, target.base_currency, "USD")
            for r in benchmark
        ]
    )
    assert_close(bench_norm, D(preset.expected["benchmark_normalized_cumulative"]))
    assert_close(strategy_cum - bench_norm, D(preset.expected["normalized_spread"]))


def test_bm_a_matches_book_rounded_values() -> None:
    preset = load_preset("BM-A")
    ref = preset.expected["book_reference"]
    strategy_cum = cumulative([r.period_return for r in preset.bundle.strategy_rows])
    benchmark_cum = cumulative([r.period_return for r in preset.bundle.benchmark_rows])
    # Book states strategy cumulative with an approx marker (10.2). Compare in
    # return units: 1e-6 of a return equals 1e-4 of a percentage point.
    assert_close(strategy_cum, D(ref["strategy_cumulative_pct_approx"]) / 100, TOL_APPROX)
    assert_close(benchmark_cum, D(ref["benchmark_cumulative_pct"]) / 100, TOL_APPROX)
    assert_close(strategy_cum - benchmark_cum, D(ref["raw_spread_pp"]) / 100, TOL_APPROX)
    bench_norm = cumulative(
        [
            normalized_period(r, "net_total", "net", "USD", "USD")
            for r in preset.bundle.benchmark_rows
        ]
    )
    assert_close(strategy_cum - bench_norm, D(ref["normalized_spread_pp"]) / 100, TOL_APPROX)
    # Direction reversal is the point of the sample: raw positive, normalized negative.
    assert strategy_cum - benchmark_cum > 0
    assert strategy_cum - bench_norm < 0


@pytest.mark.parametrize("preset_id", ["BM-B", "BM-D"])
def test_single_dimension_presets_reconcile(preset_id: str) -> None:
    preset = load_preset(preset_id)
    target = preset.contract.to_audit_target()
    normalized = {}
    for name, rows in (
        ("strategy", preset.bundle.strategy_rows),
        ("benchmark", preset.bundle.benchmark_rows),
    ):
        normalized[name] = cumulative(
            [
                normalized_period(r, target.return_basis, target.fee_basis, target.base_currency, "USD")
                for r in rows
            ]
        )
    assert_close(normalized["strategy"] - normalized["benchmark"], D(preset.expected["normalized_spread"]))


def test_bm_c_missing_fx_is_the_blocker() -> None:
    preset = load_preset("BM-C")
    assert preset.contract.series.benchmark.currency == "EUR"
    assert preset.contract.base_currency == "USD"
    for row in preset.bundle.benchmark_rows:
        assert row.fx_rate_start is None
        assert row.fx_rate_end is None
    assert preset.expected["required_evidence"] == ["fx_rate_start", "fx_rate_end"]


def test_bm_e_arithmetic_report_flagged_by_numbers() -> None:
    preset = load_preset("BM-E")
    benchmark = preset.bundle.benchmark_rows
    arithmetic = sum((r.period_return for r in benchmark), D(0))
    geometric = cumulative([r.period_return for r in benchmark])
    assert arithmetic == D(preset.expected["benchmark_reported_arithmetic_sum"])
    assert_close(geometric, D(preset.expected["benchmark_geometric_cumulative"]))
    assert arithmetic != geometric
    assert preset.contract.series.benchmark.reported_cumulative_method == "arithmetic_sum"
    assert preset.contract.series.strategy.reported_cumulative_method == "geometric"


def test_bm_f_clean_match_numbers() -> None:
    preset = load_preset("BM-F")
    strategy_cum = cumulative([r.period_return for r in preset.bundle.strategy_rows])
    benchmark_cum = cumulative([r.period_return for r in preset.bundle.benchmark_rows])
    assert_close(strategy_cum, D(preset.expected["strategy_cumulative"]))
    assert_close(benchmark_cum, D(preset.expected["benchmark_cumulative"]))
    assert_close(strategy_cum - benchmark_cum, D(preset.expected["spread"]))
    assert preset.expected["expected_evidence_level"] == "declaration_only"


def test_bm_g_combined_normalization_recomputes() -> None:
    preset = load_preset("BM-G")
    target = preset.contract.to_audit_target()
    strategy_norm = cumulative(
        [
            normalized_period(
                r, target.return_basis, target.fee_basis, target.base_currency, "EUR"
            )
            for r in preset.bundle.strategy_rows
        ]
    )
    benchmark_norm = cumulative(
        [
            normalized_period(
                r, target.return_basis, target.fee_basis, target.base_currency, "USD"
            )
            for r in preset.bundle.benchmark_rows
        ]
    )
    assert_close(strategy_norm, D(preset.expected["strategy_normalized_cumulative"]))
    assert_close(benchmark_norm, D(preset.expected["benchmark_normalized_cumulative"]))
    assert_close(strategy_norm - benchmark_norm, D(preset.expected["normalized_spread"]))


def test_source_period_returns_rebuild_from_components() -> None:
    """For presets with full components, source period_return must equal the
    component rebuild under the series' own declared basis (book 6.1-6.2)."""
    for preset_id in ("BM-A", "BM-B", "BM-C", "BM-D", "BM-E", "BM-G"):
        preset = load_preset(preset_id)
        for series_id, rows in (
            ("strategy", preset.bundle.strategy_rows),
            ("benchmark", preset.bundle.benchmark_rows),
        ):
            contract = getattr(preset.contract.series, series_id)
            for row in rows:
                rebuilt = normalized_period(
                    row,
                    contract.return_basis,
                    contract.fee_basis,
                    contract.currency,  # source is local-currency denominated
                    contract.currency,
                )
                assert_close(rebuilt, row.period_return), (preset_id, series_id, row.date)
