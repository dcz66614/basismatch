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
