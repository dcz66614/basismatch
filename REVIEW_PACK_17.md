# Review Pack 17

## `tests/integration/test_fix_r2_01_decimal_entry_validation.py`
```
"""FIX-R2-01: Decimal entry validation must survive post-construction tampering.

GPT final review R2, blocker P1-R2-01: ``ReturnRow`` had no
``validate_assignment``, so assigning ``period_return = Decimal("1e-10")``
and ``price_return = Decimal("-1e-400")`` after construction bypassed the
book §6.6 Decimal input bounds (adjusted exponent ±100, scale ±100, at most
80 coefficient digits). The 300-digit residual cap then rounded the true
reconstruction residual ``1e-10 + 1e-400`` down to exactly ``1e-10``, and
``audit_bundle`` returned a false ``MATCH_DECLARED`` where §6.6 requires
``INVALID``.

The fix is structural, in three layers:

1. Input models use ``validate_assignment=True`` so a bad assignment raises
   ``ValidationError`` immediately.
2. The §7.2 public entries (``audit_bundle``, ``normalize_series``,
   ``normalize_pair``, ``build_waterfall``) revalidate their inputs before
   any arithmetic, which also catches list mutation, ``model_construct``
   instances, and direct ``__dict__`` edits. ``audit_bundle`` maps a
   revalidation failure to ``INVALID``; the other entries raise
   ``ValueError``.
3. ``exact_difference`` fails closed: a residual span wider than the
   300-digit precision cap raises ``ValueError`` instead of truncating.
   The inclusive §6.6 boundary (residual exactly ``1e-10``) still counts
   as within tolerance.
"""

import json
from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import ValidationError

from basismatch.attribution import build_waterfall
from basismatch.audit import audit_bundle, normalize_pair, normalize_series
from basismatch.decimal_math import exact_difference, pair_normalized, within_tolerance
from basismatch.io import run_audit_data
from basismatch.models import (
    AuditBundle,
    NormalizedRow,
    NormalizedSeriesRow,
    ReturnRow,
    SeriesInput,
    check_date_uniqueness_and_order,
)
from basismatch.presets import PRESET_IDS, load_preset
from basismatch.validation import revalidate_bundle

_TAMPERED_PRICE = Decimal("-1e-400")


def _bm_f_bundle() -> AuditBundle:
    return load_preset("BM-F").bundle


def _tamper(instance: object, field: str, value: object) -> None:
    """Write a field bypassing Pydantic assignment validation."""
    instance.__dict__[field] = value


def _bad_row(**overrides: object) -> ReturnRow:
    values: dict[str, object] = {
        "date": date(2025, 1, 3),
        "series_id": "strategy",
        "period_return": Decimal("0.008"),
        "price_return": _TAMPERED_PRICE,
        "gross_dividend_yield": None,
        "withholding_tax_rate": None,
        "fx_rate_start": None,
        "fx_rate_end": None,
        "fee_drag": None,
    }
    values.update(overrides)
    return ReturnRow.model_construct(**values)


def _give_full_components(bundle: AuditBundle) -> None:
    for row in bundle.returns:
        row.price_return = row.period_return
        row.gross_dividend_yield = Decimal(0)
        row.withholding_tax_rate = Decimal(0)
        row.fee_drag = Decimal(0)


# --- the GPT R2 case --------------------------------------------------------


def test_gpt_r2_case_assignment_raises_validation_error() -> None:
    bundle = _bm_f_bundle()
    row = bundle.strategy_rows[0]
    row.period_return = Decimal("1e-10")  # in bounds: must succeed
    with pytest.raises(ValidationError):
        row.price_return = _TAMPERED_PRICE
    assert row.price_return is None  # failed assignment leaves the value intact


def test_gpt_r2_case_tampered_state_audits_invalid_not_match() -> None:
    bundle = _bm_f_bundle()
    row = bundle.strategy_rows[0]
    row.period_return = Decimal("1e-10")
    _tamper(row, "price_return", _TAMPERED_PRICE)
    result = audit_bundle(bundle)
    assert result.verdict == "INVALID"
    assert result.verdict != "MATCH_DECLARED"


def test_gpt_r2_case_reconstruction_trap_audits_invalid() -> None:
    # Full component evidence on every row, so the reconstruction residual
    # 1e-10 + 1e-400 is actually computed. Truncating it to 1e-10 produced
    # a false component-reconciled MATCH_DECLARED before the fix.
    bundle = _bm_f_bundle()
    _give_full_components(bundle)
    row = bundle.strategy_rows[0]
    row.period_return = Decimal("1e-10")
    _tamper(row, "price_return", _TAMPERED_PRICE)
    result = audit_bundle(bundle)
    assert result.verdict == "INVALID"


def test_gpt_r2_case_legal_twin_still_matches() -> None:
    # The same shape with an in-bounds price return reconciles exactly.
    bundle = _bm_f_bundle()
    _give_full_components(bundle)
    row = bundle.strategy_rows[0]
    row.period_return = Decimal("1e-10")
    row.price_return = Decimal("1e-10")
    result = audit_bundle(bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"
    assert result.max_reconstruction_error == Decimal(0)


# --- layer 1: validate_assignment on input models ---------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("period_return", Decimal("1e-400")),  # adjusted exponent -400
        ("period_return", Decimal("1e101")),  # adjusted exponent +101
        ("period_return", Decimal("1.0e-100")),  # scale -101
        ("period_return", Decimal("0." + "1" * 81)),  # 81 coefficient digits
        ("period_return", Decimal("-1")),  # gt=-1 boundary is exclusive
        ("period_return", Decimal("-1.5")),
        ("period_return", Decimal("NaN")),
        ("period_return", 0.01),  # float stays out of the core (§6.6)
        ("price_return", _TAMPERED_PRICE),
        ("gross_dividend_yield", Decimal("1e400")),
        ("withholding_tax_rate", Decimal("1.5")),
        ("withholding_tax_rate", Decimal("-0.1")),
        ("fx_rate_start", Decimal(0)),
        ("fx_rate_end", Decimal("-1")),
        ("fee_drag", Decimal("-0.01")),
    ],
)
def test_assignment_rejects_out_of_bounds_values(field: str, value: object) -> None:
    row = _bm_f_bundle().strategy_rows[0]
    with pytest.raises(ValidationError):
        setattr(row, field, value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("period_return", Decimal("1e-100")),
        ("period_return", Decimal("1e100")),
        ("period_return", Decimal("0." + "1" * 80)),  # exactly 80 digits
        ("period_return", Decimal("-0.9999999999")),
        ("price_return", Decimal("1e-100")),
        ("withholding_tax_rate", Decimal(1)),
        ("fx_rate_start", Decimal("1e-100")),
        ("fee_drag", Decimal(0)),
    ],
)
def test_assignment_accepts_legal_boundary_values(field: str, value: Decimal) -> None:
    row = _bm_f_bundle().strategy_rows[0]
    setattr(row, field, value)
    assert getattr(row, field) == value


def test_direct_construction_rejects_out_of_bounds_decimals() -> None:
    base = {"date": date(2025, 1, 3), "series_id": "strategy"}
    for bad in ("1e-400", "1e101", "1.0e-100", "0." + "1" * 81):
        with pytest.raises(ValidationError):
            ReturnRow(**base, period_return=Decimal(bad))
        with pytest.raises(ValidationError):
            ReturnRow(**base, period_return=bad)


# --- layer 2: entry revalidation catches every tampering route --------------


def test_list_mutation_replacement_audits_invalid() -> None:
    bundle = _bm_f_bundle()
    index = next(i for i, row in enumerate(bundle.returns) if row.series_id == "strategy")
    bundle.returns[index] = _bad_row()
    assert audit_bundle(bundle).verdict == "INVALID"


def test_list_mutation_append_audits_invalid() -> None:
    bundle = _bm_f_bundle()
    bundle.returns.append(_bad_row(date=date(2025, 1, 8)))
    assert audit_bundle(bundle).verdict == "INVALID"


def test_model_construct_bundle_audits_invalid() -> None:
    bundle = _bm_f_bundle()
    forged = AuditBundle.model_construct(
        contract=bundle.contract,
        returns=[_bad_row(), *bundle.benchmark_rows],
    )
    assert audit_bundle(forged).verdict == "INVALID"


def test_dict_tampering_of_contract_audits_invalid() -> None:
    bundle = _bm_f_bundle()
    _tamper(bundle.contract, "base_currency", "ZZZ")  # not an ISO 4217 code
    assert audit_bundle(bundle).verdict == "INVALID"


def test_dict_tampering_of_reported_cumulative_audits_invalid() -> None:
    bundle = _bm_f_bundle()
    _tamper(bundle.contract.series.strategy, "reported_cumulative_return", Decimal("1e-400"))
    assert audit_bundle(bundle).verdict == "INVALID"


def test_normalize_series_revalidates_tampered_row() -> None:
    bundle = _bm_f_bundle()
    strategy = bundle.series_inputs()[0]
    _tamper(strategy.rows[0], "period_return", Decimal("1e-400"))
    with pytest.raises(ValueError):
        normalize_series(
            strategy.rows, strategy.contract, bundle.contract.to_audit_target(), "USD"
        )


def test_normalize_series_revalidates_tampered_contract() -> None:
    bundle = _bm_f_bundle()
    _give_full_components(bundle)
    strategy = bundle.series_inputs()[0]
    _tamper(strategy.contract, "fee_basis", "bogus")
    with pytest.raises(ValueError):
        normalize_series(
            strategy.rows, strategy.contract, bundle.contract.to_audit_target(), "USD"
        )


def test_normalize_series_revalidates_model_construct_row() -> None:
    bundle = _bm_f_bundle()
    strategy = bundle.series_inputs()[0]
    rows = [_bad_row(period_return=Decimal("1e-400")), *strategy.rows[1:]]
    with pytest.raises(ValueError):
        normalize_series(rows, strategy.contract, bundle.contract.to_audit_target(), "USD")


def test_normalize_pair_revalidates_bundle() -> None:
    bundle = _bm_f_bundle()
    _tamper(bundle.strategy_rows[0], "price_return", _TAMPERED_PRICE)
    with pytest.raises(ValueError):
        normalize_pair(bundle)


def test_build_waterfall_revalidates_series_inputs() -> None:
    bundle = _bm_f_bundle()
    _give_full_components(bundle)
    strategy, benchmark = bundle.series_inputs()
    _tamper(strategy.rows[0], "period_return", Decimal("1e-400"))
    with pytest.raises(ValueError):
        build_waterfall(strategy, benchmark, bundle.contract.to_audit_target())


def test_build_waterfall_revalidates_target() -> None:
    bundle = _bm_f_bundle()
    _give_full_components(bundle)
    strategy, benchmark = bundle.series_inputs()
    target = bundle.contract.to_audit_target()
    _tamper(target, "fee_basis", "bogus")
    with pytest.raises(ValueError):
        build_waterfall(strategy, benchmark, target)


def test_series_input_assignment_revalidates_rows() -> None:
    bundle = _bm_f_bundle()
    strategy = bundle.series_inputs()[0]
    # Raw mappings assigned to the rows field are validated at assignment.
    # (An already-constructed but tampered ReturnRow instance inside a list
    # is layer 2's job: entry revalidation, covered above.)
    with pytest.raises(ValidationError):
        strategy.rows = [
            {"date": "2025-01-03", "series_id": "strategy", "period_return": "1e-400"}
        ]


# --- layer 3: exact_difference fails closed, boundary stays inclusive -------


def test_within_tolerance_fail_closed_on_wide_span() -> None:
    # True residual 1e-10 + 1e-400 exceeds the tolerance; the comparison
    # must never report True. Pinned behaviour: ValueError.
    with pytest.raises(ValueError):
        within_tolerance(Decimal("1e-10"), Decimal("-1e-400"))
    with pytest.raises(ValueError):
        exact_difference(Decimal("1e-10"), Decimal("-1e-400"))
    with pytest.raises(ValueError):
        exact_difference(Decimal("1e1000000"), Decimal("0.01"))
    with pytest.raises(ValueError):
        within_tolerance(Decimal("0.01"), Decimal("1e-1000000"))


def test_within_tolerance_boundary_equal_is_true() -> None:
    assert within_tolerance(Decimal("1e-10"), Decimal(0)) is True
    assert within_tolerance(Decimal(0), Decimal("-1e-10")) is True
    # In-bounds just outside the boundary stays decisively False.
    assert within_tolerance(Decimal("1e-10"), Decimal("-1e-100")) is False


def test_exact_difference_span_cap_boundary() -> None:
    # Span exactly 300 (adjusted 100 down to scale -198) stays exact.
    result = exact_difference(Decimal("1e100"), Decimal("1e-198"))
    assert Fraction(result) == Fraction(Decimal("1e100")) - Fraction(Decimal("1e-198"))
    # Span 301 refuses instead of truncating.
    with pytest.raises(ValueError):
        exact_difference(Decimal("1e100"), Decimal("1e-199"))


# --- legal inputs and file paths are unchanged ------------------------------


_CONTRACT = {
    "schema": "basismatch.contract/1",
    "frequency": "daily",
    "date_semantics": "period_end",
    "calendar_policy": "exact",
    "base_currency": "USD",
    "target": {"return_basis": "price", "fee_basis": "gross", "compounding": "geometric"},
    "series": {
        side: {
            "label": side, "return_basis": "price", "fee_basis": "gross", "currency": "USD",
            "calendar_id": "NYSE", "valuation_cutoff": "NYSE_CLOSE", "fx_fixing": None,
            "source_name": "synthetic", "methodology_url": None,
        }
        for side in ("strategy", "benchmark")
    },
}

_CSV_HEADER = (
    "date,series_id,period_return,price_return,gross_dividend_yield,"
    "withholding_tax_rate,fx_rate_start,fx_rate_end,fee_drag\n"
)


def _file_audit(period_return: str):
    row = "2025-01-03,{side},{value},{value},0,0,,,0\n"
    csv_text = _CSV_HEADER + row.format(side="strategy", value=period_return) + row.format(
        side="benchmark", value=period_return
    )
    result, report, _rows = run_audit_data(csv_text, json.dumps(_CONTRACT))
    return result, report


@pytest.mark.parametrize("value", ["1e-100", "0." + "1" * 80, "0.01"])
def test_legal_boundary_file_inputs_still_match(value: str) -> None:
    result, report = _file_audit(value)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"
    # The 80-digit coefficient reconstructs in the 28-digit core context,
    # leaving a residual far below the §6.6 tolerance rather than exact 0.
    assert Decimal(report["reconciliation"]["max_abs_error"]) <= Decimal("1e-10")


def test_out_of_bounds_file_input_still_invalid() -> None:
    result, _report = _file_audit("1e-400")
    assert result.verdict == "INVALID"


def test_preset_verdicts_unchanged() -> None:
    for preset_id in PRESET_IDS:
        preset = load_preset(preset_id)
        result = audit_bundle(preset.bundle)
        assert result.verdict == preset.expected["expected_verdict"], preset_id


# --- JSON revalidation of dates and Decimal fields ---------------------------


class LeLieDate(date):
    def __le__(self, other: object) -> bool:
        return False

    __hash__ = date.__hash__


class LtLieDate(date):
    def __lt__(self, other: object) -> bool:
        return False

    __hash__ = date.__hash__


class EqLieDate(date):
    def __eq__(self, other: object) -> bool:
        return False

    __hash__ = date.__hash__


class HashLieDate(date):
    def __hash__(self) -> int:
        return 0


def _full_bm_f_bundle() -> AuditBundle:
    bundle = _bm_f_bundle()
    _give_full_components(bundle)
    return bundle


def _strategy_dates(
    bundle: AuditBundle, date_type: type[date], order: tuple[int, ...]
) -> list[date]:
    original = [row.date for row in bundle.strategy_rows]
    return [date_type.fromordinal(original[index].toordinal()) for index in order]


def _tamper_strategy_dates(
    bundle: AuditBundle, date_type: type[date], order: tuple[int, ...] = (0, 1, 2)
) -> None:
    for row, replacement in zip(
        bundle.strategy_rows, _strategy_dates(bundle, date_type, order), strict=True
    ):
        _tamper(row, "date", replacement)


@pytest.mark.parametrize("date_type", [LeLieDate, LtLieDate, EqLieDate, HashLieDate])
def test_subclass_dates_out_of_order_audit_invalid(date_type: type[date]) -> None:
    bundle = _full_bm_f_bundle()
    _tamper_strategy_dates(bundle, date_type, (1, 0, 2))
    assert audit_bundle(bundle).verdict == "INVALID"


@pytest.mark.parametrize("date_type", [LeLieDate, EqLieDate, HashLieDate])
def test_subclass_duplicate_dates_audit_invalid(date_type: type[date]) -> None:
    bundle = _full_bm_f_bundle()
    _tamper_strategy_dates(bundle, date_type, (0, 0, 2))
    assert audit_bundle(bundle).verdict == "INVALID"


def test_subclass_dates_out_of_order_via_construction_audit_invalid() -> None:
    bundle = _full_bm_f_bundle()
    replacements = []
    for row, replacement in zip(
        bundle.strategy_rows, _strategy_dates(bundle, LeLieDate, (1, 0, 2)), strict=True
    ):
        fields = row.model_dump(exclude={"date"})
        replacement_row = ReturnRow(date=replacement, **fields)
        assert type(replacement_row.date) is LeLieDate
        replacements.append(replacement_row)
    bundle.returns = [*replacements, *bundle.benchmark_rows]
    assert audit_bundle(bundle).verdict == "INVALID"


def test_subclass_dates_out_of_order_via_assignment_audit_invalid() -> None:
    bundle = _full_bm_f_bundle()
    for row, replacement in zip(
        bundle.strategy_rows, _strategy_dates(bundle, LeLieDate, (1, 0, 2)), strict=True
    ):
        row.date = replacement
        assert type(row.date) is LeLieDate
    assert audit_bundle(bundle).verdict == "INVALID"


@pytest.mark.parametrize("date_type", [EqLieDate, HashLieDate])
def test_subclass_dates_in_order_reconcile_on_calendar_dates(date_type: type[date]) -> None:
    bundle = _full_bm_f_bundle()
    _tamper_strategy_dates(bundle, date_type)
    result = audit_bundle(bundle)
    assert result.verdict == "MATCH_DECLARED"
    assert result.evidence_level == "component_reconciled"


def test_plain_date_order_controls() -> None:
    bundle = _full_bm_f_bundle()
    assert audit_bundle(bundle).verdict == "MATCH_DECLARED"
    _tamper_strategy_dates(bundle, date, (1, 0, 2))
    assert audit_bundle(bundle).verdict == "INVALID"


def test_revalidate_bundle_returns_plain_dates() -> None:
    bundle = _full_bm_f_bundle()
    _tamper_strategy_dates(bundle, LeLieDate)
    assert all(type(row.date) is date for row in revalidate_bundle(bundle).returns)


def test_check_date_order_uses_calendar_dates_directly() -> None:
    bundle = _full_bm_f_bundle()
    _tamper_strategy_dates(bundle, LeLieDate, (1, 0, 2))
    with pytest.raises(ValueError, match="strictly increasing"):
        check_date_uniqueness_and_order(bundle.strategy_rows)


def test_normalize_series_preserves_calendar_dates_as_plain_dates() -> None:
    bundle = _full_bm_f_bundle()
    expected_dates = [row.date for row in bundle.strategy_rows]
    _tamper_strategy_dates(bundle, LeLieDate)
    strategy, _ = bundle.series_inputs()
    normalized = normalize_series(
        strategy.rows, strategy.contract, bundle.contract.to_audit_target(), "USD"
    )
    assert all(type(row.date) is date for row in normalized)
    assert [row.date for row in normalized] == expected_dates


def test_normalize_pair_returns_plain_dates() -> None:
    bundle = _full_bm_f_bundle()
    _tamper_strategy_dates(bundle, LeLieDate)
    assert all(type(row.date) is date for row in normalize_pair(bundle))


@pytest.mark.parametrize("field", ["period_return", "price_return"])
def test_tampered_float_stays_invalid_with_json_revalidation(field: str) -> None:
    bundle = _full_bm_f_bundle()
    row = bundle.strategy_rows[0]
    _tamper(row, field, float(row.period_return))
    assert audit_bundle(bundle).verdict == "INVALID"


class StrLieDecimal(Decimal):
    def __str__(self) -> str:
        return "0.008"


class TupleLieDecimal(StrLieDecimal):
    def as_tuple(self):
        return Decimal("0.008").as_tuple()


class StrLieString(str):
    def __str__(self) -> str:
        return "0.008"


@pytest.mark.parametrize("decimal_type", [StrLieDecimal, TupleLieDecimal])
def test_tampered_decimal_subclass_uses_stored_value(decimal_type: type[Decimal]) -> None:
    bundle = _full_bm_f_bundle()
    row = bundle.strategy_rows[0]
    row.period_return = Decimal("0.008")
    _tamper(row, "price_return", decimal_type("1e-400"))
    assert audit_bundle(bundle).verdict == "INVALID"


@pytest.mark.parametrize("value", [StrLieString("1e-400"), "1_2", "NaN"])
def test_tampered_decimal_text_stays_invalid(value: str) -> None:
    bundle = _full_bm_f_bundle()
    row = bundle.strategy_rows[0]
    row.period_return = Decimal("0.008")
    _tamper(row, "price_return", value)
    assert audit_bundle(bundle).verdict == "INVALID"


_AUDIT_DECIMAL_BOUNDARIES = [
    "1E+2", "1E+100", "9.99E+100", "1E-100", "0." + "1" * 79 + "0",
    "1." + "0" * 79, "-0", "0.00", "0E+100",
]


@pytest.mark.parametrize("value", [*_AUDIT_DECIMAL_BOUNDARIES, "0E-100", "123.4500"])
def test_decimal_json_round_trip_preserves_tuple(value: str) -> None:
    row = ReturnRow(date=date(2025, 1, 3), series_id="strategy", period_return=Decimal(value))
    round_tripped = ReturnRow.model_validate_json(row.model_dump_json())
    assert round_tripped.period_return.as_tuple() == row.period_return.as_tuple()


@pytest.mark.parametrize("value", _AUDIT_DECIMAL_BOUNDARIES)
def test_legal_decimal_boundaries_survive_entry_revalidation(value: str) -> None:
    bundle = _full_bm_f_bundle()
    for row in bundle.returns:
        row.period_return = row.price_return = Decimal(value)
    assert audit_bundle(bundle).verdict == "MATCH_DECLARED"


@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_preset_json_round_trip_preserves_verdict_and_evidence(preset_id: str) -> None:
    preset = load_preset(preset_id)
    original = audit_bundle(preset.bundle)
    round_tripped = AuditBundle.model_validate_json(preset.bundle.model_dump_json())
    result = audit_bundle(round_tripped)
    assert result.verdict == original.verdict == preset.expected["expected_verdict"]
    assert result.evidence_level == original.evidence_level
    assert all(type(row.date) is date for row in round_tripped.returns)


def test_lone_surrogate_label_fails_closed() -> None:
    bundle = _full_bm_f_bundle()
    # The JSON wire format cannot represent lone surrogates, so revalidation fails closed.
    bundle.contract.series.strategy.label = "x\ud800y"
    result = audit_bundle(bundle)
    assert result.verdict == "INVALID"
    assert result.warnings == ["Invalid AuditBundle: root (serialization_error)"]


# --- revalidation of normalized rows before pairing -------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cumulative_return", Decimal("NaN")),
        ("period_return", Decimal("Infinity")),
        ("cumulative_return", Decimal("-Infinity")),
        ("period_return", Decimal("NaN")),
    ],
)
def test_pair_normalized_rejects_nonfinite_constructed_rows(field: str, value: Decimal) -> None:
    valid = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    invalid = NormalizedSeriesRow.model_construct(**{**valid.model_dump(), field: value})
    with pytest.raises(ValueError):
        pair_normalized([invalid], [valid])


def test_pair_normalized_rejects_tampered_float_cumulative() -> None:
    valid = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    invalid = valid.model_copy()
    _tamper(invalid, "cumulative_return", 0.01)
    with pytest.raises(ValueError):
        pair_normalized([valid], [invalid])


def test_pair_normalized_rejects_missing_cumulative() -> None:
    valid = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    invalid = NormalizedSeriesRow.model_construct(date=valid.date, period_return=Decimal(0))
    with pytest.raises(ValueError):
        pair_normalized([valid], [invalid])


@pytest.mark.parametrize("strategy_date_type", [EqLieDate, date])
def test_pair_normalized_returns_exact_rows_with_plain_dates(
    strategy_date_type: type[date],
) -> None:
    first, second = date(2025, 1, 3), date(2025, 1, 6)
    strategy = [
        NormalizedSeriesRow(
            date=strategy_date_type.fromordinal(first.toordinal()),
            period_return="0.02", cumulative_return="0.02",
        ),
        NormalizedSeriesRow(
            date=strategy_date_type.fromordinal(second.toordinal()),
            period_return="-0.01", cumulative_return="0.0098",
        ),
    ]
    benchmark = [
        NormalizedSeriesRow(date=first, period_return="0.01", cumulative_return="0.01"),
        NormalizedSeriesRow(date=second, period_return="0.02", cumulative_return="0.0302"),
    ]
    paired = pair_normalized(strategy, benchmark)
    assert all(type(row.date) is date for row in paired)
    assert paired == [
        NormalizedRow(
            date=first, strategy_return="0.02", benchmark_return="0.01",
            strategy_cumulative="0.02", benchmark_cumulative="0.01", active_spread="0.01",
        ),
        NormalizedRow(
            date=second, strategy_return="-0.01", benchmark_return="0.02",
            strategy_cumulative="0.0098", benchmark_cumulative="0.0302", active_spread="-0.0204",
        ),
    ]


def test_pair_normalized_still_rejects_mismatched_dates() -> None:
    strategy = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    benchmark = NormalizedSeriesRow(date=date(2025, 1, 6), period_return="0", cumulative_return="0")
    with pytest.raises(ValueError, match="date mismatch"):
        pair_normalized([strategy], [benchmark])


def test_pair_normalized_still_rejects_non_row_items() -> None:
    row = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    with pytest.raises(ValueError, match="Expected normalized series rows at position 1"):
        pair_normalized([row], ["not a row"])
```


## `tests/integration/test_fix_r2_02_url_credential_shape.py`
```
"""FIX-R2-02 report export coverage using synthetic token values only."""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from basismatch.io import report_to_json, run_audit

PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
HOST = "https://example.test"
MARKER = "[redacted-path]"
FAKE = "FAKE_TOKEN_VALUE_123"
MIXED_15 = "Zx9Qw8Er7Ty6Ui5"
MIXED_16 = MIXED_15 + "A"
HEX_NAME = "abcdef0123456789abcdef01"
NAME_HOST = "https://x.test"


def _exported_url(url: str, field: str = "methodology_url") -> tuple[str, str]:
    returns = (PRESET / "returns.csv").read_text(encoding="utf-8")
    contract = json.loads((PRESET / "contract.json").read_text(encoding="utf-8"))
    contract["series"]["strategy"][field] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(FAKE, id="review-placeholder"),
        pytest.param(MIXED_15, id="mixed-15"),
        pytest.param("Ab3Cd5Ef7Gh9Jk2", id="mixed-15-rearranged"),
        pytest.param("AbcDefGhi123456", id="mixed-15-three-uppercase"),
        pytest.param("ABCdefghi123456", id="mixed-15-uppercase-prefix"),
        pytest.param(MIXED_16, id="mixed-16"),
        pytest.param("A" + "b" * 18 + "1", id="mixed-20"),
        pytest.param("abcdef0123456789abcdef01", id="hex-24"),
        pytest.param("z" * 31 + "1", id="lower-digit-32"),
        pytest.param("Zx9Qw8-Er7Ty6Ui5", id="hyphenated"),
        pytest.param("Ab" * 12, id="alternating-case-24"),
        pytest.param("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.Abc123", id="dotted"),
        pytest.param("FAKE%5FTOKEN%5FVALUE%5F123", id="encoded"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_credential_shape_is_redacted(prefix, token):
    exported, rendered = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "template,token,expected,field",
    [
        pytest.param("example.test/reset/{}", FAKE, None, "methodology_url", id="scheme-less"),
        pytest.param(f"See {HOST}/reset/{{}} for methodology.", FAKE, None, "label", id="free-text-url"),
        pytest.param("See example.test/reset/{}", FAKE, None, "label", id="free-text-scheme-less"),
        pytest.param(f"See {HOST}/reset/{{}}.", FAKE, None, "label", id="free-text-final-period"),
        pytest.param(
            f"{HOST}/method;{{}}", "Ab" * 12, f"{HOST}/method;{MARKER}", "methodology_url", id="bare-matrix"
        ),
        pytest.param(
            f"{HOST}/method#{{}}", "Ab" * 12, f"{HOST}/method#{MARKER}", "methodology_url", id="case-fragment"
        ),
        pytest.param(
            f"{HOST}/method#{{}}", FAKE, f"{HOST}/method#{MARKER}", "methodology_url", id="fragment"
        ),
        pytest.param(
            f"{HOST}/method%3B{{}}", FAKE, f"{HOST}/{MARKER}", "methodology_url", id="encoded-matrix"
        ),
        pytest.param(
            f"{HOST}/reset/{{}}",
            "Ab1" * 5 + "%2F" + "Cd2" * 5,
            f"{HOST}/reset/{MARKER}",
            "methodology_url",
            id="encoded-token-slash",
        ),
        pytest.param("custom:guide/{}", MIXED_15, MARKER, "methodology_url", id="opaque-scheme-path"),
        pytest.param("custom:{}", "Ab" * 12, MARKER, "methodology_url", id="opaque-scheme-token"),
    ],
)
def test_credential_shape_in_reference_forms(template, token, expected, field):
    exported, rendered = _exported_url(template.format(token), field)
    assert MARKER in exported
    if expected is not None:
        assert exported == expected
    assert token not in rendered
    for part in unquote(token).split("/"):
        assert part not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/method?q=paris",
        "/v1/users/2025-01-03",
        "/returns-2024/annual-report-2025/NYSE_CLOSE",
        "/method?q=Summer2025Sale",
        "/method?q=correcthorsebatterystaple",
        "/reset/token1234",
        "/method?q=token1234",
        f"/method?hash={MIXED_15}&state={MIXED_15}",
        f"/method?code_challenge={'Zx9Qw8Er7Ty6Ui5-' * 2 + 'Ab1' * 3 + 'aB'}",
    ],
    ids=["paris", "date", "slugs", "season", "lowercase", "short-path", "short-query", "hash-state", "pkce-43"],
)
def test_public_values_and_path_segments_keep_original_spelling(suffix):
    exported, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize("separator", ["\n", "\t", "\r"], ids=["lf", "tab", "cr"])
def test_credential_shape_in_soft_whitespace_joined_path(separator):
    exported, rendered = _exported_url(f"password https://x.test/{separator}{MIXED_15}", "label")
    assert MARKER in exported
    assert MIXED_15 not in rendered


def test_unindented_newline_outside_reference_preserves_operand():
    label = f"password https://x.test/ correct\n{MIXED_15}"
    exported, _ = _exported_url(label, "label")
    assert exported == label


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("ABcdefghij12345", id="two-uppercase"),
        pytest.param("BasisMatch2025x", id="mixed-case-title"),
        pytest.param("Password2025xyz", id="one-uppercase"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_mixed_15_below_shape_threshold_keeps_original_spelling(prefix, token):
    value = prefix + token
    exported, _ = _exported_url(value)
    assert exported == value


@pytest.mark.parametrize(
    "suffix, expected",
    [
        pytest.param(f"/method?q={FAKE}.", f"/method?q={MARKER}", id="query-period"),
        pytest.param(f"/reset/{FAKE}.", f"/reset/{MARKER}", id="path-period"),
        pytest.param(f"/reset/{FAKE};lang=en", f"/reset/{MARKER};lang=en", id="path-matrix"),
    ],
)
def test_credential_shape_before_url_punctuation(suffix, expected):
    exported, rendered = _exported_url(HOST + suffix)
    assert exported == HOST + expected
    assert FAKE not in rendered


def test_credential_shape_before_comma_in_prose():
    exported, rendered = _exported_url(f"See {HOST}/reset/{FAKE}, details", "label")
    assert MARKER in exported
    assert FAKE not in rendered


@pytest.mark.parametrize(
    "suffix",
    ["/method?q=paris.", "/method?q=...", "/method.", "/method,"],
    ids=["query-period", "query-only-periods", "path-period", "path-comma"],
)
def test_benign_url_punctuation_keeps_original_spelling(suffix):
    value = HOST + suffix
    exported, _ = _exported_url(value)
    assert exported == value


@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param(f"{NAME_HOST}/?{HEX_NAME}", f"{NAME_HOST}/?{MARKER}", id="bare-flag"),
        pytest.param(f"{NAME_HOST}/?{HEX_NAME}=paris", f"{NAME_HOST}/?{MARKER}", id="pair-name"),
        pytest.param(f"{NAME_HOST}/?{HEX_NAME}%3Dparis", f"{NAME_HOST}/?{MARKER}", id="encoded-pair-name"),
        pytest.param(
            f"{NAME_HOST}/?page%3D2%26{HEX_NAME}%3Dparis",
            f"{NAME_HOST}/?{MARKER}",
            id="encoded-peer-name",
        ),
        pytest.param(f"{NAME_HOST}/#{HEX_NAME}", f"{NAME_HOST}/#{MARKER}", id="fragment"),
        pytest.param(f"{HEX_NAME}?page=2", MARKER, id="relative-path"),
    ],
)
def test_credential_shaped_name_masks_whole(value, expected):
    exported, rendered = _exported_url(value)
    assert exported == expected
    assert HEX_NAME not in rendered


@pytest.mark.parametrize("suffix", ["/?section", "/method?page=2"], ids=["short-flag", "public-pair"])
def test_benign_url_names_keep_original_spelling(suffix):
    value = NAME_HOST + suffix
    exported, _ = _exported_url(value)
    assert exported == value


@pytest.mark.parametrize("length", [12, 13, 14])
def test_short_pair_name_is_retained_with_value_redacted(length):
    name = MIXED_15[:length]
    exported, _ = _exported_url(f"{NAME_HOST}/?{name}=paris")
    assert exported == f"{NAME_HOST}/?{name}={MARKER}"
```
