# Review Pack 23

## `tests/unit/test_fix_r3_01_structural_validation.py`
```
"""FIX-R3-01: the four core helpers must enforce book §5.4 structure.

GPT final review R3, blocker P1-R3-01: ``normalize_series``,
``normalize_pair``, ``pair_normalized`` and ``build_waterfall`` revalidated
their model objects but skipped the §5.4 business-structure rules (dates
unique and strictly increasing, identical date sets across the pair, no
empty series, one series identity per series). Object revalidation is not
structure validation. GPT's reproductions:

- A reversed dates: ``normalize_series`` and ``pair_normalized`` returned
  reversed output silently.
- B duplicate dates: ``audit_bundle`` correctly returned INVALID, but
  ``normalize_series``, ``pair_normalized`` and ``normalize_pair`` accepted.
- C differing date sets: ``build_waterfall`` returned a five-step waterfall.
- D empty sequences: ``normalize_series([])`` returned ``[]``,
  ``normalize_pair`` returned ``[]`` and ``build_waterfall`` returned five
  zero-effect steps.
- E mixed series_id: ``normalize_series`` accepted six mixed rows as one
  series (the grouped date check in ``check_date_uniqueness_and_order``
  cannot see the mix, so single identity is checked explicitly).

Each public entry now validates its own input contract and raises
``ValueError`` (``InvalidInputError`` where the validation layer raises it)
before any arithmetic. ``pair_normalized`` additionally checks that each
cumulative return is the geometric compounding of its period returns: the
only production producer (``normalized_rows_from_stages``) computes
cumulatives with ``cumulative_series`` in the same Decimal context, and
every test construction is exactly consistent, so the check rejects only
hand-built rows whose cumulatives contradict their period returns.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from basismatch.attribution import build_waterfall
from basismatch.audit import audit_bundle, normalize_pair, normalize_series
from basismatch.decimal_math import cumulative_series, pair_normalized
from basismatch.models import (
    AuditBundle,
    AuditTarget,
    ContractFile,
    NormalizedSeriesRow,
    ReturnRow,
    SeriesContract,
    SeriesInput,
    SeriesMap,
    TargetSpec,
)

_DATES = [date(2025, 1, 3), date(2025, 1, 6), date(2025, 1, 7)]
_RETURNS = [Decimal("0.01"), Decimal("-0.02"), Decimal("0.03")]


def _contract(**overrides: object) -> SeriesContract:
    fields: dict[str, object] = {
        "return_basis": "gross_total",
        "fee_basis": "gross",
        "currency": "USD",
        "calendar_id": "XNYS",
        "valuation_cutoff": "16:00",
        "source_name": "fix-r3-01 tests",
    }
    fields.update(overrides)
    return SeriesContract(**fields)


def _target() -> AuditTarget:
    return AuditTarget(base_currency="USD", return_basis="gross_total", fee_basis="gross")


def _rows(series_id: str, dates: list[date]) -> list[ReturnRow]:
    return [
        ReturnRow(date=day, series_id=series_id, period_return=_RETURNS[index % len(_RETURNS)])
        for index, day in enumerate(dates)
    ]


def _series(series_id: str, dates: list[date]) -> SeriesInput:
    return SeriesInput(contract=_contract(), rows=_rows(series_id, dates))


def _bundle(strategy_rows: list[ReturnRow], benchmark_rows: list[ReturnRow]) -> AuditBundle:
    return AuditBundle(
        contract=ContractFile(
            schema_version="basismatch.contract/1",
            frequency="daily",
            date_semantics="period_end",
            calendar_policy="exact",
            base_currency="USD",
            target=TargetSpec(return_basis="gross_total", fee_basis="gross"),
            series=SeriesMap(strategy=_contract(), benchmark=_contract()),
        ),
        returns=[*strategy_rows, *benchmark_rows],
    )


def _normalized(dates: list[date], returns: list[Decimal]) -> list[NormalizedSeriesRow]:
    return [
        NormalizedSeriesRow(date=day, period_return=period, cumulative_return=cumulative)
        for day, period, cumulative in zip(dates, returns, cumulative_series(returns), strict=True)
    ]


# --- A: reversed dates -------------------------------------------------------


def test_normalize_series_rejects_reversed_dates() -> None:
    with pytest.raises(ValueError, match="strictly increasing"):
        normalize_series(_rows("strategy", list(reversed(_DATES))), _contract(), _target(), "USD")


def test_pair_normalized_rejects_reversed_dates() -> None:
    reversed_dates = list(reversed(_DATES))
    with pytest.raises(ValueError, match="strictly increasing"):
        pair_normalized(
            _normalized(reversed_dates, _RETURNS), _normalized(reversed_dates, _RETURNS)
        )


def test_pair_normalized_rejects_one_side_reversed() -> None:
    with pytest.raises(ValueError):
        pair_normalized(
            _normalized(list(reversed(_DATES)), _RETURNS), _normalized(_DATES, _RETURNS)
        )


def test_normalize_pair_rejects_reversed_dates() -> None:
    bundle = _bundle(_rows("strategy", list(reversed(_DATES))), _rows("benchmark", _DATES))
    with pytest.raises(ValueError, match="strictly increasing"):
        normalize_pair(bundle)


def test_build_waterfall_rejects_reversed_dates() -> None:
    with pytest.raises(ValueError, match="strictly increasing"):
        build_waterfall(
            _series("strategy", list(reversed(_DATES))), _series("benchmark", _DATES), _target()
        )


# --- B: duplicate dates ------------------------------------------------------


def test_normalize_series_rejects_duplicate_dates() -> None:
    dates = [_DATES[0], _DATES[0], _DATES[1]]
    with pytest.raises(ValueError, match="Duplicate date"):
        normalize_series(_rows("strategy", dates), _contract(), _target(), "USD")


def test_pair_normalized_rejects_duplicate_dates() -> None:
    dates = [_DATES[0], _DATES[0], _DATES[1]]
    with pytest.raises(ValueError, match="Duplicate date"):
        pair_normalized(_normalized(dates, _RETURNS), _normalized(dates, _RETURNS))


def test_normalize_pair_rejects_duplicate_dates() -> None:
    dates = [_DATES[0], _DATES[0], _DATES[1]]
    bundle = _bundle(_rows("strategy", dates), _rows("benchmark", _DATES))
    with pytest.raises(ValueError, match="Duplicate date"):
        normalize_pair(bundle)


def test_build_waterfall_rejects_duplicate_dates() -> None:
    dates = [_DATES[0], _DATES[0], _DATES[1]]
    with pytest.raises(ValueError, match="Duplicate date"):
        build_waterfall(_series("strategy", dates), _series("benchmark", _DATES), _target())


def test_audit_bundle_duplicate_dates_stay_invalid() -> None:
    # Control: audit_bundle already rejected duplicates before FIX-R3-01.
    dates = [_DATES[0], _DATES[0], _DATES[1]]
    bundle = _bundle(_rows("strategy", dates), _rows("benchmark", _DATES))
    assert audit_bundle(bundle).verdict == "INVALID"


# --- C: differing date sets --------------------------------------------------


def test_build_waterfall_rejects_different_date_sets() -> None:
    benchmark_dates = [_DATES[0], _DATES[1], date(2025, 1, 8)]
    with pytest.raises(ValueError, match="date sets differ"):
        build_waterfall(
            _series("strategy", _DATES), _series("benchmark", benchmark_dates), _target()
        )


def test_normalize_pair_rejects_different_date_sets() -> None:
    benchmark_dates = [_DATES[0], _DATES[1], date(2025, 1, 8)]
    bundle = _bundle(_rows("strategy", _DATES), _rows("benchmark", benchmark_dates))
    with pytest.raises(ValueError, match="date mismatch"):
        normalize_pair(bundle)


# --- D: empty sequences ------------------------------------------------------


def test_normalize_series_rejects_empty() -> None:
    with pytest.raises(ValueError, match="empty"):
        normalize_series([], _contract(), _target(), "USD")


def test_normalize_pair_rejects_empty_bundle() -> None:
    with pytest.raises(ValueError, match="empty"):
        normalize_pair(_bundle([], []))


def test_pair_normalized_rejects_empty_inputs() -> None:
    with pytest.raises(ValueError, match="empty"):
        pair_normalized([], [])


@pytest.mark.parametrize("empty_side", ["strategy", "benchmark", "both"])
def test_build_waterfall_rejects_empty_series(empty_side: str) -> None:
    strategy = _series("strategy", [] if empty_side in ("strategy", "both") else _DATES)
    benchmark = _series("benchmark", [] if empty_side in ("benchmark", "both") else _DATES)
    with pytest.raises(ValueError, match="empty"):
        build_waterfall(strategy, benchmark, _target())


# --- E: mixed series_id and wrong identity -----------------------------------


def test_normalize_series_rejects_mixed_series_id() -> None:
    # Interleaved so the per-series grouped date check alone would pass.
    rows = [
        row
        for day in _DATES
        for row in (_rows("strategy", [day])[0], _rows("benchmark", [day])[0])
    ]
    assert len(rows) == 6
    with pytest.raises(ValueError, match="mixes"):
        normalize_series(rows, _contract(), _target(), "USD")


def test_build_waterfall_rejects_wrong_series_identity() -> None:
    with pytest.raises(ValueError, match="only strategy rows"):
        build_waterfall(_series("benchmark", _DATES), _series("benchmark", _DATES), _target())


# --- row limit and error precedence ------------------------------------------


def test_normalize_series_rejects_over_row_limit() -> None:
    start = date(2000, 1, 1)
    dates = [start + timedelta(days=offset) for offset in range(20_001)]
    with pytest.raises(ValueError, match="20,000-row limit"):
        normalize_series(_rows("strategy", dates), _contract(), _target(), "USD")


def test_normalize_pair_structure_error_precedes_missing_evidence() -> None:
    # Duplicate dates plus a non-base currency without fx_fixing: the
    # structural error must surface before any missing-evidence complaint.
    dates = [_DATES[0], _DATES[0], _DATES[1]]
    bundle = _bundle(_rows("strategy", dates), _rows("benchmark", _DATES))
    bundle.contract.series.strategy = _contract(currency="EUR")
    with pytest.raises(ValueError, match="Duplicate date"):
        normalize_pair(bundle)


# --- pair_normalized cumulative consistency ----------------------------------


def test_pair_normalized_rejects_inconsistent_cumulative() -> None:
    strategy = _normalized(_DATES, _RETURNS)
    strategy[1] = NormalizedSeriesRow(
        date=_DATES[1], period_return=_RETURNS[1], cumulative_return=Decimal("0.5")
    )
    with pytest.raises(ValueError, match="inconsistent"):
        pair_normalized(strategy, _normalized(_DATES, _RETURNS))


# --- valid inputs still work -------------------------------------------------


def test_normalize_series_accepts_valid_series() -> None:
    normalized = normalize_series(_rows("strategy", _DATES), _contract(), _target(), "USD")
    assert [row.date for row in normalized] == _DATES
    assert [row.cumulative_return for row in normalized] == cumulative_series(_RETURNS)


def test_normalize_series_accepts_benchmark_side_rows() -> None:
    # The single-series entry takes either side; identity only has to be single.
    normalized = normalize_series(_rows("benchmark", _DATES), _contract(), _target(), "USD")
    assert [row.date for row in normalized] == _DATES


def test_normalize_pair_accepts_valid_bundle() -> None:
    rows = normalize_pair(_bundle(_rows("strategy", _DATES), _rows("benchmark", _DATES)))
    assert [row.date for row in rows] == _DATES
    assert rows[-1].active_spread == 0


def test_pair_normalized_accepts_valid_rows() -> None:
    paired = pair_normalized(_normalized(_DATES, _RETURNS), _normalized(_DATES, _RETURNS))
    assert [row.date for row in paired] == _DATES
    assert all(row.active_spread == 0 for row in paired)


def test_build_waterfall_accepts_valid_series() -> None:
    steps = build_waterfall(_series("strategy", _DATES), _series("benchmark", _DATES), _target())
    assert [step.step for step in steps] == [
        "dividend_basis",
        "withholding",
        "fee",
        "fx",
        "compounding",
    ]
    assert all(step.effect == 0 for step in steps)
```


## `tests/unit/test_fx.py`
```
"""Verify fixed base-per-local FX normalization from book §6.3."""

from decimal import Decimal, localcontext
from pathlib import Path

import pytest

from basismatch import fx
from basismatch.decimal_math import geometric_cumulative
from basismatch.dividends import MissingEvidenceError
from basismatch.fx import convert_to_base, fx_ratio, fx_required, normalize_fx
from basismatch.models import ReturnRow
from basismatch.presets import load_preset


def test_bm_g_first_strategy_period() -> None:
    row = load_preset("BM-G").bundle.strategy_rows[0]
    assert row.period_return == Decimal("0.01145")
    assert row.fx_rate_start == Decimal("1.08")
    assert row.fx_rate_end == Decimal("1.09")

    # Book §6.3 applies the end/start quote ratio to the local growth factor.
    expected = Decimal("1.01145") * Decimal("1.09") / Decimal("1.08") - 1
    with localcontext() as context:
        context.prec = 2
        actual = convert_to_base(row.period_return, row)
    assert abs(actual - expected) <= Decimal("1e-10")
    assert str(actual) == str(expected) == "0.020815277777777777777777778"


@pytest.mark.parametrize(("end", "expected"), [("1.1", "0.1"), ("0.9", "-0.1")])
def test_base_per_local_quote_direction(end: str, expected: str) -> None:
    # Book §6.3 makes a rising quote increase the return in base currency.
    row = ReturnRow(
        date="2025-01-03",
        series_id="strategy",
        period_return=Decimal(0),
        fx_rate_start=Decimal(1),
        fx_rate_end=Decimal(end),
    )
    assert fx_ratio(row) == Decimal(end)
    assert convert_to_base(row.period_return, row) == Decimal(expected)


def test_swapped_quotes_are_applied_as_given() -> None:
    row = load_preset("BM-G").bundle.strategy_rows[0]
    swapped = row.model_copy(
        update={"fx_rate_start": row.fx_rate_end, "fx_rate_end": row.fx_rate_start}
    )

    # Book §6.3 fixes the direction even when supplied quotes are reversed.
    expected = (1 + row.period_return) * (Decimal("1.08") / Decimal("1.09")) - 1
    actual = convert_to_base(swapped.period_return, swapped)
    assert actual == expected
    assert actual < row.period_return < convert_to_base(row.period_return, row)


@pytest.mark.parametrize("field", ["fx_rate_start", "fx_rate_end"])
def test_missing_quote_identifies_required_field(field: str) -> None:
    row = load_preset("BM-G").bundle.strategy_rows[0].model_copy(update={field: None})
    with pytest.raises(MissingEvidenceError) as exc:
        fx_ratio(row)
    assert exc.value.field == str(exc.value) == field


@pytest.mark.parametrize("field", ["fx_rate_start", "fx_rate_end"])
@pytest.mark.parametrize("rate", [Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity")])
def test_fx_ratio_rejects_invalid_quotes(field: str, rate: Decimal) -> None:
    # Book §§6.3 and 6.6 require finite positive quotes. model_copy skips validation.
    row = load_preset("BM-G").bundle.strategy_rows[0].model_copy(update={field: rate})
    with pytest.raises(ValueError, match=field):
        fx_ratio(row)


@pytest.mark.parametrize("local_return", ["-1", "-1.01", "NaN", "Infinity", "-Infinity"])
def test_conversion_rejects_invalid_local_returns(local_return: str) -> None:
    # Book §6.6 requires a finite return strictly greater than -1.
    row = load_preset("BM-G").bundle.strategy_rows[0]
    with pytest.raises(ValueError, match="local_return"):
        convert_to_base(Decimal(local_return), row)


def test_currency_equality_governs_fx_normalization() -> None:
    preset = load_preset("BM-G")
    strategy, benchmark = preset.bundle.series_inputs()
    target = preset.contract.to_audit_target()
    row = strategy.rows[0]

    # Book §6.3 requires EUR-to-USD FX and gives USD-to-USD identity.
    assert strategy.contract.currency == "EUR"
    assert benchmark.contract.currency == target.base_currency == "USD"
    assert fx_required(strategy.contract, target)
    assert not fx_required(benchmark.contract, target)
    assert normalize_fx(row.period_return, strategy.contract, target, row) == convert_to_base(
        row.period_return, row
    )
    assert fx_ratio(row) != 1
    assert normalize_fx(row.period_return, benchmark.contract, target, row) is row.period_return
    usd_row = benchmark.rows[0]
    assert (
        normalize_fx(usd_row.period_return, benchmark.contract, target, usd_row)
        is usd_row.period_return
    )


def test_bm_g_strategy_normalized_cumulative_matches_fixture() -> None:
    preset = load_preset("BM-G")
    rows = preset.bundle.strategy_rows
    contract = preset.contract.series.strategy
    target = preset.contract.to_audit_target()
    assert contract.return_basis == target.return_basis == "net_total"
    assert contract.fee_basis == target.fee_basis == "net"
    assert [row.period_return for row in rows] == [
        Decimal("0.01145"),
        Decimal("-0.01355"),
        Decimal("0.02145"),
        Decimal("0.00645"),
    ]

    # Apply book §6.3 per period, then compound as specified in book §6.4.
    actual = geometric_cumulative(convert_to_base(row.period_return, row) for row in rows)
    expected = Decimal(preset.expected["strategy_normalized_cumulative"])
    assert abs(actual - expected) <= Decimal("1e-10")


def test_fx_source_has_no_float_conversion() -> None:
    assert "float(" not in Path(fx.__file__).read_text(encoding="utf-8")
```


## `tests/unit/test_presets.py`
```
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
```


## `tests/unit/test_raw_spread_comparability.py`
```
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
```
