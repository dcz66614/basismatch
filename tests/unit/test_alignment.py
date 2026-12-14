"""Date coverage and row limits from project book §§4.3 and 5.4."""

from datetime import date, timedelta

import pytest

from basismatch.alignment import AlignmentResult, check_exact_date_sets
from basismatch.models import ReturnRow, SeriesId
from basismatch.validation import InvalidInputError

_START = date(2025, 1, 1)


def _rows(series_id: SeriesId, offsets: list[int] | range) -> list[ReturnRow]:
    return [
        ReturnRow(date=_START + timedelta(days=offset), series_id=series_id, period_return=0)
        for offset in offsets
    ]


def test_exact_date_sets():
    assert check_exact_date_sets(_rows("strategy", [0, 3]), _rows("benchmark", [0, 3])) == (
        AlignmentResult(True, [], [], _START, date(2025, 1, 4), 2, 2)
    )


def test_unequal_date_sets_keep_full_coverage_details():
    result = check_exact_date_sets(_rows("strategy", [0, 1, 3]), _rows("benchmark", [1, 2]))

    assert result == AlignmentResult(
        ok=False,
        strategy_only=[_START, date(2025, 1, 4)],
        benchmark_only=[date(2025, 1, 3)],
        first_date=_START,
        last_date=date(2025, 1, 4),
        strategy_count=3,
        benchmark_count=2,
    )


@pytest.mark.parametrize(
    ("offsets", "message"),
    [([], "empty"), ([0, 0], "Duplicate date"), ([1, 0], "strictly increasing")],
)
@pytest.mark.parametrize("series_id", ["strategy", "benchmark"])
def test_invalid_date_sequence_raises(offsets, message, series_id):
    strategy_rows = _rows("strategy", offsets if series_id == "strategy" else [0])
    benchmark_rows = _rows("benchmark", offsets if series_id == "benchmark" else [0])

    with pytest.raises(InvalidInputError, match=message):
        check_exact_date_sets(strategy_rows, benchmark_rows)


def test_row_limit_is_inclusive_and_applies_to_each_series():
    strategy_rows = _rows("strategy", range(20_000))
    benchmark_rows = _rows("benchmark", range(20_000))
    assert check_exact_date_sets(strategy_rows, benchmark_rows).ok

    for rows, series_id in ((strategy_rows, "strategy"), (benchmark_rows, "benchmark")):
        rows.append(_rows(series_id, [20_000])[0])
        with pytest.raises(InvalidInputError, match=f"{series_id} series exceeds the 20,000-row limit"):
            check_exact_date_sets(strategy_rows, benchmark_rows)
        rows.pop()
