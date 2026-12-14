# Review Pack 02

## `src/basismatch/attribution.py`
```
"""Normalize period returns and attribute spread changes under book §6.5."""

from decimal import Decimal

from .alignment import check_exact_date_sets
from .decimal_math import cumulative_series, geometric_cumulative, spread
from .dividends import dividend_stages
from .fees import apply_fee_stage
from .fx import normalize_fx
from .models import AuditTarget, NormalizedSeriesRow, SeriesInput, WaterfallStep
from .validation import (
    InvalidInputError,
    revalidate_series_input,
    revalidate_target,
    validate_series_input_structure,
)

_STEPS = ("dividend_basis", "withholding", "fee", "fx", "compounding")
_MIN_RETURN = Decimal(-1)
_Stages = list[tuple[Decimal, Decimal, Decimal, Decimal, Decimal]]


def _validate_stage(value: Decimal, step: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= _MIN_RETURN:
        raise ValueError(f"normalized return <= -1 or non-finite at {step}")


def stage_returns(
    series: SeriesInput, target: AuditTarget
) -> list[tuple[Decimal, Decimal, Decimal, Decimal, Decimal]]:
    """Return the source and each successive normalized period return."""
    return _stages_for(series, target)


def _stages_for(series: SeriesInput, target: AuditTarget) -> _Stages:
    staged = []
    contract = series.contract
    for row in series.rows:
        stage_0 = row.period_return
        _validate_stage(stage_0, "source")
        stage_a, stage_b = dividend_stages(row, contract, target)
        _validate_stage(stage_a, "dividend_basis")
        _validate_stage(stage_b, "withholding")
        stage_c = apply_fee_stage(stage_b, row, contract, target)
        _validate_stage(stage_c, "fee")
        stage_d = normalize_fx(stage_c, contract, target, row)
        _validate_stage(stage_d, "fx")
        staged.append((stage_0, stage_a, stage_b, stage_c, stage_d))
    return staged


def build_waterfall(
    strategy: SeriesInput, benchmark: SeriesInput, target: AuditTarget
) -> list[WaterfallStep]:
    """Use a fixed-order telescoping decomposition, not Shapley attribution.

    Effects depend on the step order, which determines how interactions are assigned.

    Both inputs must be §5.4-valid series carrying their own side's rows
    (strategy rows in ``strategy``, benchmark rows in ``benchmark``),
    non-empty with unique, strictly increasing dates, and the two date
    sets must be identical.
    """
    strategy = revalidate_series_input(strategy)
    benchmark = revalidate_series_input(benchmark)
    target = revalidate_target(target)
    validate_series_input_structure(strategy, "strategy")
    validate_series_input_structure(benchmark, "benchmark")
    alignment = check_exact_date_sets(strategy.rows, benchmark.rows)
    if not alignment.ok:
        details = []
        if alignment.strategy_only:
            details.append(
                f"{len(alignment.strategy_only)} strategy-only date(s), "
                f"first {alignment.strategy_only[0].isoformat()}"
            )
        if alignment.benchmark_only:
            details.append(
                f"{len(alignment.benchmark_only)} benchmark-only date(s), "
                f"first {alignment.benchmark_only[0].isoformat()}"
            )
        raise InvalidInputError(
            "Strategy and benchmark date sets differ (" + "; ".join(details) + ")."
        )
    return waterfall_from_stages(
        _stages_for(strategy, target),
        _stages_for(benchmark, target),
    )


def waterfall_from_stages(
    strategy_stages: _Stages,
    benchmark_stages: _Stages,
) -> list[WaterfallStep]:
    """Attribute changes in geometric spread across the precomputed stages."""
    spreads = [
        spread(
            geometric_cumulative(row[index] for row in strategy_stages),
            geometric_cumulative(row[index] for row in benchmark_stages),
        )
        for index in range(len(_STEPS))
    ]
    # Book §6.4 uses geometric endpoints throughout. The fixed compounding
    # step has zero effect, and reported arithmetic is checked in diagnostics.
    spreads.append(spreads[-1])
    return [
        WaterfallStep(
            step=step, effect=spread(after, before), spread_before=before, spread_after=after
        )
        for step, before, after in zip(_STEPS, spreads[:-1], spreads[1:], strict=True)
    ]


def normalized_series_rows(series: SeriesInput, target: AuditTarget) -> list[NormalizedSeriesRow]:
    """Return target period returns and their running geometric cumulatives."""
    return normalized_rows_from_stages(series, _stages_for(series, target))


def normalized_rows_from_stages(series: SeriesInput, stages: _Stages) -> list[NormalizedSeriesRow]:
    """Build normalized rows from the final return in each set of stages."""
    returns = [row[-1] for row in stages]
    cumulatives = cumulative_series(returns)
    return [
        NormalizedSeriesRow.model_construct(
            date=row.date, period_return=period, cumulative_return=cumulative
        )
        for row, period, cumulative in zip(series.rows, returns, cumulatives, strict=True)
    ]
```


## `src/basismatch/audit.py`
```
"""Validate book §7.2 audit inputs and apply the plan §4.4 verdict priority."""

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal

from .alignment import check_exact_date_sets
from .attribution import (
    _stages_for,
    normalized_rows_from_stages,
    normalized_series_rows,
    waterfall_from_stages,
)
from .contract_diff import (
    _matches_target,
    contracts_match,
    diff_contracts,
    raw_spread_comparable,
    required_evidence_for_normalization,
)
from .decimal_math import cumulative_series, pair_normalized, spread, within_tolerance
from .dividends import (
    ReconstructionError,
    _max_reconstruction_error,
    _scan_reconstruction,
)
from .models import (
    AuditBundle,
    AuditResult,
    AuditTarget,
    ContractDifference,
    NormalizedRow,
    NormalizedSeriesRow,
    ReturnRow,
    SeriesContract,
    SeriesInput,
)
from .validation import (
    InvalidInputError,
    UnknownMetadataError,
    check_reported_cumulative,
    revalidate_bundle,
    revalidate_series_args,
    revalidate_target,
    validate_bundle_structure,
    validate_series_input_structure,
)

_ZERO = Decimal(0)


def _reported_warnings(strategy: SeriesInput, benchmark: SeriesInput) -> list[str]:
    warnings = []
    for series_id, series in (("strategy", strategy), ("benchmark", benchmark)):
        try:
            diagnostics = check_reported_cumulative(series.contract, series.rows)
        except ValueError:
            diagnostics = ["Could not check reported_cumulative_return."]
        warnings.extend(f"{series_id}: {diagnostic}" for diagnostic in diagnostics)
    return warnings


def _check_source_reconstructions(
    strategy: SeriesInput, benchmark: SeriesInput
) -> tuple[Decimal | None, bool]:
    errors = []
    contradictions = []
    fully_verified = True
    for series in (strategy, benchmark):
        try:
            error, missing = _scan_reconstruction(series.rows, series.contract)
            fully_verified &= missing is None
        except ReconstructionError as exc:
            contradictions.append(exc)
            error = exc.max_error
        if error is not None:
            errors.append(error)

    if contradictions:
        earliest = min(contradictions, key=lambda exc: exc.date)
        raise ReconstructionError(earliest.date, earliest.error, max(errors))
    return max(errors, default=None), fully_verified


def _add_missing_to_differences(
    differences: list[ContractDifference],
    missing: set[str],
    strategy: SeriesContract,
    benchmark: SeriesContract,
    target: AuditTarget,
) -> None:
    # Pairwise differences can omit shared source bases that require components
    # when either series is re-expressed to the target.
    evidence_by_field: dict[str, set[str]] = {
        "return_basis": {"price_return", "gross_dividend_yield", "withholding_tax_rate"},
        "fee_basis": set(),
        "currency": {"fx_rate_start", "fx_rate_end"},
    }
    fee_field = (
        "return_basis" if strategy.fee_basis == benchmark.fee_basis == target.fee_basis else "fee_basis"
    )
    evidence_by_field[fee_field].add("fee_drag")
    for field, fields in evidence_by_field.items():
        required = sorted(missing & fields)
        if not required:
            continue
        difference = next((item for item in differences if item.field == field), None)
        if difference is None:
            differences.append(
                ContractDifference(
                    field=field,
                    strategy_value=getattr(strategy, field),
                    benchmark_value=getattr(benchmark, field),
                    severity="medium" if field == "fee_basis" else "high",
                    normalizable=True,
                    required_evidence=required,
                )
            )
        else:
            difference.required_evidence.extend(
                name for name in required if name not in difference.required_evidence
            )


def normalize_series(
    rows: Sequence[ReturnRow | Mapping[str, object]],
    contract: SeriesContract,
    target: AuditTarget,
    base_currency: str,
) -> list[NormalizedSeriesRow]:
    """Normalize a single series to the target and compute its cumulative returns.

    The rows must form one §5.4-valid series: a single series_id (either
    side), non-empty, at most 20,000 rows, dates unique and strictly
    increasing.
    """
    series = revalidate_series_args(rows, contract)
    validate_series_input_structure(series)
    target = revalidate_target(target)
    if base_currency != target.base_currency:
        raise ValueError("base_currency must equal target.base_currency")
    return normalized_series_rows(series, target)


def normalize_pair(bundle: AuditBundle) -> list[NormalizedRow]:
    """Pair normalized curves for a bundle with a comparable audit verdict.

    The bundle must first pass full §5.4 structure validation (both series
    non-empty, within the row limit, dates unique and strictly increasing,
    fx_fixing declared where required); structural errors therefore precede
    missing-evidence errors.
    """
    bundle = revalidate_bundle(bundle)
    validate_bundle_structure(bundle)
    strategy, benchmark = bundle.series_inputs()
    target = bundle.contract.to_audit_target()
    verify_sources = not (
        _matches_target(strategy.contract, target) and _matches_target(benchmark.contract, target)
    )
    for series_id, series in (("strategy", strategy), ("benchmark", benchmark)):
        missing = required_evidence_for_normalization(
            series.rows, series.contract, target, verify_source=verify_sources
        )
        if missing:
            raise ValueError(f"The {series_id} series is missing {', '.join(missing)}.")
    return pair_normalized(
        normalized_series_rows(strategy, target),
        normalized_series_rows(benchmark, target),
    )


def _normalized_divergence_date(
    rows: list[NormalizedRow],
    strategy_cumulative: list[Decimal],
    benchmark_cumulative: list[Decimal],
) -> date | None:
    first_nonzero_spread = None
    for row, left, right in zip(rows, strategy_cumulative, benchmark_cumulative, strict=True):
        if not within_tolerance(row.active_spread, spread(left, right)):
            return row.date
        if first_nonzero_spread is None and not within_tolerance(row.active_spread, _ZERO):
            first_nonzero_spread = row.date
    return first_nonzero_spread


def audit_bundle(bundle: AuditBundle) -> AuditResult:
    """Audit declarations, check source components, and normalize where possible."""
    try:
        bundle = revalidate_bundle(bundle)
    except InvalidInputError as exc:
        return AuditResult(verdict="INVALID", evidence_level="invalid", warnings=[str(exc)])
    strategy, benchmark = bundle.series_inputs()
    result = _audit_bundle(bundle, strategy, benchmark)
    result.raw_spread_comparable = raw_spread_comparable(
        strategy.contract, benchmark.contract, bundle.contract.to_audit_target()
    )
    if result.max_reconstruction_error is None and result.verdict not in (
        "RECONCILED", "MATCH_DECLARED"
    ):
        # Reports also carry reconstruction evidence independently of comparability.
        result.max_reconstruction_error = _max_reconstruction_error(strategy, benchmark)
    return result


def _audit_bundle(bundle: AuditBundle, strategy: SeriesInput, benchmark: SeriesInput) -> AuditResult:
    try:
        validate_bundle_structure(bundle)
    except InvalidInputError as exc:
        return AuditResult(
            verdict="INVALID",
            evidence_level="invalid",
            warnings=[str(exc), *_reported_warnings(strategy, benchmark)],
        )
    except UnknownMetadataError as exc:
        return AuditResult(
            verdict="UNKNOWN",
            evidence_level="insufficient",
            warnings=[str(exc), *_reported_warnings(strategy, benchmark)],
        )

    warnings = _reported_warnings(strategy, benchmark)
    target = bundle.contract.to_audit_target()
    differences = diff_contracts(strategy.contract, benchmark.contract, target)
    alignment = check_exact_date_sets(strategy.rows, benchmark.rows)
    if not alignment.ok:
        warnings.append("Date coverage differs between the strategy and benchmark series.")
        differences.insert(
            0,
            ContractDifference(
                field="date_set",
                strategy_value=str(alignment.strategy_count),
                benchmark_value=str(alignment.benchmark_count),
                severity="high",
                normalizable=False,
                required_evidence=["matching_date_coverage"],
            ),
        )
        return AuditResult(
            verdict="MISMATCH_UNRESOLVED",
            evidence_level="insufficient",
            differences=differences,
            warnings=warnings,
        )

    try:
        strategy_cumulative = cumulative_series(row.period_return for row in strategy.rows)
        benchmark_cumulative = cumulative_series(row.period_return for row in benchmark.rows)
        first_divergence_date = next(
            (
                row.date
                for row, left, right in zip(
                    strategy.rows, strategy_cumulative, benchmark_cumulative, strict=True
                )
                if not within_tolerance(left, right)
            ),
            None,
        )
        raw_spread = None
        if strategy.contract.currency == benchmark.contract.currency:
            raw_spread = spread(strategy_cumulative[-1], benchmark_cumulative[-1])
        else:
            warnings.append("Raw spread is unavailable because the source currencies differ.")
    except ValueError as exc:
        return AuditResult(
            verdict="INVALID", evidence_level="invalid", warnings=[str(exc), *warnings]
        )

    declared_match = contracts_match(strategy.contract, benchmark.contract, target)
    reconstruction_error = None
    try:
        reconstruction_error, fully_verified = _check_source_reconstructions(strategy, benchmark)
        if declared_match and not fully_verified and any(
            component is not None
            for row in bundle.returns
            for component in (
                row.price_return, row.gross_dividend_yield, row.withholding_tax_rate, row.fee_drag
            )
        ):
            warnings.append("Partial reconstruction evidence leaves some source rows unchecked.")
        if declared_match and _matches_target(strategy.contract, target):
            if not fully_verified:
                warnings.append("Declarations match; upstream truth is not verified.")
            return AuditResult(
                verdict="MATCH_DECLARED",
                evidence_level="component_reconciled" if fully_verified else "declaration_only",
                differences=differences,
                raw_spread=raw_spread,
                normalized_spread=raw_spread,
                first_divergence_date=first_divergence_date,
                warnings=warnings,
                max_reconstruction_error=reconstruction_error,
            )

        if all(difference.normalizable for difference in differences):
            missing_fields = set()
            for series_id, series in (("strategy", strategy), ("benchmark", benchmark)):
                missing = required_evidence_for_normalization(
                    series.rows, series.contract, target, verify_source=True
                )
                if missing:
                    missing_fields.update(missing)
                    warnings.append(f"The {series_id} series is missing {', '.join(missing)}.")
            if missing_fields:
                _add_missing_to_differences(
                    differences, missing_fields, strategy.contract, benchmark.contract, target
                )
                if declared_match:
                    warnings.append(
                        "Re-expression to the target needs component data for "
                        f"{', '.join(sorted(missing_fields))}."
                    )
                    return AuditResult(
                        verdict="MATCH_DECLARED",
                        evidence_level="declaration_only",
                        differences=differences,
                        raw_spread=raw_spread,
                        first_divergence_date=first_divergence_date,
                        warnings=warnings,
                        max_reconstruction_error=reconstruction_error,
                    )
            elif fully_verified:
                strategy_stages = _stages_for(strategy, target)
                benchmark_stages = _stages_for(benchmark, target)
                waterfall = waterfall_from_stages(strategy_stages, benchmark_stages)
                normalized_rows = pair_normalized(
                    normalized_rows_from_stages(strategy, strategy_stages),
                    normalized_rows_from_stages(benchmark, benchmark_stages),
                )
                if not declared_match:
                    warnings.extend(
                        [
                            "Attribution effects depend on the frozen step order.",
                            "Fee drag is a simplified beginning-NAV rate, not transaction-cost attribution.",
                        ]
                    )
                return AuditResult(
                    verdict="MATCH_DECLARED" if declared_match else "RECONCILED",
                    evidence_level="component_reconciled",
                    differences=differences,
                    raw_spread=raw_spread,
                    normalized_spread=normalized_rows[-1].active_spread,
                    waterfall=waterfall,
                    first_divergence_date=_normalized_divergence_date(
                        normalized_rows, strategy_cumulative, benchmark_cumulative
                    ),
                    warnings=warnings,
                    max_reconstruction_error=reconstruction_error,
                )
    except ReconstructionError as exc:
        return AuditResult(
            verdict="INVALID",
            evidence_level="invalid",
            differences=differences,
            first_divergence_date=exc.date,
            warnings=["Reconstruction contradiction detected; see reconstruction evidence.", *warnings],
            max_reconstruction_error=exc.max_error,
        )
    except ValueError as exc:
        return AuditResult(
            verdict="INVALID",
            evidence_level="invalid",
            differences=differences,
            warnings=[str(exc), *warnings],
            max_reconstruction_error=reconstruction_error,
        )

    return AuditResult(
        verdict="MISMATCH_UNRESOLVED",
        evidence_level="insufficient",
        differences=differences,
        raw_spread=raw_spread,
        first_divergence_date=first_divergence_date,
        warnings=warnings,
        max_reconstruction_error=reconstruction_error,
    )
```


## `src/basismatch/compounding.py`
```
"""Calculate cumulative and diagnostic returns under book §6.4."""

from collections.abc import Iterable
from decimal import Decimal

from .decimal_math import arithmetic_sum, geometric_cumulative, spread
from .models import SeriesContract


def cumulative(returns: Iterable[Decimal], method: str) -> Decimal:
    """Apply a geometric or diagnostic arithmetic convention."""
    if method == "geometric":
        return geometric_cumulative(returns)
    if method == "arithmetic_sum":
        return arithmetic_sum(returns)
    raise ValueError(f"Unsupported cumulative method {method!r}")


def convention_of(contract: SeriesContract) -> str:
    return contract.reported_cumulative_method or "geometric"


def spread_under_conventions(
    strategy_returns: Iterable[Decimal],
    benchmark_returns: Iterable[Decimal],
    strategy_contract: SeriesContract,
    benchmark_contract: SeriesContract,
) -> Decimal:
    """Compare declared reporting conventions for diagnostics."""
    return spread(
        cumulative(strategy_returns, convention_of(strategy_contract)),
        cumulative(benchmark_returns, convention_of(benchmark_contract)),
    )
```


## `src/basismatch/contract_diff.py`
```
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
```


## `src/basismatch/currencies.py`
```
"""Static set of 178 current ISO 4217 alphabetic codes (SIX List One).

The list basis is the SIX ISO 4217 List One (current currencies and
funds, Table A.1) including amendments through Amendment 180
(effective 2026-01-01). ANG (Amendment 176, withdrawn 2025-03-31,
replaced by XCG) and BGN (Amendment 180, withdrawn 2026-01-01 on
Bulgaria's euro adoption) are excluded as historic List Three codes,
as is CUC (Cuban convertible peso, withdrawn 2021-06). XAD (Arab
Accounting Dinar, numeric 396), added by Amendment 179, is included.

The set includes fund codes (BOV, CHE, CHW, CLF, COU, MXV, USN, UYI,
UYW), precious metals (XAU, XAG, XPT, XPD), and special codes (XAD,
XDR, XBA-XBD, XSU, XUA, XTS, and XXX). XXX denotes "no currency": it
is accepted as a code, but it carries no currency semantics, so an
all-XXX declaration does not establish a common monetary
denomination. Historic and withdrawn codes from List Three (Table
A.3), such as ANG, BGN, CUC, SLL, ZWL, and HRK, are excluded.
Membership checks use the frozen table without network access. The
pinned reference list is tests/fixtures/iso4217_list_one_2026-01-01.txt.
"""

__all__ = ["ISO_4217_CODES", "is_iso4217_code"]

ISO_4217_CODES: frozenset[str] = frozenset((
    "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM",
    "BBD", "BDT", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD",
    "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHE", "CHF", "CHW", "CLF",
    "CLP", "CNY", "COP", "COU", "CRC", "CUP", "CVE", "CZK", "DJF", "DKK",
    "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL",
    "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF",
    "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES",
    "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP",
    "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT",
    "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD",
    "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP",
    "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD",
    "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN",
    "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD",
    "TWD", "TZS", "UAH", "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS",
    "VED", "VES", "VND", "VUV", "WST", "XAD", "XAF", "XAG", "XAU", "XBA",
    "XBB", "XBC", "XBD", "XCD", "XCG", "XDR", "XOF", "XPD", "XPF", "XPT",
    "XSU", "XTS", "XUA", "XXX", "YER", "ZAR", "ZMW", "ZWG",
))


def is_iso4217_code(value: str) -> bool:
    return value in ISO_4217_CODES
```


## `src/basismatch/decimal_math.py`
```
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
```
