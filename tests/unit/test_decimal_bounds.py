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
