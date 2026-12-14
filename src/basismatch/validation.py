"""Enforce book §6.6 at the §7.2 entry points and check audit structure."""

from collections.abc import Mapping, Sequence
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .decimal_math import arithmetic_sum, geometric_cumulative, within_tolerance
from .models import (
    AuditBundle,
    AuditTarget,
    ReturnRow,
    SeriesContract,
    SeriesId,
    SeriesInput,
    check_date_uniqueness_and_order,
    contract_validation_issues,
    json_revalidated,
)

_MAX_SERIES_ROWS = 20_000
_Model = TypeVar("_Model", bound=BaseModel)


class InvalidInputError(ValueError):
    """The input violates a structural requirement."""


class UnknownMetadataError(ValueError):
    """A declaration needed to assess comparability is missing."""

    def __init__(self, message: str, *, fields: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.fields = fields


def _revalidate_model(model: type[_Model], instance: _Model) -> _Model:
    try:
        return json_revalidated(model, instance)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from None


def _validate_model(model: type[_Model], data: object) -> _Model:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        detail = "; ".join(
            f"{'.'.join(map(str, location)) or 'root'} ({kind})"
            for location, kind in contract_validation_issues(exc)
        )
    except Exception:
        detail = "root (validation_error)"
    raise InvalidInputError(f"Invalid {model.__name__}: {detail}") from None


def revalidate_bundle(bundle: AuditBundle) -> AuditBundle:
    return _revalidate_model(AuditBundle, bundle)


def revalidate_series_input(series: SeriesInput) -> SeriesInput:
    return _revalidate_model(SeriesInput, series)


def revalidate_series_args(
    rows: Sequence[ReturnRow | Mapping[str, object]], contract: SeriesContract
) -> SeriesInput:
    if not isinstance(contract, SeriesContract):
        raise InvalidInputError("Expected a SeriesContract instance.")
    # Parse row mappings as before, then recheck any existing nested models.
    series = _validate_model(SeriesInput, {"rows": rows, "contract": contract})
    return revalidate_series_input(series)


def revalidate_target(target: AuditTarget) -> AuditTarget:
    return _revalidate_model(AuditTarget, target)


def validate_series_size(count: int, series_id: SeriesId) -> None:
    if count == 0:
        raise InvalidInputError(f"The {series_id} series is empty.")
    if count > _MAX_SERIES_ROWS:
        raise InvalidInputError(f"The {series_id} series exceeds the 20,000-row limit.")


def _validate_series_rows(rows: Sequence[ReturnRow], series_id: SeriesId) -> None:
    validate_series_size(len(rows), series_id)
    try:
        check_date_uniqueness_and_order(rows)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc


def validate_series_input_structure(
    series: SeriesInput, expected_series_id: SeriesId | None = None
) -> SeriesId:
    """Enforce the §5.4 structure of one series: single identity, size, dates.

    ``check_date_uniqueness_and_order`` groups by series_id, so mixed rows
    pass it; the single-identity rule is therefore checked explicitly here.
    Returns the series identity found.
    """
    rows = series.rows
    if not rows:
        side = f"The {expected_series_id} series" if expected_series_id else "The series"
        raise InvalidInputError(f"{side} is empty.")
    series_id = rows[0].series_id
    if any(row.series_id != series_id for row in rows):
        raise InvalidInputError(
            "The series mixes strategy and benchmark rows; "
            "one series must contain a single series_id."
        )
    if expected_series_id is not None and series_id != expected_series_id:
        raise InvalidInputError(
            f"The {expected_series_id} input must contain only {expected_series_id} rows, "
            f"but it contains {series_id} rows."
        )
    _validate_series_rows(rows, series_id)
    return series_id


def validate_bundle_structure(bundle: AuditBundle) -> None:
    """Check both series for structural errors before checking key metadata."""
    _validate_series_rows(bundle.strategy_rows, "strategy")
    _validate_series_rows(bundle.benchmark_rows, "benchmark")
    for series_id in ("strategy", "benchmark"):
        contract = getattr(bundle.contract.series, series_id)
        if contract.currency != bundle.contract.base_currency and contract.fx_fixing is None:
            raise UnknownMetadataError(
                f"The {series_id} series requires fx_fixing for a non-base currency."
            )


def check_reported_cumulative(contract: SeriesContract, rows: Sequence[ReturnRow]) -> list[str]:
    """Compare the source cumulative with the two calculations in book §6.4."""
    reported = contract.reported_cumulative_return
    method = contract.reported_cumulative_method
    if reported is None and method is None:
        return []
    if reported is None or method is None:
        return ["Incomplete reported-cumulative metadata."]

    period_returns = [row.period_return for row in rows]
    matches_geometric = within_tolerance(reported, geometric_cumulative(period_returns))
    matches_arithmetic = within_tolerance(reported, arithmetic_sum(period_returns))
    if method == "arithmetic_sum" and matches_arithmetic:
        return [
            "The source cumulative used an arithmetic sum. Geometric recomputation is used instead."
        ]
    if method == "geometric" and matches_geometric:
        return []
    if matches_geometric or matches_arithmetic:
        return ["reported_cumulative_return contradicts reported_cumulative_method."]
    return ["The reported cumulative return is inconsistent with the period returns."]
