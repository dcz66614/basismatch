"""Pairwise contract differences and target evidence from plan §§4.4 and 6.2."""

from datetime import date
from decimal import Decimal

import pytest

from basismatch.contract_diff import (
    contracts_match,
    diff_contracts,
    required_evidence_for_normalization,
)
from basismatch.models import AuditTarget, ReturnRow, SeriesContract


@pytest.fixture
def contract():
    return SeriesContract(
        return_basis="price",
        fee_basis="gross",
        currency="USD",
        calendar_id="NYSE",
        valuation_cutoff="NYSE_CLOSE",
        source_name="synthetic",
    )


@pytest.fixture
def target():
    return AuditTarget(return_basis="price", fee_basis="gross", base_currency="USD")


@pytest.fixture
def row():
    return ReturnRow(date=date(2025, 1, 3), series_id="strategy", period_return=0)


@pytest.mark.parametrize(
    ("field", "value", "severity", "normalizable", "required_evidence"),
    [
        ("return_basis", "gross_total", "high", True, ["price_return", "gross_dividend_yield"]),
        (
            "return_basis", "net_total", "high", True,
            ["price_return", "gross_dividend_yield", "withholding_tax_rate"],
        ),
        ("fee_basis", "net", "medium", True, ["fee_drag"]),
        ("currency", "EUR", "high", True, ["fx_rate_start", "fx_rate_end"]),
        ("calendar_id", "LSE", "high", False, ["resampled_same_calendar_data"]),
        ("valuation_cutoff", "LSE_CLOSE", "high", False, ["resampled_same_calendar_data"]),
    ],
)
def test_diff_contracts(contract, target, field, value, severity, normalizable, required_evidence):
    benchmark = contract.model_copy(update={field: value})
    differences = diff_contracts(contract, benchmark, target)

    assert len(differences) == 1
    difference = differences[0]
    assert difference.field == field
    assert difference.strategy_value == getattr(contract, field)
    assert difference.benchmark_value == value
    assert difference.severity == severity
    assert difference.normalizable is normalizable
    assert difference.required_evidence == required_evidence
    assert not contracts_match(contract, benchmark, target)


def test_net_total_target_adds_tax_evidence_to_return_basis_difference(contract, target):
    benchmark = contract.model_copy(update={"return_basis": "gross_total"})
    target = target.model_copy(update={"return_basis": "net_total"})

    assert diff_contracts(contract, benchmark, target)[0].required_evidence == [
        "price_return", "gross_dividend_yield", "withholding_tax_rate"
    ]
    assert diff_contracts(contract, contract, target) == []


def test_fx_fixing_is_not_verdict_relevant_for_shared_base_currency(contract, target):
    strategy = contract.model_copy(update={"fx_fixing": "ECB_REFERENCE"})
    benchmark = strategy.model_copy(update={"fx_fixing": "LSE_CLOSE"})

    differences = diff_contracts(strategy, benchmark, target)
    [difference] = [d for d in differences if d.field == "fx_fixing"]
    assert difference.strategy_value == "ECB_REFERENCE"
    assert difference.benchmark_value == "LSE_CLOSE"
    assert difference.severity == "low"
    assert difference.normalizable is True
    assert difference.required_evidence == []
    verdict_relevant = [
        d for d in differences
        if d.field == "fx_fixing" and (d.severity in ("medium", "high") or d.required_evidence)
    ]
    assert verdict_relevant == []
    assert contracts_match(strategy, benchmark, target)


def test_fx_fixing_matters_for_shared_non_base_currency(contract, target):
    strategy = contract.model_copy(update={"currency": "EUR", "fx_fixing": "ECB_REFERENCE"})
    benchmark = strategy.model_copy(update={"fx_fixing": "LSE_CLOSE"})

    [difference] = diff_contracts(strategy, benchmark, target)
    assert difference.field == "fx_fixing"
    assert difference.strategy_value == "ECB_REFERENCE"
    assert difference.benchmark_value == "LSE_CLOSE"
    assert difference.severity == "medium"
    assert difference.normalizable is True
    assert difference.required_evidence == ["fx_rate_start", "fx_rate_end"]
    assert contracts_match(strategy, strategy, target)
    assert not contracts_match(strategy, benchmark, target)


def test_fx_fixing_difference_is_reported_when_currencies_differ(contract, target):
    strategy = contract.model_copy(update={"fx_fixing": "LSE_CLOSE"})
    benchmark = contract.model_copy(update={"currency": "EUR", "fx_fixing": "ECB_REFERENCE"})

    assert [difference.field for difference in diff_contracts(strategy, benchmark, target)] == [
        "currency", "fx_fixing"
    ]


@pytest.mark.parametrize(
    ("source_updates", "target_updates", "expected"),
    [
        (
            {}, {"return_basis": "net_total"},
            ["gross_dividend_yield", "price_return", "withholding_tax_rate"],
        ),
        ({"return_basis": "gross_total"}, {}, ["gross_dividend_yield", "price_return"]),
        # R-03 requires source price reconstruction even for fee-only or FX-only changes.
        ({}, {"fee_basis": "net"}, ["fee_drag", "price_return"]),
        ({"currency": "EUR"}, {}, ["fx_rate_end", "fx_rate_start", "price_return"]),
        (
            {"return_basis": "net_total", "fee_basis": "net"},
            {"return_basis": "net_total", "fee_basis": "net"},
            [],
        ),
        (
            {"return_basis": "net_total", "fee_basis": "net", "currency": "EUR"},
            {"return_basis": "net_total", "fee_basis": "net"},
            # R-03 requires a source fee drag even when both fee bases stay net.
            ["fee_drag", "fx_rate_end", "fx_rate_start", "gross_dividend_yield", "price_return",
             "withholding_tax_rate"],
        ),
    ],
)
def test_required_evidence_for_normalization(
    contract, target, row, source_updates, target_updates, expected
):
    source = contract.model_copy(update=source_updates)
    target = target.model_copy(update=target_updates)
    assert required_evidence_for_normalization([row], source, target) == expected


def test_components_are_required_on_every_row_and_zero_is_present(contract, target, row):
    target = target.model_copy(update={"fee_basis": "net"})
    # R-03 requires price evidence, including on a fee-only change.
    complete = row.model_copy(update={"price_return": Decimal(0), "fee_drag": Decimal(0)})
    partial = complete.model_copy(update={"date": date(2025, 1, 6), "fee_drag": None})

    assert required_evidence_for_normalization([complete], contract, target) == []
    assert required_evidence_for_normalization([complete, partial], contract, target) == ["fee_drag"]
