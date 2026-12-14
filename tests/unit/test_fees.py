from decimal import Decimal

import pytest

from basismatch.dividends import MissingEvidenceError
from basismatch.fees import apply_fee_stage, fee_amount
from basismatch.presets import load_preset


@pytest.fixture
def benchmark_and_target():
    bundle = load_preset("BM-D").bundle
    return bundle.benchmark_rows[0], bundle.contract.series.benchmark, bundle.contract.to_audit_target()


def test_gross_to_net_subtracts_fee_drag(benchmark_and_target):
    row, contract, target = benchmark_and_target
    assert fee_amount("gross", row) == Decimal(0)
    assert fee_amount("net", row) == Decimal("0.0006")
    assert apply_fee_stage(row.period_return, row, contract, target) == Decimal("0.0134")


def test_net_to_gross_adds_fee_drag(benchmark_and_target):
    row, contract, target = benchmark_and_target
    contract.fee_basis = "net"
    target.fee_basis = "gross"
    assert apply_fee_stage(Decimal("0.0134"), row, contract, target) == Decimal("0.014")


@pytest.mark.parametrize("basis", ["net", "gross"])
def test_same_fee_basis_does_not_require_drag(benchmark_and_target, basis):
    row, contract, target = benchmark_and_target
    row.fee_drag = None
    contract.fee_basis = target.fee_basis = basis
    assert apply_fee_stage(row.period_return, row, contract, target) == row.period_return


def test_fee_transformation_requires_drag(benchmark_and_target):
    row, contract, target = benchmark_and_target
    row.fee_drag = None
    with pytest.raises(MissingEvidenceError, match="^fee_drag$"):
        apply_fee_stage(row.period_return, row, contract, target)


def test_fee_amount_rejects_negative_drag(benchmark_and_target):
    row, _, _ = benchmark_and_target
    row = row.model_copy(update={"fee_drag": Decimal("-0.001")})
    with pytest.raises(ValueError, match="fee_drag"):
        fee_amount("net", row)
