"""Verify beginning-NAV dividend and withholding formulas from book §6.1."""

from decimal import Decimal, localcontext
from pathlib import Path

import pytest

from basismatch import dividends
from basismatch.dividends import (
    MissingEvidenceError,
    ReconstructionError,
    check_reconstruction,
    dividend_contribution,
    dividend_stages,
    normalized_local_return,
    reconstruct_local_return,
)
from basismatch.models import FeeBasis, ReturnBasis
from basismatch.presets import load_preset

D = Decimal


@pytest.mark.parametrize("dividend", [D("0.004"), None])
def test_price_basis_ignores_dividends(dividend: Decimal | None) -> None:
    # Book §6.1 uses the price return alone.
    assert dividend_contribution("price", dividend, None) == D("0")


def test_gross_total_includes_full_dividend() -> None:
    # Book §6.1 gives gross total return as p + d.
    price, dividend = D("0.01"), D("0.004")
    assert price + dividend_contribution("gross_total", dividend, None) == price + dividend
    assert price + dividend == D("0.014")


@pytest.mark.parametrize(
    ("rate", "expected"),
    [(D("0.30"), D("0.0128")), (D("0"), D("0.014")), (D("1"), D("0.01"))],
)
def test_net_total_subtracts_withholding(rate: Decimal, expected: Decimal) -> None:
    # Book §6.1 gives net total return as p + d * (1 - w).
    price, dividend = D("0.01"), D("0.004")
    assert price + dividend_contribution("net_total", dividend, rate) == (
        price + dividend * (D("1") - rate)
    ) == expected


def test_bm_b_reconstructs_both_series_and_normalizes_strategy_to_benchmark() -> None:
    preset = load_preset("BM-B")
    strategy, benchmark = preset.bundle.series_inputs()
    target = preset.contract.to_audit_target()

    # Book §6.1 gives p + 0.004 and p + 0.004 * (1 - 0.30), respectively.
    for series in (strategy, benchmark):
        assert [reconstruct_local_return(row, series.contract) for row in series.rows] == [
            row.period_return for row in series.rows
        ]
        assert check_reconstruction(series.rows, series.contract) == D("0")
    assert [normalized_local_return(row, strategy.contract, target) for row in strategy.rows] == [
        row.period_return for row in benchmark.rows
    ] == [D("0.0128"), D("-0.0172"), D("0.0328")]


def test_bm_a_adds_dividends_to_benchmark_and_preserves_strategy_identity() -> None:
    preset = load_preset("BM-A")
    strategy, benchmark = preset.bundle.series_inputs()
    target = preset.contract.to_audit_target()

    # Book §10.2 provides p = 0.010 and d = 0.002. With zero tax,
    # book §6.1 gives the same gross and net total returns.
    expected = D("0.010") + D("0.002")
    assert dividend_stages(benchmark.rows[0], benchmark.contract, target) == (expected, expected)
    assert expected == D("0.012")

    row = strategy.rows[0].model_copy(
        update={
            "price_return": None,
            "gross_dividend_yield": None,
            "withholding_tax_rate": None,
            "fee_drag": None,
        }
    )
    assert dividend_stages(row, strategy.contract, target) == (row.period_return, row.period_return)


def test_bm_g_isolates_withholding_in_second_stage() -> None:
    preset = load_preset("BM-G")
    strategy, _ = preset.bundle.series_inputs()
    row = strategy.rows[0]
    target = preset.contract.to_audit_target().model_copy(update={"return_basis": "gross_total"})

    # Book §§6.1, 6.2 and 6.5 keep source fees through both dividend steps.
    price, dividend, rate, fee = D("0.010"), D("0.003"), D("0.25"), D("0.0008")
    stage_a, stage_b = dividend_stages(row, strategy.contract, target)
    assert stage_a == price + dividend - dividend * rate - fee == row.period_return == D("0.01145")
    assert stage_b == price + dividend - fee == D("0.0122")
    assert stage_b - stage_a == dividend * rate == D("0.00075")


@pytest.mark.parametrize(
    ("basis", "dividend", "rate", "field"),
    [
        ("gross_total", None, None, "gross_dividend_yield"),
        ("net_total", None, None, "gross_dividend_yield"),
        ("net_total", D("0.004"), None, "withholding_tax_rate"),
    ],
)
def test_dividend_contribution_requires_basis_components(
    basis: ReturnBasis, dividend: Decimal | None, rate: Decimal | None, field: str
) -> None:
    with pytest.raises(MissingEvidenceError) as exc:
        dividend_contribution(basis, dividend, rate)
    assert exc.value.field == field


@pytest.mark.parametrize("rate", [D("-0.01"), D("1.01"), D("NaN"), D("Infinity")])
def test_contribution_rejects_invalid_withholding_even_for_price(rate: Decimal) -> None:
    # Book §6.6 requires finite withholding rates in [0, 1].
    with pytest.raises(ValueError, match="withholding_tax_rate"):
        dividend_contribution("price", None, rate)


@pytest.mark.parametrize("field", ["price_return", "fee_drag"])
def test_reconstruction_propagates_missing_evidence(field: str) -> None:
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    row = strategy.rows[0].model_copy(update={field: None})
    with pytest.raises(MissingEvidenceError) as exc:
        check_reconstruction([row], strategy.contract)
    assert exc.value.field == field


@pytest.mark.parametrize("difference", [D("0.001"), D("2e-10"), D("-2e-10")])
def test_reconstruction_reports_contradiction(difference: Decimal) -> None:
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    first, row, *_ = strategy.rows
    tampered = row.model_copy(update={"period_return": row.period_return + difference})
    with pytest.raises(ReconstructionError) as exc:
        check_reconstruction([first, tampered], strategy.contract)
    assert exc.value.date == row.date
    assert exc.value.error == abs(difference)
    assert str(exc.value) == "Reconstructed return differs from period_return beyond tolerance."


def test_reconstruction_accepts_tolerance_boundary_and_returns_maximum() -> None:
    # Book §6.6 sets the absolute tolerance at 1e-10 in return units.
    strategy, _ = load_preset("BM-A").bundle.series_inputs()
    first, second, third = strategy.rows
    boundary = second.model_copy(update={"period_return": second.period_return - D("1e-10")})
    assert check_reconstruction([first, boundary, third], strategy.contract) == D("1e-10")


def test_reconstruction_error_tracks_maximum_and_earliest_contradiction() -> None:
    strategy, _ = load_preset("BM-E").bundle.series_inputs()
    first, second, third = strategy.rows
    first.period_return += D("0.001")
    second.period_return -= D("0.02")
    third.price_return = None

    with pytest.raises(ReconstructionError) as exc:
        check_reconstruction([third, second, first], strategy.contract)

    assert exc.value.date == first.date
    assert exc.value.max_error == D("0.02")


@pytest.mark.parametrize(
    ("source_fee", "target_fee", "reported", "expected"),
    [("gross", "net", D("0.012"), D("0.0115")), ("net", "gross", D("0.0115"), D("0.012"))],
)
def test_normalization_converts_fees_on_matching_dividend_bases(
    source_fee: FeeBasis, target_fee: FeeBasis, reported: Decimal, expected: Decimal
) -> None:
    from_preset = load_preset("BM-A")
    strategy, _ = from_preset.bundle.series_inputs()
    row = strategy.rows[0].model_copy(update={"period_return": reported, "price_return": None})
    contract = strategy.contract.model_copy(update={"fee_basis": source_fee})
    target = from_preset.contract.to_audit_target().model_copy(update={"fee_basis": target_fee})

    # Book §6.2 applies the 0.0005 beginning-NAV fee drag only at a net basis.
    assert normalized_local_return(row, contract, target) == expected
    with pytest.raises(MissingEvidenceError) as exc:
        normalized_local_return(row.model_copy(update={"fee_drag": None}), contract, target)
    assert exc.value.field == "fee_drag"


def test_reconstruction_uses_book_precision_under_another_decimal_context() -> None:
    _, benchmark = load_preset("BM-B").bundle.series_inputs()
    with localcontext() as context:
        context.prec = 2
        assert check_reconstruction(benchmark.rows, benchmark.contract) == D("0")


def test_dividends_source_has_no_float_conversion() -> None:
    assert "float(" not in Path(dividends.__file__).read_text(encoding="utf-8")
