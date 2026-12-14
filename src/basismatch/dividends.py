"""Normalize local dividend and withholding treatment under book §6.1.

The model approximates ex-date reinvestment within the period using cash
dividends as a fraction of beginning NAV. It does not recompute an official
index.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from .decimal_math import TOLERANCE, _absolute_residual, _math_context
from .models import AuditTarget, FeeBasis, ReturnBasis, ReturnRow, SeriesContract, SeriesInput

_ZERO = Decimal(0)
_ONE = Decimal(1)


class MissingEvidenceError(ValueError):
    """A required return component is missing."""

    def __init__(self, field: str) -> None:
        self.field = field
        super().__init__(field)


class ReconstructionError(ValueError):
    """The reconstructed return exceeds the absolute tolerance."""

    def __init__(self, date: date, error: Decimal, max_error: Decimal) -> None:
        self.date = date
        self.error = error
        self.max_error = max_error
        super().__init__("Reconstructed return differs from period_return beyond tolerance.")


def _require(value: Decimal | None, field: str) -> Decimal:
    if value is None:
        raise MissingEvidenceError(field)
    return value


def _fee_contribution(basis: FeeBasis, fee_drag: Decimal | None) -> Decimal:
    if basis == "net":
        return _require(fee_drag, "fee_drag")
    return _ZERO


def dividend_contribution(
    basis: ReturnBasis,
    gross_dividend_yield: Decimal | None,
    withholding_tax_rate: Decimal | None,
) -> Decimal:
    """Compute the beginning-NAV dividend contribution under book §6.1."""
    if withholding_tax_rate is not None and (
        not isinstance(withholding_tax_rate, Decimal)
        or not withholding_tax_rate.is_finite()
        or not _ZERO <= withholding_tax_rate <= _ONE
    ):
        raise ValueError("withholding_tax_rate must be finite and in [0, 1]")
    contribution = gross_level_contribution(basis, gross_dividend_yield)
    if basis == "net_total":
        rate = _require(withholding_tax_rate, "withholding_tax_rate")
        with _math_context():
            return contribution * (_ONE - rate)
    return contribution


def gross_level_contribution(target_basis: ReturnBasis, d: Decimal | None) -> Decimal:
    """Include the full dividend yield for either total-return basis."""
    if target_basis == "price":
        return _ZERO
    return _require(d, "gross_dividend_yield")


def reconstruct_local_return(row: ReturnRow, contract: SeriesContract) -> Decimal:
    """Rebuild the local return at the source dividend and fee bases."""
    price = _require(row.price_return, "price_return")
    dividend = dividend_contribution(
        contract.return_basis, row.gross_dividend_yield, row.withholding_tax_rate
    )
    fee = _fee_contribution(contract.fee_basis, row.fee_drag)
    with _math_context():
        return price + dividend - fee


def check_reconstruction(rows: Iterable[ReturnRow], contract: SeriesContract) -> Decimal:
    """Return the largest absolute error within the inclusive book §6.6 tolerance."""
    max_abs_error, missing = _scan_reconstruction(rows, contract)
    if missing is not None:
        raise missing
    return max_abs_error if max_abs_error is not None else _ZERO


def _scan_reconstruction(
    rows: Iterable[ReturnRow], contract: SeriesContract
) -> tuple[Decimal | None, MissingEvidenceError | None]:
    """Check every reconstructible row and record whether any evidence is missing."""
    max_abs_error = None
    first_missing = None
    first_date = None
    first_error = _ZERO
    for row in rows:
        try:
            reconstructed = reconstruct_local_return(row, contract)
        except MissingEvidenceError as exc:
            if first_missing is None:
                first_missing = exc
            continue
        error = _absolute_residual(reconstructed, row.period_return)
        if max_abs_error is None or error > max_abs_error:
            max_abs_error = error
        if error > TOLERANCE and (first_date is None or row.date < first_date):
            first_date, first_error = row.date, error
    if first_date is not None:
        raise ReconstructionError(first_date, first_error, max_abs_error)
    return max_abs_error, first_missing


def _max_reconstruction_error(strategy: SeriesInput, benchmark: SeriesInput) -> Decimal | None:
    """Return the report diagnostic, including contradictions from either series."""
    checked = []
    for series in (strategy, benchmark):
        try:
            error, _ = _scan_reconstruction(series.rows, series.contract)
        except ReconstructionError as exc:
            error = exc.max_error
        except ValueError:
            # This diagnostic runs after the verdict is fixed and cannot change it.
            continue
        if error is not None:
            checked.append(error)
    return max(checked, default=None)


def dividend_stages(
    row: ReturnRow, contract: SeriesContract, target: AuditTarget
) -> tuple[Decimal, Decimal]:
    """Compute the dividend and withholding steps in book §6.5 order.

    Stage A moves dividend inclusion to the target gross level while keeping
    source tax treatment. Stage B applies target tax treatment, so their
    difference isolates withholding. Both local returns retain source fees.
    """
    source_basis = contract.return_basis
    target_basis = target.return_basis
    if source_basis == target_basis:
        period_return = row.period_return
        return period_return, period_return

    price = _require(row.price_return, "price_return")
    fee_source = _fee_contribution(contract.fee_basis, row.fee_drag)
    d = row.gross_dividend_yield
    w = row.withholding_tax_rate
    dividend_target = dividend_contribution(target_basis, d, w)
    with _math_context():
        tax_source = _ZERO
        if source_basis == "net_total":
            tax_source = _require(d, "gross_dividend_yield") * _require(w, "withholding_tax_rate")
        gross_target = (
            gross_level_contribution(target_basis, d)
            if target_basis == "net_total"
            else dividend_target
        )
        stage_a = price + gross_target - tax_source - fee_source
        stage_b = price + dividend_target - fee_source
    return stage_a, stage_b


def normalized_local_return(
    row: ReturnRow, contract: SeriesContract, target: AuditTarget
) -> Decimal:
    """Apply target dividend, withholding, and fee treatment in local currency."""
    _, stage_b = dividend_stages(row, contract, target)
    fee_source = _fee_contribution(contract.fee_basis, row.fee_drag)
    fee_target = _fee_contribution(target.fee_basis, row.fee_drag)
    with _math_context():
        return stage_b - (fee_target - fee_source)
