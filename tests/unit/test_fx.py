"""Verify fixed base-per-local FX normalization from book §6.3."""

from decimal import Decimal, localcontext
from pathlib import Path

import pytest

from basismatch import fx
from basismatch.decimal_math import geometric_cumulative
from basismatch.dividends import MissingEvidenceError
from basismatch.fx import convert_to_base, fx_ratio, fx_required, normalize_fx
from basismatch.models import ReturnRow
from basismatch.presets import load_preset


def test_bm_g_first_strategy_period() -> None:
    row = load_preset("BM-G").bundle.strategy_rows[0]
    assert row.period_return == Decimal("0.01145")
    assert row.fx_rate_start == Decimal("1.08")
    assert row.fx_rate_end == Decimal("1.09")

    # Book §6.3 applies the end/start quote ratio to the local growth factor.
    expected = Decimal("1.01145") * Decimal("1.09") / Decimal("1.08") - 1
    with localcontext() as context:
        context.prec = 2
        actual = convert_to_base(row.period_return, row)
    assert abs(actual - expected) <= Decimal("1e-10")
    assert str(actual) == str(expected) == "0.020815277777777777777777778"


@pytest.mark.parametrize(("end", "expected"), [("1.1", "0.1"), ("0.9", "-0.1")])
def test_base_per_local_quote_direction(end: str, expected: str) -> None:
    # Book §6.3 makes a rising quote increase the return in base currency.
    row = ReturnRow(
        date="2025-01-03",
        series_id="strategy",
        period_return=Decimal(0),
        fx_rate_start=Decimal(1),
        fx_rate_end=Decimal(end),
    )
    assert fx_ratio(row) == Decimal(end)
    assert convert_to_base(row.period_return, row) == Decimal(expected)


def test_swapped_quotes_are_applied_as_given() -> None:
    row = load_preset("BM-G").bundle.strategy_rows[0]
    swapped = row.model_copy(
        update={"fx_rate_start": row.fx_rate_end, "fx_rate_end": row.fx_rate_start}
    )

    # Book §6.3 fixes the direction even when supplied quotes are reversed.
    expected = (1 + row.period_return) * (Decimal("1.08") / Decimal("1.09")) - 1
    actual = convert_to_base(swapped.period_return, swapped)
    assert actual == expected
    assert actual < row.period_return < convert_to_base(row.period_return, row)


@pytest.mark.parametrize("field", ["fx_rate_start", "fx_rate_end"])
def test_missing_quote_identifies_required_field(field: str) -> None:
    row = load_preset("BM-G").bundle.strategy_rows[0].model_copy(update={field: None})
    with pytest.raises(MissingEvidenceError) as exc:
        fx_ratio(row)
    assert exc.value.field == str(exc.value) == field


@pytest.mark.parametrize("field", ["fx_rate_start", "fx_rate_end"])
@pytest.mark.parametrize("rate", [Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity")])
def test_fx_ratio_rejects_invalid_quotes(field: str, rate: Decimal) -> None:
    # Book §§6.3 and 6.6 require finite positive quotes. model_copy skips validation.
    row = load_preset("BM-G").bundle.strategy_rows[0].model_copy(update={field: rate})
    with pytest.raises(ValueError, match=field):
        fx_ratio(row)


@pytest.mark.parametrize("local_return", ["-1", "-1.01", "NaN", "Infinity", "-Infinity"])
def test_conversion_rejects_invalid_local_returns(local_return: str) -> None:
    # Book §6.6 requires a finite return strictly greater than -1.
    row = load_preset("BM-G").bundle.strategy_rows[0]
    with pytest.raises(ValueError, match="local_return"):
        convert_to_base(Decimal(local_return), row)


def test_currency_equality_governs_fx_normalization() -> None:
    preset = load_preset("BM-G")
    strategy, benchmark = preset.bundle.series_inputs()
    target = preset.contract.to_audit_target()
    row = strategy.rows[0]

    # Book §6.3 requires EUR-to-USD FX and gives USD-to-USD identity.
    assert strategy.contract.currency == "EUR"
    assert benchmark.contract.currency == target.base_currency == "USD"
    assert fx_required(strategy.contract, target)
    assert not fx_required(benchmark.contract, target)
    assert normalize_fx(row.period_return, strategy.contract, target, row) == convert_to_base(
        row.period_return, row
    )
    assert fx_ratio(row) != 1
    assert normalize_fx(row.period_return, benchmark.contract, target, row) is row.period_return
    usd_row = benchmark.rows[0]
    assert (
        normalize_fx(usd_row.period_return, benchmark.contract, target, usd_row)
        is usd_row.period_return
    )


def test_bm_g_strategy_normalized_cumulative_matches_fixture() -> None:
    preset = load_preset("BM-G")
    rows = preset.bundle.strategy_rows
    contract = preset.contract.series.strategy
    target = preset.contract.to_audit_target()
    assert contract.return_basis == target.return_basis == "net_total"
    assert contract.fee_basis == target.fee_basis == "net"
    assert [row.period_return for row in rows] == [
        Decimal("0.01145"),
        Decimal("-0.01355"),
        Decimal("0.02145"),
        Decimal("0.00645"),
    ]

    # Apply book §6.3 per period, then compound as specified in book §6.4.
    actual = geometric_cumulative(convert_to_base(row.period_return, row) for row in rows)
    expected = Decimal(preset.expected["strategy_normalized_cumulative"])
    assert abs(actual - expected) <= Decimal("1e-10")


def test_fx_source_has_no_float_conversion() -> None:
    assert "float(" not in Path(fx.__file__).read_text(encoding="utf-8")
