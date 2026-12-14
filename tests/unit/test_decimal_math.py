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
