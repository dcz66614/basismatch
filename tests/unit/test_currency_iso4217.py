"""FIX-R1-02 regression tests: ISO 4217 membership validation (GPT R1 P2).

Before the fix, currency validation was format-only (``^[A-Z]{3}$``), so a
non-member code such as ``AAA`` passed intake and an all-``AAA`` bundle with
identical declarations yielded ``MATCH_DECLARED``. These tests pin the strict
behaviour: non-member codes are structural errors (``INVALID``), while real
ISO 4217 codes keep working end to end.

FIX-R1-02b additionally pins the allowlist contents to the SIX ISO 4217
List One through Amendment 180 (178 codes; ANG/BGN/CUC historic, XAD
current) via tests/fixtures/iso4217_list_one_2026-01-01.txt.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from basismatch.io import run_audit
from basismatch.models import (
    AuditTarget,
    ContractFile,
    SeriesContract,
    parse_contract_json,
)

REPO = Path(__file__).resolve().parents[2]

RETURNS_CSV = (
    "date,series_id,period_return\n"
    "2025-01-03,strategy,0.008\n"
    "2025-01-06,strategy,0.004\n"
    "2025-01-07,strategy,-0.002\n"
    "2025-01-03,benchmark,0.006\n"
    "2025-01-06,benchmark,0.003\n"
    "2025-01-07,benchmark,-0.001\n"
)


def _series(currency: str, fx_fixing: str | None = None) -> dict:
    return {
        "label": "synthetic",
        "return_basis": "net_total",
        "fee_basis": "net",
        "currency": currency,
        "calendar_id": "NYSE",
        "valuation_cutoff": "NYSE_CLOSE",
        "fx_fixing": fx_fixing,
        "source_name": "synthetic",
        "methodology_url": None,
    }


def _contract(
    base_currency: str = "USD",
    strategy_currency: str = "USD",
    benchmark_currency: str = "USD",
    strategy_fx_fixing: str | None = None,
    benchmark_fx_fixing: str | None = None,
) -> dict:
    return {
        "schema": "basismatch.contract/1",
        "frequency": "daily",
        "date_semantics": "period_end",
        "calendar_policy": "exact",
        "base_currency": base_currency,
        "target": {
            "return_basis": "net_total",
            "fee_basis": "net",
            "compounding": "geometric",
        },
        "series": {
            "strategy": _series(strategy_currency, strategy_fx_fixing),
            "benchmark": _series(benchmark_currency, benchmark_fx_fixing),
        },
    }


def _audit(contract: dict):
    return run_audit(RETURNS_CSV, json.dumps(contract))


# --- non-member codes must be INVALID ------------------------------------


def test_aaa_everywhere_is_invalid_not_match_declared() -> None:
    contract = _contract("AAA", "AAA", "AAA")
    result, report, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"
    assert report["verdict"] == "INVALID"
    # The invalid declaration must not be echoed as a valid currency.
    assert report["contracts"]["strategy"]["currency"] is None
    assert report["target_contract"]["base_currency"] is None


def test_aaa_in_one_series_only_is_invalid() -> None:
    contract = _contract(
        "USD", "AAA", "USD", strategy_fx_fixing="SYNTHETIC_FIXING"
    )
    result, _, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"


def test_zzz_base_currency_is_invalid() -> None:
    contract = _contract("ZZZ", "ZZZ", "ZZZ")
    result, _, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"


def test_lowercase_usd_is_invalid() -> None:
    contract = _contract("usd", "usd", "usd")
    result, _, _ = _audit(contract)
    assert result.verdict == "INVALID", f"expected INVALID, got {result.verdict}"


@pytest.mark.parametrize("code", ["AAA", "ZZZ", "ABC", "BTC", "QQQ", "XZZ"])
def test_model_rejects_non_member_codes(code: str) -> None:
    with pytest.raises(ValidationError):
        SeriesContract(**_series(code))
    with pytest.raises(ValidationError):
        AuditTarget(
            base_currency=code,
            return_basis="net_total",
            fee_basis="net",
        )
    with pytest.raises(ValidationError):
        ContractFile.model_validate(_contract(code, "USD", "USD"))
    with pytest.raises(ValueError):
        parse_contract_json(json.dumps(_contract("USD", code, "USD")))


def test_assignment_of_non_member_code_is_rejected() -> None:
    contract = SeriesContract(**_series("USD"))
    with pytest.raises(ValidationError):
        contract.currency = "AAA"
    target = AuditTarget(
        base_currency="USD", return_basis="net_total", fee_basis="net"
    )
    with pytest.raises(ValidationError):
        target.base_currency = "ZZZ"


# --- real ISO 4217 codes keep working -------------------------------------


@pytest.mark.parametrize("code", ["USD", "EUR", "JPY", "GBP", "CHF", "CNY"])
def test_real_codes_accepted_end_to_end(code: str) -> None:
    contract = _contract(code, code, code)
    result, report, _ = _audit(contract)
    assert result.verdict == "MATCH_DECLARED", (
        f"{code}: expected MATCH_DECLARED, got {result.verdict}"
    )
    assert report["contracts"]["strategy"]["currency"] == code


@pytest.mark.parametrize(
    "code", ["XAU", "XAG", "XPT", "XPD", "XXX", "XDR", "XAF", "CLF", "BOV"]
)
def test_special_and_fund_codes_accepted_by_model(code: str) -> None:
    contract = SeriesContract(**_series(code))
    assert contract.currency == code


def _reference_codes() -> list[str]:
    fixture = REPO / "tests/fixtures/iso4217_list_one_2026-01-01.txt"
    return [
        line.strip()
        for line in fixture.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_iso4217_table_scope() -> None:
    from basismatch.currencies import ISO_4217_CODES

    required = {"USD", "EUR", "JPY", "GBP", "CHF", "CNY"}
    assert required <= ISO_4217_CODES
    # Fund, metal and special codes are current ISO 4217 codes.
    assert {"XAU", "XAG", "XPT", "XPD", "XXX", "XDR"} <= ISO_4217_CODES
    assert not ({"AAA", "ZZZ", "ABC", "BTC"} & ISO_4217_CODES)
    # SIX ISO 4217 List One through Amendment 180 lists 178 codes.
    assert len(ISO_4217_CODES) == 178
    assert all(
        len(code) == 3 and code.isalpha() and code.isupper()
        for code in ISO_4217_CODES
    )


def test_iso4217_codes_equal_pinned_six_reference() -> None:
    from basismatch.currencies import ISO_4217_CODES

    reference = _reference_codes()
    assert reference == sorted(reference), "fixture must stay sorted"
    assert len(reference) == 178
    assert ISO_4217_CODES == set(reference), (
        f"extra={sorted(ISO_4217_CODES - set(reference))} "
        f"missing={sorted(set(reference) - ISO_4217_CODES)}"
    )


# --- FIX-R1-02b: SIX List One contents (Amendments 176/179/180) -----------


@pytest.mark.parametrize("code", ["ANG", "BGN", "CUC"])
def test_historic_list_three_codes_are_invalid(code: str) -> None:
    # ANG (Amendment 176, withdrawn 2025-03-31), BGN (Amendment 180,
    # withdrawn 2026-01-01) and CUC (withdrawn 2021-06) are List Three.
    contract = _contract(code, code, code)
    result, report, _ = _audit(contract)
    assert result.verdict == "INVALID", (
        f"{code}: expected INVALID, got {result.verdict}"
    )
    assert report["contracts"]["strategy"]["currency"] is None
    with pytest.raises(ValidationError):
        SeriesContract(**_series(code))


def test_xad_accepted_end_to_end() -> None:
    # XAD (Arab Accounting Dinar, numeric 396) joined List One by
    # Amendment 179.
    contract = _contract("XAD", "XAD", "XAD")
    result, report, _ = _audit(contract)
    assert result.verdict == "MATCH_DECLARED", (
        f"XAD: expected MATCH_DECLARED, got {result.verdict}"
    )
    assert report["contracts"]["strategy"]["currency"] == "XAD"


# --- schema and runtime agree ---------------------------------------------


def test_contract_schema_rejects_aaa() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(
        (REPO / "schemas/basismatch.contract.v1.schema.json").read_text()
    )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_contract("AAA", "AAA", "AAA"), schema)
    # A real code still validates.
    jsonschema.validate(_contract("JPY", "JPY", "JPY"), schema)


def test_schema_currency_enum_matches_runtime_set() -> None:
    from basismatch.currencies import ISO_4217_CODES

    expected = sorted(ISO_4217_CODES)
    # Runtime set, both schema enums and the pinned SIX reference agree.
    assert expected == _reference_codes()
    for name in (
        "schemas/basismatch.contract.v1.schema.json",
        "schemas/basismatch.report.v1.schema.json",
    ):
        schema = json.loads((REPO / name).read_text())
        currency = schema["$defs"]["currency"]
        assert currency["enum"] == expected, name
        assert currency["pattern"] == "^[A-Z]{3}(?![\\s\\S])", name
