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
