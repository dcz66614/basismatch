"""Normalize FX under book §6.3 using the fixed ``base_per_local`` quote.

Rates are units of base currency per one unit of local currency. Inverted
input is applied as given. The fail-closed policy rules out guessing or
silently correcting quote direction. Direction errors surface as reconstruction
or economic inconsistencies the user must resolve.
"""

from decimal import Decimal

from .decimal_math import _math_context
from .dividends import MissingEvidenceError
from .models import AuditTarget, ReturnRow, SeriesContract

_ONE = Decimal(1)


def _validate_rate(rate: Decimal | None, field: str) -> Decimal:
    if rate is None:
        raise MissingEvidenceError(field)
    if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0:
        raise ValueError(f"{field} must be a finite positive Decimal")
    return rate


def fx_ratio(row: ReturnRow) -> Decimal:
    """Divide the end quote by the start quote under book §6.3."""
    with _math_context():
        return _fx_ratio(row)


def _fx_ratio(row: ReturnRow) -> Decimal:
    start = _validate_rate(row.fx_rate_start, "fx_rate_start")
    end = _validate_rate(row.fx_rate_end, "fx_rate_end")
    return end / start


def convert_to_base(local_return: Decimal, row: ReturnRow) -> Decimal:
    """Apply the FX ratio to the local growth factor under book §6.3."""
    if (
        not isinstance(local_return, Decimal)
        or not local_return.is_finite()
        or local_return <= -_ONE
    ):
        raise ValueError("local_return must be a finite Decimal greater than -1")
    with _math_context():
        ratio = _fx_ratio(row)
        return (_ONE + local_return) * ratio - _ONE


def fx_required(contract: SeriesContract, target: AuditTarget) -> bool:
    """Require FX evidence when the series and target currencies differ."""
    return contract.currency != target.base_currency


def normalize_fx(
    local_return: Decimal, contract: SeriesContract, target: AuditTarget, row: ReturnRow
) -> Decimal:
    """Currency equality governs. Matching currencies ignore all supplied rates.

    The original return is preserved even when the supplied quotes imply a
    ratio other than one.
    """
    if contract.currency != target.base_currency:
        return convert_to_base(local_return, row)
    return local_return
