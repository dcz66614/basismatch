"""Deterministic Decimal arithmetic for return contracts.

Book §7.2 specifies list[NormalizedSeriesRow] for normalize_series because
a single series can supply only its own values. The audit module uses
pair_normalized to produce list[NormalizedRow] from the two series.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Context, Decimal, DecimalException, Inexact, getcontext, localcontext
from math import prod

from pydantic import TypeAdapter

from .models import NormalizedRow, NormalizedSeriesRow, SeriesId, _parse_decimal, json_revalidated

TOLERANCE = Decimal("1e-10")
_DECIMAL_CONTEXT = Context(prec=28)
_RESIDUAL_CONTEXT = Context(prec=60, Emax=999999999, Emin=-999999999)
_MAX_RESIDUAL_PRECISION = 300
_MAX_FIXED_POINT_LENGTH = 120
_ZERO = Decimal(0)
_ONE = Decimal(1)


@contextmanager
def _math_context() -> Iterator[None]:
    with localcontext(_DECIMAL_CONTEXT):
        try:
            yield
        except DecimalException as exc:
            raise ValueError("Arithmetic failed in the 28-digit Decimal context") from exc


def parse_decimal(value: object) -> Decimal:
    """Parse a finite decimal string, integer, or Decimal without rounding."""
    # Computed Decimals can exceed input bounds. Strings and integers go
    # through the bounded input parser.
    if isinstance(value, Decimal) and value.is_finite():
        return value
    with _math_context():
        return _parse_decimal(value)


def _subtract(first: Decimal, second: Decimal) -> Decimal:
    if getcontext().prec != _DECIMAL_CONTEXT.prec:
        with _math_context():
            return first - second
    # An explicit context also isolates rounding, traps, and flags from the caller.
    try:
        return _DECIMAL_CONTEXT.copy().subtract(first, second)
    except DecimalException as exc:
        raise ValueError("Arithmetic failed in the 28-digit Decimal context") from exc


def exact_difference(first: Decimal, second: Decimal) -> Decimal:
    """Subtract exactly or raise ValueError if the residual exceeds supported precision."""
    if first == second:
        return _ZERO
    if first.is_zero():
        return second.copy_negate()
    if second.is_zero():
        return first
    with localcontext(_RESIDUAL_CONTEXT) as context:
        try:
            if first.is_finite() and second.is_finite():
                least_place = min(first.as_tuple().exponent, second.as_tuple().exponent)
                most_place = max(first.adjusted(), second.adjusted())
                span = most_place - least_place + 2
                # Bounded inputs need at most 202 digits including a carry.
                # Reconstruction can add places, but rounding could hide a
                # residual just outside the inclusive tolerance.
                if span > _MAX_RESIDUAL_PRECISION:
                    raise ValueError("Decimal residual span exceeds the supported precision")
                context.prec = max(span, context.prec)
                context.traps[Inexact] = True  # Exponent limits can also cause rounding.
            return first - second
        except DecimalException as exc:
            raise ValueError("Arithmetic failed while calculating a Decimal residual") from exc


def _absolute_residual(first: Decimal, second: Decimal) -> Decimal:
    return exact_difference(first, second).copy_abs()


def within_tolerance(a: Decimal, b: Decimal, tol: Decimal = TOLERANCE) -> bool:
    """Compare the absolute difference to the inclusive tolerance in book §6.6."""
    first = parse_decimal(a)
    second = parse_decimal(b)
    limit = parse_decimal(tol)
    if limit < _ZERO:
        raise ValueError("Tolerance must be non-negative")
    return _absolute_residual(first, second) <= limit


def _period_returns(returns: Iterable[Decimal]) -> Iterator[Decimal]:
    if isinstance(returns, (str, bytes, bytearray)):
        raise ValueError("Expected an iterable of Decimal period returns")
    try:
        values = iter(returns)
    except TypeError as exc:
        raise ValueError("Expected an iterable of Decimal period returns") from exc
    for index, value in enumerate(values, start=1):
        if not isinstance(value, Decimal) or not value.is_finite() or value <= -_ONE:
            raise ValueError(f"Period return {index} must be a finite Decimal greater than -1")
        yield value


def _growth_factors(returns: Iterable[Decimal]) -> Iterator[Decimal]:
    for period_return in _period_returns(returns):
        yield _ONE + period_return


def geometric_cumulative(returns: Iterable[Decimal]) -> Decimal:
    """Compute the product of one plus each period return, minus one (book §6.4)."""
    with _math_context():
        return prod(_growth_factors(returns), start=_ONE) - _ONE


def arithmetic_sum(returns: Iterable[Decimal]) -> Decimal:
    """Sum period returns for diagnostics. This is not a cumulative investment return."""
    with _math_context():
        return sum(_period_returns(returns), _ZERO)


def cumulative_series(returns: Iterable[Decimal]) -> list[Decimal]:
    """Compute the geometric cumulative return through each successive period."""
    with _math_context():
        cumulative = []
        product = _ONE
        for factor in _growth_factors(returns):
            product *= factor
            cumulative.append(product - _ONE)
        return cumulative


def spread(strategy_cumulative: Decimal, benchmark_cumulative: Decimal) -> Decimal:
    """Subtract the benchmark cumulative return from the strategy cumulative return."""
    strategy = parse_decimal(strategy_cumulative)
    benchmark = parse_decimal(benchmark_cumulative)
    return _subtract(strategy, benchmark)


def quantize_for_report(value: Decimal) -> str:
    """Render zero as '0' and use trimmed fixed point up to 120 characters.

    Use exact scientific notation for longer fixed-point renderings, keeping
    every significant digit without expanding the exponent into zeros.
    """
    number = parse_decimal(value)
    if number.is_zero():
        return "0"
    sign, digits, _ = number.as_tuple()
    prefix = "-" if sign else ""
    coefficient = "".join(map(str, digits)).rstrip("0")
    adjusted = number.adjusted()
    point = adjusted + 1
    fixed_length = len(prefix) + max(point, 1)
    if point < len(coefficient):
        fixed_length += 1 + len(coefficient) - point
    if fixed_length > _MAX_FIXED_POINT_LENGTH:
        mantissa = coefficient[0]
        if len(coefficient) > 1:
            mantissa += "." + coefficient[1:]
        return f"{prefix}{mantissa}E{adjusted:+d}"
    if point <= 0:
        return f"{prefix}0.{'0' * -point}{coefficient}"
    if point < len(coefficient):
        return f"{prefix}{coefficient[:point]}.{coefficient[point:]}"
    return prefix + coefficient.ljust(point, "0")


def _revalidate_normalized_row(
    row: NormalizedSeriesRow, side: SeriesId, index: int
) -> NormalizedSeriesRow:
    try:
        row = json_revalidated(NormalizedSeriesRow, row)
    except ValueError as exc:
        raise ValueError(f"Invalid {side} row at position {index}: {exc}") from None
    if not row.period_return.is_finite() or not row.cumulative_return.is_finite():
        raise ValueError(f"Invalid {side} row at position {index}: returns must be finite")
    return row


_NORMALIZED_ROWS_ADAPTER = TypeAdapter(list[NormalizedSeriesRow])


def _revalidate_normalized_rows(
    rows: list[NormalizedSeriesRow], side: SeriesId
) -> list[NormalizedSeriesRow]:
    """JSON round trip for a whole row list, with per-row error location.

    The list-level round trip strips subclass lies exactly like the per-row
    one; on failure it falls back to per-row validation so the error still
    names the offending position.
    """
    try:
        checked = _NORMALIZED_ROWS_ADAPTER.validate_json(
            _NORMALIZED_ROWS_ADAPTER.dump_json(rows)
        )
    except Exception:
        return [
            _revalidate_normalized_row(row, side, index)
            for index, row in enumerate(rows, start=1)
        ]
    for index, row in enumerate(checked, start=1):
        if not row.period_return.is_finite() or not row.cumulative_return.is_finite():
            raise ValueError(f"Invalid {side} row at position {index}: returns must be finite")
    return checked


def _validate_normalized_side(rows: list[NormalizedSeriesRow], side: SeriesId) -> None:
    """Enforce §5.4 dates and §6.4 cumulative consistency on one side.

    Kept local to this module: ``validation`` imports ``decimal_math``, so
    importing the validation helpers here would be circular. Ordinals come
    from the base ``date.toordinal`` so a date subclass cannot misreport
    order, mirroring ``models.check_date_uniqueness_and_order``.
    """
    seen_ordinals: set[int] = set()
    previous_ordinal: int | None = None
    for index, row in enumerate(rows, start=1):
        ordinal = date.toordinal(row.date)
        if ordinal in seen_ordinals:
            raise ValueError(f"Duplicate date in the {side} normalized series at row {index}")
        if previous_ordinal is not None and ordinal <= previous_ordinal:
            raise ValueError(
                f"Dates must be strictly increasing in the {side} normalized series "
                f"at row {index}"
            )
        seen_ordinals.add(ordinal)
        previous_ordinal = ordinal
    try:
        expected_cumulatives = cumulative_series(row.period_return for row in rows)
    except ValueError as exc:
        raise ValueError(f"Invalid {side} normalized series: {exc}") from exc
    for index, (row, expected) in enumerate(
        zip(rows, expected_cumulatives, strict=True), start=1
    ):
        if row.cumulative_return != expected and not within_tolerance(
            row.cumulative_return, expected
        ):
            raise ValueError(
                f"Cumulative return in the {side} normalized series at row {index} "
                "is inconsistent with its period returns"
            )


def pair_normalized(
    strategy_rows: list[NormalizedSeriesRow], benchmark_rows: list[NormalizedSeriesRow]
) -> list[NormalizedRow]:
    """Pair rows on matching dates in order, as required by book §5.4.

    Both sides must be non-empty, with dates unique and strictly increasing
    and cumulative returns equal to the geometric compounding of their
    period returns; the two sides must then carry identical dates row by
    row.
    """
    if not isinstance(strategy_rows, list) or not isinstance(benchmark_rows, list):
        raise ValueError("Expected two lists of normalized series rows")
    if not strategy_rows and not benchmark_rows:
        raise ValueError("Normalized series must not be empty")
    if len(strategy_rows) != len(benchmark_rows):
        raise ValueError("Normalized series must have the same length")
    for index, (strategy, benchmark) in enumerate(
        zip(strategy_rows, benchmark_rows, strict=True), start=1
    ):
        if not isinstance(strategy, NormalizedSeriesRow) or not isinstance(
            benchmark, NormalizedSeriesRow
        ):
            raise ValueError(f"Expected normalized series rows at position {index}")
    strategy_rows = _revalidate_normalized_rows(strategy_rows, "strategy")
    benchmark_rows = _revalidate_normalized_rows(benchmark_rows, "benchmark")
    _validate_normalized_side(strategy_rows, "strategy")
    _validate_normalized_side(benchmark_rows, "benchmark")

    paired_rows = []
    with _math_context():
        for index, (strategy, benchmark) in enumerate(
            zip(strategy_rows, benchmark_rows, strict=True), start=1
        ):
            row_date = strategy.date
            if row_date != benchmark.date:
                raise ValueError(f"Normalized series date mismatch at row {index}")
            strategy_cumulative = strategy.cumulative_return
            benchmark_cumulative = benchmark.cumulative_return
            paired_rows.append(
                NormalizedRow(
                    date=row_date,
                    strategy_return=strategy.period_return,
                    benchmark_return=benchmark.period_return,
                    strategy_cumulative=strategy_cumulative,
                    benchmark_cumulative=benchmark_cumulative,
                    active_spread=strategy_cumulative - benchmark_cumulative,
                )
            )
    return paired_rows
