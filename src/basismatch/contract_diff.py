"""Compare series declarations and identify evidence needed for the target."""

from collections.abc import Sequence
from typing import Literal

from .models import AuditTarget, ContractDifference, ReturnRow, SeriesContract

_FX_FIELDS = ("fx_rate_start", "fx_rate_end")


def diff_contracts(
    strategy: SeriesContract, benchmark: SeriesContract, target: AuditTarget
) -> list[ContractDifference]:
    """List pairwise differences and the evidence each dimension requires."""
    dividend_fields = ["price_return", "gross_dividend_yield"]
    if "net_total" in (strategy.return_basis, benchmark.return_basis, target.return_basis):
        dividend_fields.append("withholding_tax_rate")

    fields: tuple[tuple[str, Literal["high", "medium", "low"], bool, list[str]], ...] = (
        ("return_basis", "high", True, dividend_fields),
        ("fee_basis", "medium", True, ["fee_drag"]),
        ("currency", "high", True, list(_FX_FIELDS)),
        ("calendar_id", "high", False, ["resampled_same_calendar_data"]),
        ("valuation_cutoff", "high", False, ["resampled_same_calendar_data"]),
        ("fx_fixing", "medium", True, list(_FX_FIELDS)),
    )
    differences = []
    for field, severity, normalizable, required_evidence in fields:
        # With both series in the base currency no FX conversion is needed, so
        # the fixing difference cannot affect the verdict; it is retained at
        # low severity with no required evidence (informational, not
        # verdict-relevant), mirroring contracts_match.
        if field == "fx_fixing" and strategy.currency == benchmark.currency == target.base_currency:
            severity = "low"
            required_evidence = []
        strategy_value = getattr(strategy, field)
        benchmark_value = getattr(benchmark, field)
        if strategy_value != benchmark_value:
            differences.append(
                ContractDifference(
                    field=field,
                    strategy_value=strategy_value,
                    benchmark_value=benchmark_value,
                    severity=severity,
                    normalizable=normalizable,
                    required_evidence=required_evidence,
                )
            )
    return differences


def contracts_match(a: SeriesContract, b: SeriesContract, target: AuditTarget) -> bool:
    """Compare key declarations, ignoring FX fixings when both use the base currency."""
    return (
        a.return_basis == b.return_basis
        and a.fee_basis == b.fee_basis
        and a.currency == b.currency
        and a.calendar_id == b.calendar_id
        and a.valuation_cutoff == b.valuation_cutoff
        and (a.fx_fixing == b.fx_fixing or a.currency == b.currency == target.base_currency)
    )


def raw_spread_comparable(
    strategy: SeriesContract, benchmark: SeriesContract, target: AuditTarget
) -> bool:
    """Check whether both raw cumulative returns use the same definition.

    Currency, return basis, and fee basis must match so units and treatment
    of dividends, withholding, and fees agree. Calendar ID and valuation
    cutoff must match so the period definitions agree. FX fixing must match
    unless both series use the target base currency, where the fixing cannot
    affect raw returns.

    Exclude reported_cumulative_method because both raw cumulatives are
    recomputed geometrically from period returns (Project Book §6.4).
    """
    return contracts_match(strategy, benchmark, target)


def _matches_target(contract: SeriesContract, target: AuditTarget) -> bool:
    return (
        contract.return_basis == target.return_basis
        and contract.fee_basis == target.fee_basis
        and contract.currency == target.base_currency
    )


def required_evidence_for_normalization(
    rows: Sequence[ReturnRow],
    contract: SeriesContract,
    target: AuditTarget,
    *,
    verify_source: bool = False,
) -> list[str]:
    """Find missing transformation and source reconstruction fields.

    Use verify_source for both series when either side needs normalization.
    """
    if not verify_source and _matches_target(contract, target):
        return []

    required = ["price_return"]
    if contract.return_basis != "price" or target.return_basis != "price":
        required.append("gross_dividend_yield")
    if "net_total" in (contract.return_basis, target.return_basis):
        required.append("withholding_tax_rate")
    if "net" in (contract.fee_basis, target.fee_basis):
        required.append("fee_drag")
    if contract.currency != target.base_currency:
        required.extend(_FX_FIELDS)
    return sorted(field for field in required if any(getattr(row, field) is None for row in rows))
