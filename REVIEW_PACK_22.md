# Review Pack 22

## `tests/unit/test_currency_iso4217.py`
```
"""FIX-R1-02 regression tests: ISO 4217 membership validation (GPT R1 P2).

Before the fix, currency validation was format-only (``^[A-Z]{3}$``), so a
non-member code such as ``AAA`` passed intake and an all-``AAA`` bundle with
identical declarations yielded ``MATCH_DECLARED``. These tests pin the strict
behaviour: non-member codes are structural errors (``INVALID``), while real
ISO 4217 codes keep working end to end.

FIX-R1-02b additionally pins the allowlist contents to the SIX ISO 4217
List One through Amendment 180 (178 codes; ANG/BGN/CUC historic, XAD
current) via tests/fixtures/iso4217_list_one_2026-01-01.txt.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from basismatch.io import run_audit
from basismatch.models import (
    AuditTarget,
    ContractFile,
    SeriesContract,
    parse_contract_json,
)

REPO = Path(__file__).resolve().parents[2]

RETURNS_CSV = (
    "date,series_id,period_return\n"
    "2025-01-03,strategy,0.008\n"
    "2025-01-06,strategy,0.004\n"
    "2025-01-07,strategy,-0.002\n"
    "2025-01-03,benchmark,0.006\n"
    "2025-01-06,benchmark,0.003\n"
    "2025-01-07,benchmark,-0.001\n"
)


def _series(currency: str, fx_fixing: str | None = None) -> dict:
    return {
        "label": "synthetic",
        "return_basis": "net_total",
        "fee_basis": "net",
        "currency": currency,
        "calendar_id": "NYSE",
        "valuation_cutoff": "NYSE_CLOSE",
        "fx_fixing": fx_fixing,
        "source_name": "synthetic",
        "methodology_url": None,
    }


def _contract(
    base_currency: str = "USD",
    strategy_currency: str = "USD",
    benchmark_currency: str = "USD",
    strategy_fx_fixing: str | None = None,
    benchmark_fx_fixing: str | None = None,
) -> dict:
    return {
        "schema": "basismatch.contract/1",
        "frequency": "daily",
        "date_semantics": "period_end",
        "calendar_policy": "exact",
        "base_currency": base_currency,
        "target": {
            "return_basis": "net_total",
            "fee_basis": "net",
            "compounding": "geometric",
        },
        "series": {
            "strategy": _series(strategy_currency, strategy_fx_fixing),
            "benchmark": _series(benchmark_currency, benchmark_fx_fixing),
        },
    }


def _audit(contract: dict):
    return run_audit(RETURNS_CSV, json.dumps(contract))


# --- non-member codes must be INVALID ------------------------------------


def test_aaa_everywhere_is_invalid_not_match_declared() -> None:
    contract = _contract("AAA", "AAA", "AAA")
    result, report, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"
    assert report["verdict"] == "INVALID"
    # The invalid declaration must not be echoed as a valid currency.
    assert report["contracts"]["strategy"]["currency"] is None
    assert report["target_contract"]["base_currency"] is None


def test_aaa_in_one_series_only_is_invalid() -> None:
    contract = _contract(
        "USD", "AAA", "USD", strategy_fx_fixing="SYNTHETIC_FIXING"
    )
    result, _, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"


def test_zzz_base_currency_is_invalid() -> None:
    contract = _contract("ZZZ", "ZZZ", "ZZZ")
    result, _, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"


def test_lowercase_usd_is_invalid() -> None:
    contract = _contract("usd", "usd", "usd")
    result, _, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"


@pytest.mark.parametrize("code", ["AAA", "ZZZ", "ABC", "BTC", "QQQ", "XZZ"])
def test_model_rejects_non_member_codes(code: str) -> None:
    with pytest.raises(ValidationError):
        SeriesContract(**_series(code))
    with pytest.raises(ValidationError):
        AuditTarget(
            base_currency=code,
            return_basis="net_total",
            fee_basis="net",
        )
    with pytest.raises(ValidationError):
        ContractFile.model_validate(_contract(code, "USD", "USD"))
    with pytest.raises(ValueError):
        parse_contract_json(json.dumps(_contract("USD", code, "USD")))


def test_assignment_of_non_member_code_is_rejected() -> None:
    contract = SeriesContract(**_series("USD"))
    with pytest.raises(ValidationError):
        contract.currency = "AAA"
    target = AuditTarget(
        base_currency="USD", return_basis="net_total", fee_basis="net"
    )
    with pytest.raises(ValidationError):
        target.base_currency = "ZZZ"


# --- real ISO 4217 codes keep working -------------------------------------


@pytest.mark.parametrize("code", ["USD", "EUR", "JPY", "GBP", "CHF", "CNY"])
def test_real_codes_accepted_end_to_end(code: str) -> None:
    contract = _contract(code, code, code)
    result, report, _ = _audit(contract)
    assert result.verdict == "MATCH_DECLARED", (
        f"{code}: expected MATCH_DECLARED, got {result.verdict}"
    )
    assert report["contracts"]["strategy"]["currency"] == code


@pytest.mark.parametrize(
    "code", ["XAU", "XAG", "XPT", "XPD", "XXX", "XDR", "XAF", "CLF", "BOV"]
)
def test_special_and_fund_codes_accepted_by_model(code: str) -> None:
    contract = SeriesContract(**_series(code))
    assert contract.currency == code


def _reference_codes() -> list[str]:
    fixture = REPO / "tests/fixtures/iso4217_list_one_2026-01-01.txt"
    return [
        line.strip()
        for line in fixture.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_iso4217_table_scope() -> None:
    from basismatch.currencies import ISO_4217_CODES

    required = {"USD", "EUR", "JPY", "GBP", "CHF", "CNY"}
    assert required <= ISO_4217_CODES
    # Fund, metal and special codes are current ISO 4217 codes.
    assert {"XAU", "XAG", "XPT", "XPD", "XXX", "XDR"} <= ISO_4217_CODES
    assert not ({"AAA", "ZZZ", "ABC", "BTC"} & ISO_4217_CODES)
    # SIX ISO 4217 List One through Amendment 180 lists 178 codes.
    assert len(ISO_4217_CODES) == 178
    assert all(
        len(code) == 3 and code.isalpha() and code.isupper()
        for code in ISO_4217_CODES
    )


def test_iso4217_codes_equal_pinned_six_reference() -> None:
    from basismatch.currencies import ISO_4217_CODES

    reference = _reference_codes()
    assert reference == sorted(reference), "fixture must stay sorted"
    assert len(reference) == 178
    assert ISO_4217_CODES == set(reference), (
        f"extra={sorted(ISO_4217_CODES - set(reference))} "
        f"missing={sorted(set(reference) - ISO_4217_CODES)}"
    )


# --- FIX-R1-02b: SIX List One contents (Amendments 176/179/180) -----------


@pytest.mark.parametrize("code", ["ANG", "BGN", "CUC"])
def test_historic_list_three_codes_are_invalid(code: str) -> None:
    # ANG (Amendment 176, withdrawn 2025-03-31), BGN (Amendment 180,
    # withdrawn 2026-01-01) and CUC (withdrawn 2021-06) are List Three.
    contract = _contract(code, code, code)
    result, report, _ = _audit(contract)
    assert result.verdict == "INVALID", (
        f"{code}: expected INVALID, got {result.verdict}"
    )
    assert report["contracts"]["strategy"]["currency"] is None
    with pytest.raises(ValidationError):
        SeriesContract(**_series(code))


def test_xad_accepted_end_to_end() -> None:
    # XAD (Arab Accounting Dinar, numeric 396) joined List One by
    # Amendment 179.
    contract = _contract("XAD", "XAD", "XAD")
    result, report, _ = _audit(contract)
    assert result.verdict == "MATCH_DECLARED", (
        f"XAD: expected MATCH_DECLARED, got {result.verdict}"
    )
    assert report["contracts"]["strategy"]["currency"] == "XAD"


# --- schema and runtime agree ---------------------------------------------


def test_contract_schema_rejects_aaa() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(
        (REPO / "schemas/basismatch.contract.v1.schema.json").read_text()
    )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_contract("AAA", "AAA", "AAA"), schema)
    # A real code still validates.
    jsonschema.validate(_contract("JPY", "JPY", "JPY"), schema)


def test_schema_currency_enum_matches_runtime_set() -> None:
    from basismatch.currencies import ISO_4217_CODES

    expected = sorted(ISO_4217_CODES)
    # Runtime set, both schema enums and the pinned SIX reference agree.
    assert expected == _reference_codes()
    for name in (
        "schemas/basismatch.contract.v1.schema.json",
        "schemas/basismatch.report.v1.schema.json",
    ):
        schema = json.loads((REPO / name).read_text())
        currency = schema["$defs"]["currency"]
        assert currency["enum"] == expected, name
        assert currency["pattern"] == "^[A-Z]{3}(?![\\s\\S])", name
```


## `tests/unit/test_decimal_bounds.py`
```
"""Decimal input bounds, exact residuals, and bounded report formatting.

Extreme exponents such as ``1e-1000000`` must be rejected at parse time as a
controlled INVALID verdict. Residuals requiring excess precision raise an
error, and report formatting stays bounded for directly constructed Decimals.
"""

import json
import time
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from basismatch.decimal_math import (
    exact_difference,
    parse_decimal,
    quantize_for_report,
    within_tolerance,
)
from basismatch.io import run_audit_data
from basismatch.models import _parse_decimal

CONTRACT = {
    "schema": "basismatch.contract/1",
    "frequency": "daily",
    "date_semantics": "period_end",
    "calendar_policy": "exact",
    "base_currency": "USD",
    "target": {"return_basis": "price", "fee_basis": "gross", "compounding": "geometric"},
    "series": {
        "strategy": {
            "label": "S", "return_basis": "price", "fee_basis": "gross", "currency": "USD",
            "calendar_id": "NYSE", "valuation_cutoff": "NYSE_CLOSE", "fx_fixing": None,
            "source_name": "synthetic", "methodology_url": None,
        },
        "benchmark": {
            "label": "B", "return_basis": "price", "fee_basis": "gross", "currency": "USD",
            "calendar_id": "NYSE", "valuation_cutoff": "NYSE_CLOSE", "fx_fixing": None,
            "source_name": "synthetic", "methodology_url": None,
        },
    },
}

CSV_HEADER = (
    "date,series_id,period_return,price_return,gross_dividend_yield,"
    "withholding_tax_rate,fx_rate_start,fx_rate_end,fee_drag\n"
)


def _audit(strategy_row: str, benchmark_row: str):
    csv_text = CSV_HEADER + strategy_row + benchmark_row
    started = time.perf_counter()
    result, report, _rows = run_audit_data(csv_text, json.dumps(CONTRACT))
    elapsed = time.perf_counter() - started
    return result, report, elapsed


def _benchmark_price_audit(price_return: str):
    return _audit(
        "2025-01-03,strategy,0.01,0.01,0,0,,,0\n",
        f"2025-01-03,benchmark,0.01,{price_return},0,0,,,0\n",
    )


def _assert_report_bounded(report: dict) -> None:
    assert len(json.dumps(report)) < 50_000
    max_abs_error = report.get("reconciliation", {}).get("max_abs_error")
    if max_abs_error is not None:
        # Bounded by the 300-digit residual coefficient cap plus notation,
        # never by an input exponent span.
        assert len(max_abs_error) <= 320


# --- parse-time bounds -----------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "1e100",  # adjusted exponent exactly +100
        "-1e100",
        "9e100",  # adjusted exponent exactly +100
        "1e-100",  # adjusted exponent exactly -100
        "0",
        "0.00",
        "0.01",
        "1." + "1" * 79,  # exactly 80 significant digits
    ],
)
def test_parse_decimal_accepts_boundary_values(text: str) -> None:
    assert _parse_decimal(text) == Decimal(text)
    assert parse_decimal(text) == Decimal(text)


@pytest.mark.parametrize(
    "text",
    [
        "1e101",  # adjusted exponent +101
        "1e-101",  # adjusted exponent -101
        "1e1000000",
        "1e-1000000",
        "-1e-100000",
        "1.0e-100",  # exponent (scale) -101, below the -100 bound
        "0e-1000000",  # zero still carries an unbounded scale
        "1." + "1" * 80,  # 81 significant digits
    ],
)
def test_parse_decimal_rejects_out_of_bounds_values(text: str) -> None:
    with pytest.raises(ValueError):
        _parse_decimal(text)
    with pytest.raises(ValueError):
        parse_decimal(text)


def test_parse_decimal_rejects_out_of_bounds_decimal_and_int_inputs() -> None:
    with pytest.raises(ValueError):
        _parse_decimal(Decimal("1e-1000000"))
    # Significant digits are the Decimal coefficient digits: 10**79 has an
    # 80-digit coefficient, 10**80 has 81. "1e100" (one coefficient digit)
    # stays accepted via the adjusted-exponent bound.
    with pytest.raises(ValueError):
        _parse_decimal(10**80)
    assert _parse_decimal(10**79) == Decimal(10**79)


def test_parse_rejection_message_is_value_free() -> None:
    with pytest.raises(ValueError) as caught:
        _parse_decimal("1e-1000000")
    message = str(caught.value)
    assert "1e-1000000" not in message
    assert "1000000" not in message
    assert len(message) < 200


# --- exact_difference: bounded precision, exact for admissible inputs ------


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("1e50", "1e-50"),
        ("1e100", "1e-100"),
        ("9.99e100", "1e-100"),
        ("-1e100", "1e-100"),
        ("1e-100", "1e100"),
        ("0.01", "1e-100"),
    ],
)
def test_exact_difference_is_exact_across_bounded_spans(first: str, second: str) -> None:
    result = exact_difference(Decimal(first), Decimal(second))
    assert Fraction(result) == Fraction(Decimal(first)) - Fraction(Decimal(second))


def test_exact_difference_tiny_operands_stay_exact() -> None:
    result = exact_difference(Decimal("1e-1000000"), Decimal("-1e-1000000"))
    assert result == Decimal("2e-1000000")


def test_exact_difference_fails_closed_on_huge_spans() -> None:
    with pytest.raises(ValueError):
        exact_difference(Decimal("1e1000000"), Decimal("0.01"))
    with pytest.raises(ValueError):
        within_tolerance(Decimal("1e1000000"), Decimal("0.01"))
    with pytest.raises(ValueError):
        exact_difference(Decimal("0.01"), Decimal("1e-1000000"))
    with pytest.raises(ValueError):
        within_tolerance(Decimal("0.01"), Decimal("1e-1000000"))

    first, second = Decimal("1e100"), Decimal("1e-100")
    assert Fraction(exact_difference(first, second)) == Fraction(first) - Fraction(second)
    assert within_tolerance(first, Decimal("0.01")) is False


def test_within_tolerance_boundary_at_large_magnitude() -> None:
    with localcontext() as context:
        context.prec = 120
        base = Decimal("1e50")
        at_boundary = base + Decimal("1e-10")
        outside = base + Decimal("2e-10")
    assert within_tolerance(base, at_boundary)
    assert not within_tolerance(base, outside)


# --- quantize_for_report: bounded output -----------------------------------


@pytest.mark.parametrize(
    "text",
    ["1e1000000", "1e-1000000", "-1.5e-100000", "1e150", "1e100", "123.4500", "0.01"],
)
def test_quantize_for_report_is_bounded_and_round_trips(text: str) -> None:
    rendered = quantize_for_report(Decimal(text))
    assert len(rendered) <= 120
    assert Decimal(rendered) == Decimal(text)


def test_quantize_for_report_uses_scientific_for_extreme_exponents() -> None:
    assert "E" in quantize_for_report(Decimal("1e1000000"))
    assert "E" in quantize_for_report(Decimal("1e-1000000"))
    # A 202-digit exact residual must not expand into fixed-point zeros. Its
    # scientific rendering is bounded by the coefficient (at most 300 digits
    # from the residual cap), not by the exponent span, and stays exact.
    residual = exact_difference(Decimal("1e100"), Decimal("1e-100"))
    rendered = quantize_for_report(residual)
    assert "E" in rendered
    assert len(rendered) <= 320
    assert Decimal(rendered) == residual


def test_quantize_for_report_preserves_existing_fixed_point_style() -> None:
    assert quantize_for_report(Decimal("123.4500")) == "123.45"
    assert quantize_for_report(Decimal("0")) == "0"
    assert quantize_for_report(Decimal("-0.5")) == "-0.5"


# --- audit level: the GPT R1 P1 case and the span matrix --------------------


def test_gpt_case_extreme_negative_exponent_is_invalid_and_bounded() -> None:
    result, report, elapsed = _benchmark_price_audit("1e-1000000")
    assert result.verdict == "INVALID"
    _assert_report_bounded(report)
    assert elapsed < 5.0


@pytest.mark.parametrize(
    "price_return",
    ["1e-1000", "1e-100000", "1e100000", "-1e-100000", "1e101", "1e-101"],
)
def test_audit_rejects_out_of_bounds_price_returns(price_return: str) -> None:
    result, report, elapsed = _benchmark_price_audit(price_return)
    assert result.verdict == "INVALID"
    _assert_report_bounded(report)
    assert elapsed < 5.0


@pytest.mark.parametrize("price_return", ["1e6", "1e100", "1e-100"])
def test_audit_in_bounds_extremes_are_bounded(price_return: str) -> None:
    # In-bounds values parse, then contradict the declared 0.01 period return.
    result, report, _elapsed = _benchmark_price_audit(price_return)
    assert result.verdict == "INVALID"
    _assert_report_bounded(report)


def test_audit_mixed_in_bounds_extremes_compute_exactly() -> None:
    result, report, _elapsed = _audit(
        "2025-01-03,strategy,1e50,1e50,0,0,,,0\n",
        "2025-01-03,benchmark,1e-50,1e-50,0,0,,,0\n",
    )
    assert result.verdict in ("MATCH_DECLARED", "RECONCILED")
    assert report["reconciliation"]["max_abs_error"] == "0"
    _assert_report_bounded(report)


def test_audit_cross_span_residual_is_exact() -> None:
    result, report, _elapsed = _audit(
        "2025-01-03,strategy,1e50,1e-50,0,0,,,0\n",
        "2025-01-03,benchmark,0.01,0.01,0,0,,,0\n",
    )
    assert result.verdict == "INVALID"
    max_abs_error = report["reconciliation"]["max_abs_error"]
    assert max_abs_error is not None
    expected = Fraction(Decimal("1e50")) - Fraction(Decimal("1e-50"))
    assert Fraction(Decimal(max_abs_error)) == expected
    _assert_report_bounded(report)
```


## `tests/unit/test_decimal_math.py`
```
from datetime import date
from decimal import Decimal, ROUND_DOWN, localcontext
from pathlib import Path

import pytest

from basismatch import decimal_math
from basismatch.decimal_math import (
    TOLERANCE,
    arithmetic_sum,
    cumulative_series,
    geometric_cumulative,
    pair_normalized,
    parse_decimal,
    quantize_for_report,
    spread,
    within_tolerance,
)
from basismatch.models import NormalizedRow, NormalizedSeriesRow

BM_A_STRATEGY = [Decimal("0.0115"), Decimal("-0.0185"), Decimal("0.0315")]
BM_A_BENCHMARK = [Decimal("0.01"), Decimal("-0.02"), Decimal("0.03")]


def test_bm_a_geometric_cumulative_and_spread() -> None:
    # Book §§6.4, 6.5 and 10.2. Multiply the three growth factors and subtract one.
    strategy = geometric_cumulative(iter(BM_A_STRATEGY))
    benchmark = geometric_cumulative(iter(BM_A_BENCHMARK))
    assert strategy == Decimal("1.0115") * Decimal("0.9815") * Decimal("1.0315") - 1
    assert benchmark == Decimal("1.01") * Decimal("0.98") * Decimal("1.03") - 1
    assert strategy == Decimal("0.024060048375")
    assert benchmark == Decimal("0.019494")
    assert spread(strategy, benchmark) == strategy - benchmark == Decimal("0.004566048375")


def test_bm_a_arithmetic_sum_is_diagnostic() -> None:
    # Book §§6.4 and 10.2. The benchmark's signed period returns sum to 0.02.
    diagnostic = arithmetic_sum(iter(BM_A_BENCHMARK))
    assert diagnostic == Decimal("0.01") - Decimal("0.02") + Decimal("0.03")
    assert diagnostic == Decimal("0.02")
    assert diagnostic != geometric_cumulative(BM_A_BENCHMARK)


def test_bm_a_running_geometric_cumulative() -> None:
    # Book §§6.4 and 10.2. Apply the cumulative formula at each prefix.
    cumulative = cumulative_series(iter(BM_A_STRATEGY))
    assert cumulative == [
        Decimal("1.0115") - 1,
        Decimal("1.0115") * Decimal("0.9815") - 1,
        Decimal("1.0115") * Decimal("0.9815") * Decimal("1.0315") - 1,
    ]
    assert cumulative == [Decimal("0.0115"), Decimal("-0.00721275"), Decimal("0.024060048375")]


def test_empty_returns() -> None:
    # Book §6.4. The empty product is one and the empty sum is zero.
    assert geometric_cumulative([]) == Decimal(0)
    assert arithmetic_sum([]) == Decimal(0)
    assert cumulative_series([]) == []


def test_precision_is_local_and_28_digits() -> None:
    # Book §6.6. A 29-significant-digit sum rounds to 28 digits locally.
    value = Decimal("1.2345678901234567890123456789")
    with localcontext(prec=6, rounding=ROUND_DOWN) as caller:
        assert parse_decimal(str(value)) == value
        assert arithmetic_sum([value]) == Decimal("1.234567890123456789012345679")
        assert geometric_cumulative(BM_A_STRATEGY) == Decimal("0.024060048375")
        assert caller.prec == 6
        assert caller.rounding == ROUND_DOWN


def test_tolerance_boundary_in_both_directions() -> None:
    # Book §6.6. The absolute difference must be at most 1e-10.
    base = Decimal("0.01")
    boundary = base + Decimal("1e-10")
    outside = base + Decimal("1.1e-10")
    assert TOLERANCE == Decimal("1e-10")
    assert within_tolerance(base, boundary)
    assert within_tolerance(boundary, base)
    assert not within_tolerance(base, outside)
    assert not within_tolerance(outside, base)
    assert within_tolerance(base, base, tol=Decimal(0))


def test_negative_tolerance_is_invalid() -> None:
    with pytest.raises(ValueError, match="Tolerance must be non-negative"):
        within_tolerance(Decimal(0), Decimal(0), tol=Decimal("-1e-10"))


@pytest.mark.parametrize("extra_zeros", [27, 61])
def test_rr4_02_tolerance_keeps_deciding_digits(extra_zeros) -> None:
    base = Decimal("0.01")
    just_outside = Decimal("0.0100000001" + "0" * extra_zeros + "1")
    with localcontext(prec=6, rounding=ROUND_DOWN):
        assert not within_tolerance(base, just_outside)
        assert not within_tolerance(just_outside, base)


@pytest.mark.parametrize("value", ["2.0", 2, Decimal("2.00")])
def test_parse_decimal_accepts_supported_inputs(value: object) -> None:
    assert parse_decimal(value) == Decimal(2)


@pytest.mark.parametrize(
    "value", [True, 0.01, None, "", " \t", "1%", "invalid", "NaN", "sNaN", "Infinity", "-Infinity"]
)
def test_parse_decimal_rejects_invalid_values(value: object) -> None:
    # Book §6.6. Core inputs require finite decimals and exclude binary floats.
    with pytest.raises(ValueError):
        parse_decimal(value)


@pytest.mark.parametrize("calculate", [geometric_cumulative, arithmetic_sum, cumulative_series])
@pytest.mark.parametrize(
    "value", [Decimal("-1"), Decimal("-1.01"), Decimal("NaN"), Decimal("Infinity"), 0.01]
)
def test_return_calculations_fail_closed(calculate, value) -> None:
    # Book §6.6. Every period return must be finite and greater than -1.
    with pytest.raises(ValueError, match="Period return 2 must be a finite Decimal greater than -1"):
        calculate([Decimal("0.01"), value])


def test_invalid_scalar_inputs_fail_closed() -> None:
    with pytest.raises(ValueError, match="finite"):
        spread(Decimal(0), Decimal("NaN"))
    with pytest.raises(ValueError, match="finite"):
        within_tolerance(Decimal(0), Decimal(0), tol=Decimal("Infinity"))
    with pytest.raises(ValueError, match="finite"):
        quantize_for_report(Decimal("Infinity"))


def test_pair_normalized_rows() -> None:
    dates = [date(2025, 1, 3), date(2025, 1, 6)]
    strategy = [
        NormalizedSeriesRow(date=dates[0], period_return="0.02", cumulative_return="0.02"),
        NormalizedSeriesRow(date=dates[1], period_return="-0.01", cumulative_return="0.0098"),
    ]
    benchmark = [
        NormalizedSeriesRow(date=dates[0], period_return="0.01", cumulative_return="0.01"),
        NormalizedSeriesRow(date=dates[1], period_return="0.02", cumulative_return="0.0302"),
    ]
    # Book §§6.5 and 7.1. Each paired spread uses that date's cumulative returns.
    assert pair_normalized(strategy, benchmark) == [
        NormalizedRow(
            date=dates[0],
            strategy_return="0.02",
            benchmark_return="0.01",
            strategy_cumulative="0.02",
            benchmark_cumulative="0.01",
            active_spread=Decimal("0.02") - Decimal("0.01"),
        ),
        NormalizedRow(
            date=dates[1],
            strategy_return="-0.01",
            benchmark_return="0.02",
            strategy_cumulative="0.0098",
            benchmark_cumulative="0.0302",
            active_spread=Decimal("0.0098") - Decimal("0.0302"),
        ),
    ]


def test_pair_normalized_rejects_missing_date() -> None:
    # Book §5.4 requires equal date sets.
    row = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    with pytest.raises(ValueError, match="same length"):
        pair_normalized([row], [])


def test_pair_normalized_rejects_different_dates_at_equal_lengths() -> None:
    # Book §5.4 forbids silently intersecting dates. The benchmark side here
    # repeats one date, so since FIX-R3-01 the duplicate-date structure
    # error fires before the pairwise date comparison.
    first = NormalizedSeriesRow(date=date(2025, 1, 3), period_return="0", cumulative_return="0")
    second = NormalizedSeriesRow(date=date(2025, 1, 6), period_return="0", cumulative_return="0")
    with pytest.raises(ValueError, match="Duplicate date"):
        pair_normalized([first, second], [first, first])


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("0.02406004837500"), "0.024060048375"),
        (Decimal("0.0000000001"), "0.0000000001"),
        (Decimal("-1.2300E-12"), "-0.00000000000123"),
        (Decimal("1.2345678901234567890123456789012300"), "1.23456789012345678901234567890123"),
        (Decimal("1E+3"), "1000"),
        (Decimal("-0.000"), "0"),
    ],
)
def test_quantize_for_report_preserves_precision(value: Decimal, expected: str) -> None:
    # Book §6.6. Report strings preserve the original decimal precision.
    serialized = quantize_for_report(value)
    assert serialized == expected
    assert Decimal(serialized) == value
    assert quantize_for_report(Decimal(serialized)) == serialized


def test_core_contains_no_float_call() -> None:
    # Implementation plan §4.3 and task T003 require a source scan.
    source = Path(decimal_math.__file__).read_text(encoding="utf-8")
    assert "float(" not in source
```


## `tests/unit/test_dividends.py`
```
"""Verify beginning-NAV dividend and withholding formulas from book §6.1."""

from decimal import Decimal, localcontext
from pathlib import Path

import pytest

from basismatch import dividends
from basismatch.dividends import (
    MissingEvidenceError,
    ReconstructionError,
    check_reconstruction,
    dividend_contribution,
    dividend_stages,
    normalized_local_return,
    reconstruct_local_return,
)
from basismatch.models import FeeBasis, ReturnBasis
from basismatch.presets import load_preset

D = Decimal


@pytest.mark.parametrize("dividend", [D("0.004"), None])
def test_price_basis_ignores_dividends(dividend: Decimal | None) -> None:
    # Book §6.1 uses the price return alone.
    assert dividend_contribution("price", dividend, None) == D("0")


def test_gross_total_includes_full_dividend() -> None:
    # Book §6.1 gives gross total return as p + d.
    price, dividend = D("0.01"), D("0.004")
    assert price + dividend_contribution("gross_total", dividend, None) == price + dividend
    assert price + dividend == D("0.014")


@pytest.mark.parametrize(
    ("rate", "expected"),
    [(D("0.30"), D("0.0128")), (D("0"), D("0.014")), (D("1"), D("0.01"))],
)
def test_net_total_subtracts_withholding(rate: Decimal, expected: Decimal) -> None:
    # Book §6.1 gives net total return as p + d * (1 - w).
    price, dividend = D("0.01"), D("0.004")
    assert price + dividend_contribution("net_total", dividend, rate) == (
        price + dividend * (D("1") - rate)
    ) == expected


def test_bm_b_reconstructs_both_series_and_normalizes_strategy_to_benchmark() -> None:
    preset = load_preset("BM-B")
    strategy, benchmark = preset.bundle.series_inputs()
    target = preset.contract.to_audit_target()

    # Book §6.1 gives p + 0.004 and p + 0.004 * (1 - 0.30), respectively.
    for series in (strategy, benchmark):
        assert [reconstruct_local_return(row, series.contract) for row in series.rows] == [
            row.period_return for row in series.rows
        ]
        assert check_reconstruction(series.rows, series.contract) == D("0")
    assert [normalized_local_return(row, strategy.contract, target) for row in strategy.rows] == [
        row.period_return for row in benchmark.rows
    ] == [D("0.0128"), D("-0.0172"), D("0.0328")]


def test_bm_a_adds_dividends_to_benchmark_and_preserves_strategy_identity() -> None:
    preset = load_preset("BM-A")
    strategy, benchmark = preset.bundle.series_inputs()
    target = preset.contract.to_audit_target()

    # Book §10.2 provides p = 0.010 and d = 0.002. With zero tax,
    # book §6.1 gives the same gross and net total returns.
    expected = D("0.010") + D("0.002")
    assert dividend_stages(benchmark.rows[0], benchmark.contract, target) == (expected, expected)
    assert expected == D("0.012")

    row = strategy.rows[0].model_copy(
        update={
            "price_return": None,
            "gross_dividend_yield": None,
            "withholding_tax_rate": None,
            "fee_drag": None,
        }
    )
    assert dividend_stages(row, strategy.contract, target) == (row.period_return, row.period_return)


def test_bm_g_isolates_withholding_in_second_stage() -> None:
    preset = load_preset("BM-G")
    strategy, _ = preset.bundle.series_inputs()
    row = strategy.rows[0]
    target = preset.contract.to_audit_target().model_copy(update={"return_basis": "gross_total"})

    # Book §§6.1, 6.2 and 6.5 keep source fees through both dividend steps.
    price, dividend, rate, fee = D("0.010"), D("0.003"), D("0.25"), D("0.0008")
    stage_a, stage_b = dividend_stages(row, strategy.contract, target)
    assert stage_a == price + dividend - dividend * rate - fee == row.period_return == D("0.01145")
    assert stage_b == price + dividend - fee == D("0.0122")
    assert stage_b - stage_a == dividend * rate == D("0.00075")


@pytest.mark.parametrize(
    ("basis", "dividend", "rate", "field"),
    [
        ("gross_total", None, None, "gross_dividend_yield"),
        ("net_total", None, None, "gross_dividend_yield"),
        ("net_total", D("0.004"), None, "withholding_tax_rate"),
    ],
)
def test_dividend_contribution_requires_basis_components(
    basis: ReturnBasis, dividend: Decimal | None, rate: Decimal | None, field: str
) -> None:
    with pytest.raises(MissingEvidenceError) as exc:
        dividend_contribution(basis, dividend, rate)
    assert exc.value.field == field


@pytest.mark.parametrize("rate", [D("-0.01"), D("1.01"), D("NaN"), D("Infinity")])
def test_contribution_rejects_invalid_withholding_even_for_price(rate: Decimal) -> None:
    # Book §6.6 requires finite withholding rates in [0, 1].
    with pytest.raises(ValueError, match="withholding_tax_rate"):
        dividend_contribution("price", None, rate)


@pytest.mark.parametrize("field", ["price_return", "fee_drag"])
def test_reconstruction_propagates_missing_evidence(field: str) -> None:
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    row = strategy.rows[0].model_copy(update={field: None})
    with pytest.raises(MissingEvidenceError) as exc:
        check_reconstruction([row], strategy.contract)
    assert exc.value.field == field


@pytest.mark.parametrize("difference", [D("0.001"), D("2e-10"), D("-2e-10")])
def test_reconstruction_reports_contradiction(difference: Decimal) -> None:
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    first, row, *_ = strategy.rows
    tampered = row.model_copy(update={"period_return": row.period_return + difference})
    with pytest.raises(ReconstructionError) as exc:
        check_reconstruction([first, tampered], strategy.contract)
    assert exc.value.date == row.date
    assert exc.value.error == abs(difference)
    assert str(exc.value) == "Reconstructed return differs from period_return beyond tolerance."


def test_reconstruction_accepts_tolerance_boundary_and_returns_maximum() -> None:
    # Book §6.6 sets the absolute tolerance at 1e-10 in return units.
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    first, second, third = strategy.rows
    boundary = second.model_copy(update={"period_return": second.period_return - D("1e-10")})
    assert check_reconstruction([first, boundary, third], strategy.contract) == D("1e-10")


def test_reconstruction_error_tracks_maximum_and_earliest_contradiction() -> None:
    strategy, _ = load_preset("BM-E").bundle.series_inputs()
    first, second, third = strategy.rows
    first.period_return += D("0.001")
    second.period_return -= D("0.02")
    third.price_return = None

    with pytest.raises(ReconstructionError) as exc:
        check_reconstruction([third, second, first], strategy.contract)

    assert exc.value.date == first.date
    assert exc.value.max_error == D("0.02")


@pytest.mark.parametrize(
    ("source_fee", "target_fee", "reported", "expected"),
    [("gross", "net", D("0.012"), D("0.0115")), ("net", "gross", D("0.0115"), D("0.012"))],
)
def test_normalization_converts_fees_on_matching_dividend_bases(
    source_fee: FeeBasis, target_fee: FeeBasis, reported: Decimal, expected: Decimal
) -> None:
    from_preset = load_preset("BM-A")
    strategy, _ = from_preset.bundle.series_inputs()
    row = strategy.rows[0].model_copy(update={"period_return": reported, "price_return": None})
    contract = strategy.contract.model_copy(update={"fee_basis": source_fee})
    target = from_preset.contract.to_audit_target().model_copy(update={"fee_basis": target_fee})

    # Book §6.2 applies the 0.0005 beginning-NAV fee drag only at a net basis.
    assert normalized_local_return(row, contract, target) == expected
    with pytest.raises(MissingEvidenceError) as exc:
        normalized_local_return(row.model_copy(update={"fee_drag": None}), contract, target)
    assert exc.value.field == "fee_drag"


def test_reconstruction_uses_book_precision_under_another_decimal_context() -> None:
    _, benchmark = load_preset("BM-B").bundle.series_inputs()
    with localcontext() as context:
        context.prec = 2
        assert check_reconstruction(benchmark.rows, benchmark.contract) == D("0")


def test_dividends_source_has_no_float_conversion() -> None:
    assert "float(" not in Path(dividends.__file__).read_text(encoding="utf-8")
```


## `tests/unit/test_fees.py`
```
from decimal import Decimal

import pytest

from basismatch.dividends import MissingEvidenceError
from basismatch.fees import apply_fee_stage, fee_amount
from basismatch.presets import load_preset


@pytest.fixture
def benchmark_and_target():
    bundle = load_preset("BM-D").bundle
    return bundle.benchmark_rows[0], bundle.contract.series.benchmark, bundle.contract.to_audit_target()


def test_gross_to_net_subtracts_fee_drag(benchmark_and_target):
    row, contract, target = benchmark_and_target
    assert fee_amount("gross", row) == Decimal(0)
    assert fee_amount("net", row) == Decimal("0.0006")
    assert apply_fee_stage(row.period_return, row, contract, target) == Decimal("0.0134")


def test_net_to_gross_adds_fee_drag(benchmark_and_target):
    row, contract, target = benchmark_and_target
    contract.fee_basis = "net"
    target.fee_basis = "gross"
    assert apply_fee_stage(Decimal("0.0134"), row, contract, target) == Decimal("0.014")


@pytest.mark.parametrize("basis", ["net", "gross"])
def test_same_fee_basis_does_not_require_drag(benchmark_and_target, basis):
    row, contract, target = benchmark_and_target
    row.fee_drag = None
    contract.fee_basis = target.fee_basis = basis
    assert apply_fee_stage(row.period_return, row, contract, target) == row.period_return


def test_fee_transformation_requires_drag(benchmark_and_target):
    row, contract, target = benchmark_and_target
    row.fee_drag = None
    with pytest.raises(MissingEvidenceError, match="^fee_drag$"):
        apply_fee_stage(row.period_return, row, contract, target)


def test_fee_amount_rejects_negative_drag(benchmark_and_target):
    row, _, _ = benchmark_and_target
    row = row.model_copy(update={"fee_drag": Decimal("-0.001")})
    with pytest.raises(ValueError, match="fee_drag"):
        fee_amount("net", row)
```
