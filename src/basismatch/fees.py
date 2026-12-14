"""Apply beginning-NAV fee drag under book §6.2."""

from decimal import Decimal

from .decimal_math import _math_context
from .dividends import MissingEvidenceError
from .models import AuditTarget, FeeBasis, ReturnRow, SeriesContract

_ZERO = Decimal(0)


def _validate_fee_drag(drag: Decimal | None) -> None:
    if drag is not None and (not isinstance(drag, Decimal) or not drag.is_finite() or drag < _ZERO):
        raise ValueError("fee_drag must be a finite non-negative Decimal")


def fee_amount(basis: FeeBasis, row: ReturnRow) -> Decimal:
    """Return the fee drag included in a return on the given basis."""
    drag = row.fee_drag
    _validate_fee_drag(drag)
    if basis == "gross":
        return _ZERO
    if drag is None:
        raise MissingEvidenceError("fee_drag")
    return drag


def apply_fee_stage(
    stage_b_return: Decimal, row: ReturnRow, contract: SeriesContract, target: AuditTarget
) -> Decimal:
    """Remove the source fee treatment and apply the target fee treatment."""
    source_basis = contract.fee_basis
    target_basis = target.fee_basis
    if source_basis == target_basis:
        return stage_b_return

    drag = row.fee_drag
    _validate_fee_drag(drag)
    if drag is None:
        raise MissingEvidenceError("fee_drag")
    target_fee = _ZERO if target_basis == "gross" else drag
    source_fee = _ZERO if source_basis == "gross" else drag
    with _math_context():
        return stage_b_return - (target_fee - source_fee)
