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
