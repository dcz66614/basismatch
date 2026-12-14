# Review Pack 24

## `tests/unit/test_schema.py`
```
"""T002 schema/contract tests: positive parsing and negative rejection.

Negative cases anchor to PROJECT_BOOK 5.4/6.6 and plan 4.4.1: every invalid
input must be rejected explicitly, never silently coerced.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from basismatch.currencies import ISO_4217_CODES
from basismatch.models import (
    ContractFile,
    ReturnRow,
    check_date_uniqueness_and_order,
    date_set_differences,
    parse_contract_json,
    parse_returns_csv,
)

REPO = Path(__file__).resolve().parents[2]

VALID_CONTRACT = {
    "schema": "basismatch.contract/1",
    "frequency": "daily",
    "date_semantics": "period_end",
    "calendar_policy": "exact",
    "base_currency": "USD",
    "target": {"return_basis": "net_total", "fee_basis": "net", "compounding": "geometric"},
    "series": {
        "strategy": {
            "label": "AI Strategy",
            "return_basis": "net_total",
            "fee_basis": "net",
            "currency": "USD",
            "calendar_id": "NYSE",
            "valuation_cutoff": "NYSE_CLOSE",
            "fx_fixing": None,
            "source_name": "synthetic",
            "methodology_url": None,
        },
        "benchmark": {
            "label": "DJIA Price Return",
            "return_basis": "price",
            "fee_basis": "gross",
            "currency": "USD",
            "calendar_id": "NYSE",
            "valuation_cutoff": "NYSE_CLOSE",
            "fx_fixing": None,
            "source_name": "synthetic",
            "methodology_url": None,
        },
    },
}

VALID_CSV = (
    "date,series_id,period_return,price_return,gross_dividend_yield,"
    "withholding_tax_rate,fx_rate_start,fx_rate_end,fee_drag\n"
    "2025-01-03,strategy,0.0115,0.01,0.002,0,,,0.0005\n"
    "2025-01-06,strategy,-0.0185,-0.02,0.002,0,,,0.0005\n"
    "2025-01-03,benchmark,0.01,0.01,0.002,0,,,0\n"
    "2025-01-06,benchmark,-0.02,-0.02,0.002,0,,,0\n"
)


def contract_with(mutator) -> dict:
    data = json.loads(json.dumps(VALID_CONTRACT))
    mutator(data)
    return data


# --- positive tests -------------------------------------------------------


def test_valid_contract_parses() -> None:
    contract = ContractFile.model_validate(VALID_CONTRACT)
    assert contract.base_currency == "USD"
    target = contract.to_audit_target()
    assert target.return_basis == "net_total"
    assert target.compounding == "geometric"


def test_valid_contract_json_text_parses() -> None:
    contract = parse_contract_json(json.dumps(VALID_CONTRACT))
    assert contract.series.benchmark.return_basis == "price"


def test_valid_csv_parses_to_decimal() -> None:
    rows = parse_returns_csv(VALID_CSV)
    assert len(rows) == 4
    assert rows[0].period_return == Decimal("0.0115")
    assert isinstance(rows[0].period_return, Decimal)
    assert rows[0].fx_rate_start is None
    check_date_uniqueness_and_order(rows)


def test_decimal_serializes_as_json_string() -> None:
    row = ReturnRow(date="2025-01-03", series_id="strategy", period_return="0.0115")
    payload = json.loads(row.model_dump_json())
    assert payload["period_return"] == "0.0115"


def test_minimal_csv_required_columns_only() -> None:
    rows = parse_returns_csv(
        "date,series_id,period_return\n2025-01-03,strategy,0.01\n"
    )
    assert rows[0].price_return is None
    assert rows[0].fee_drag is None


def test_date_set_differences_reports_gaps_without_raising() -> None:
    rows = parse_returns_csv(
        "date,series_id,period_return\n"
        "2025-01-03,strategy,0.01\n"
        "2025-01-06,strategy,0.02\n"
        "2025-01-03,benchmark,0.01\n"
    )
    strategy_only, benchmark_only = date_set_differences(rows)
    assert [d.isoformat() for d in strategy_only] == ["2025-01-06"]
    assert benchmark_only == []


def test_schema_files_exist_and_match_spec_enums() -> None:
    contract_schema = json.loads(
        (REPO / "schemas/basismatch.contract.v1.schema.json").read_text()
    )
    report_schema = json.loads(
        (REPO / "schemas/basismatch.report.v1.schema.json").read_text()
    )
    assert contract_schema["$id"] == "basismatch.contract/1"
    assert report_schema["$id"] == "basismatch.report/1"
    assert contract_schema["$defs"]["currency"]["enum"] == sorted(ISO_4217_CODES)
    assert report_schema["$defs"]["currency"]["enum"] == sorted(ISO_4217_CODES)
    # Both enums also equal the pinned SIX List One reference fixture.
    reference = [
        line.strip()
        for line in (
            REPO / "tests/fixtures/iso4217_list_one_2026-01-01.txt"
        ).read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    assert sorted(ISO_4217_CODES) == reference
    assert len(reference) == 178
    assert contract_schema["$defs"]["return_basis"]["enum"] == [
        "price",
        "gross_total",
        "net_total",
    ]
    assert set(report_schema["properties"]["verdict"]["enum"]) == {
        "MATCH_DECLARED",
        "RECONCILED",
        "MISMATCH_UNRESOLVED",
        "UNKNOWN",
        "INVALID",
    }
    for field in ("schema_version", "engine_version", "input_sha256", "waterfall"):
        assert field in report_schema["required"]


def test_contract_schema_validates_valid_contract() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / "schemas/basismatch.contract.v1.schema.json").read_text())
    jsonschema.validate(VALID_CONTRACT, schema)


@pytest.mark.parametrize(
    "comparable,basis,valid",
    [
        (False, "source_basis_diagnostic", True),
        (True, "comparable", True),
        (True, "source_basis_diagnostic", False),
        (False, "comparable", False),
    ],
)
def test_report_schema_validates_minimal_report(comparable, basis, valid) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / "schemas/basismatch.report.v1.schema.json").read_text())
    report = {
        "schema_version": "basismatch.report/1",
        "engine_version": "0.1.0",
        "input_sha256": "0" * 64,
        "verdict": "RECONCILED",
        "evidence_level": "component_reconciled",
        "target_contract": {
            "base_currency": "USD",
            "return_basis": "net_total",
            "fee_basis": "net",
            "compounding": "geometric",
        },
        "contracts": VALID_CONTRACT["series"],
        "differences": [],
        "coverage": {
            "first_date": "2025-01-03",
            "last_date": "2025-01-07",
            "strategy_rows": 3,
            "benchmark_rows": 3,
            "missing_rows": 0,
            "duplicate_rows": 0,
        },
        "cumulative": {
            "strategy_raw": "0.024060048375",
            "benchmark_raw": "0.019494",
            "strategy_normalized": "0.024060048375",
            "benchmark_normalized": "0.025585088",
            "raw_spread": "0.004566048375",
            "raw_spread_comparable": comparable,
            "raw_spread_basis": basis,
            "normalized_spread": "-0.001525039625",
        },
        "reconciliation": {"max_abs_error": "0", "first_divergence_date": "2025-01-03"},
        "waterfall": {
            "method": "sequential_telescope_v1",
            "units": "decimal_return",  # R-07 and PROJECT_BOOK §7.3
            "order": ["dividend_basis", "withholding", "fee", "fx", "compounding"],
            "steps": [],
            "order_dependence_note": "Attribution effects depend on the frozen step order.",
        },
        "warnings": [],
        "unsupported_features": [],
        "provenance": {"input_files": ["returns.csv", "contract.json"], "generated_by": "basismatch 0.1.0"},
    }
    if valid:
        jsonschema.validate(report, schema)
    else:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(report, schema)


@pytest.mark.parametrize("name", ["contract", "report"])
def test_draft_2020_12_schema(name) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / f"schemas/basismatch.{name}.v1.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)


@pytest.mark.parametrize(
    "value,schema_valid,runtime_valid",
    [
        ("1." + "1" * 80, False, False),
        ("1e-101", False, False),
        ("1." + "1" * 79, True, True),
        ("0.001e103", True, True),
        ("1e100", True, True),
        ("0.000123", True, True),
        ("1e101", True, False),
        ("1.0e-100", True, False),
    ],
    ids=[
        "coefficient-81", "negative-exponent-101", "coefficient-80", "positive-exponent-103",
        "exponent-100", "fraction-leading-zeros", "adjusted-out-of-bounds", "scale-out-of-bounds",
    ],
)
def test_contract_decimal_schema_bounds(value, schema_valid, runtime_valid) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / "schemas/basismatch.contract.v1.schema.json").read_text())
    data = contract_with(
        lambda d: d["series"]["strategy"].update(reported_cumulative_return=value)
    )
    if runtime_valid:
        parsed = parse_contract_json(json.dumps(data))
        assert parsed.series.strategy.reported_cumulative_return == Decimal(value)
    else:
        with pytest.raises(ValueError):
            parse_contract_json(json.dumps(data))
    assert jsonschema.Draft202012Validator(schema).is_valid(data) is schema_valid


def test_contract_decimal_coefficient_matches_decimal_tuple() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / "schemas/basismatch.contract.v1.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(schema["$defs"]["decimal_string"])
    values = ["0001", "12.3400", "0.000", "-0.00E-000100", "1e-000100"]
    for count in (1, 2, 79, 80, 81, 82):
        for leading in ("", "00", "00.000"):
            coefficient = "1" + "0" * (count - 1)
            values.append(leading + coefficient)
            if "." not in leading and count > 1:
                values.extend(
                    "-" + leading + coefficient[:split] + "." + coefficient[split:] + "e+103"
                    for split in (1, count - 1)
                )
    for value in values:
        assert validator.is_valid(value) == (len(Decimal(value).as_tuple().digits) <= 80), value


# --- negative tests: contract --------------------------------------------


def test_missing_required_contract_field_rejected() -> None:
    data = contract_with(lambda d: d.pop("base_currency"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_missing_series_contract_field_rejected() -> None:
    data = contract_with(lambda d: d["series"]["strategy"].pop("return_basis"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_bad_return_basis_enum_rejected() -> None:
    data = contract_with(lambda d: d["series"]["strategy"].update(return_basis="total"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_bad_fee_basis_enum_rejected() -> None:
    data = contract_with(lambda d: d["target"].update(fee_basis="after_tax"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_wrong_schema_const_rejected() -> None:
    data = contract_with(lambda d: d.update(schema="basismatch.contract/2"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_weekly_frequency_rejected() -> None:
    data = contract_with(lambda d: d.update(frequency="weekly"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_lowercase_currency_rejected() -> None:
    data = contract_with(lambda d: d.update(base_currency="usd"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_extra_contract_field_rejected() -> None:
    data = contract_with(lambda d: d.update(unexpected="x"))
    with pytest.raises(ValidationError):
        ContractFile.model_validate(data)


def test_third_series_rejected() -> None:
    def add(d):
        d["series"]["extra"] = d["series"]["strategy"]

    with pytest.raises(ValidationError):
        ContractFile.model_validate(contract_with(add))


# --- negative tests: numeric bounds (book 6.6) ----------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("period_return", "1%"),
        ("period_return", "-1"),
        ("period_return", "-1.5"),
        ("period_return", "NaN"),
        ("period_return", "Infinity"),
        ("period_return", "-Infinity"),
        ("period_return", ""),
        ("period_return", "abc"),
        ("price_return", "-1"),
        ("withholding_tax_rate", "1.5"),
        ("withholding_tax_rate", "-0.1"),
        ("fee_drag", "-0.001"),
        ("fx_rate_start", "0"),
        ("fx_rate_start", "-1.08"),
        ("fx_rate_end", "0"),
        ("gross_dividend_yield", "NaN"),
    ],
)
def test_invalid_numeric_values_rejected(field: str, value: str) -> None:
    kwargs = {"date": "2025-01-03", "series_id": "strategy", "period_return": "0.01"}
    kwargs[field] = value
    with pytest.raises(ValidationError):
        ReturnRow(**kwargs)


def test_float_period_return_rejected() -> None:
    with pytest.raises(ValidationError):
        ReturnRow(date="2025-01-03", series_id="strategy", period_return=0.01)


def test_bad_series_id_rejected() -> None:
    with pytest.raises(ValidationError):
        ReturnRow(date="2025-01-03", series_id="index", period_return="0.01")


def test_extra_row_field_rejected() -> None:
    with pytest.raises(ValidationError):
        ReturnRow(
            date="2025-01-03",
            series_id="strategy",
            period_return="0.01",
            volume="100",
        )


# --- negative tests: CSV structure and dates (book 5.4) -------------------


def test_csv_missing_required_column_rejected() -> None:
    with pytest.raises(ValueError, match="missing required columns"):
        parse_returns_csv("date,series_id\n2025-01-03,strategy\n")


def test_csv_unknown_column_rejected() -> None:
    with pytest.raises(ValueError, match="unknown columns"):
        parse_returns_csv(
            "date,series_id,period_return,volume\n2025-01-03,strategy,0.01,10\n"
        )


def test_csv_percent_text_rejected() -> None:
    with pytest.raises(ValueError, match="line 2"):
        parse_returns_csv("date,series_id,period_return\n2025-01-03,strategy,1%\n")


def test_csv_empty_required_cell_rejected() -> None:
    with pytest.raises(ValueError, match="line 2"):
        parse_returns_csv("date,series_id,period_return\n2025-01-03,strategy,\n")


def test_csv_invalid_date_rejected() -> None:
    with pytest.raises(ValueError, match="line 2"):
        parse_returns_csv("date,series_id,period_return\n2025-13-01,strategy,0.01\n")


def test_csv_non_iso_date_format_rejected() -> None:
    with pytest.raises(ValueError, match="line 2"):
        parse_returns_csv("date,series_id,period_return\n01/03/2025,strategy,0.01\n")


def test_duplicate_date_rejected() -> None:
    rows = parse_returns_csv(
        "date,series_id,period_return\n"
        "2025-01-03,strategy,0.01\n"
        "2025-01-03,strategy,0.02\n"
    )
    with pytest.raises(ValueError, match="Duplicate date"):
        check_date_uniqueness_and_order(rows)


def test_out_of_order_dates_rejected() -> None:
    rows = parse_returns_csv(
        "date,series_id,period_return\n"
        "2025-01-06,strategy,0.01\n"
        "2025-01-03,strategy,0.02\n"
    )
    with pytest.raises(ValueError, match="strictly increasing"):
        check_date_uniqueness_and_order(rows)


def test_same_date_across_series_is_allowed() -> None:
    rows = parse_returns_csv(VALID_CSV)
    check_date_uniqueness_and_order(rows)  # must not raise


@pytest.mark.parametrize("value", [1, None, "1_2", 0.25, True, "+1", "1.", ".5", " 1", "1\n"])
def test_r09_rejects_invalid_reported_cumulative_wire_values(value):
    data = contract_with(
        lambda d: d["series"]["strategy"].update(reported_cumulative_return=value)
    )
    with pytest.raises(ValueError):
        parse_contract_json(json.dumps(data))


def test_r09_accepts_decimal_string_on_wire_and_internal_numeric_types():
    data = contract_with(
        lambda d: d["series"]["strategy"].update(reported_cumulative_return="0.25")
    )
    assert parse_contract_json(json.dumps(data)).series.strategy.reported_cumulative_return == Decimal("0.25")
    for value in (1, Decimal("0.25")):
        data["series"]["strategy"]["reported_cumulative_return"] = value
        assert ContractFile.model_validate(data).series.strategy.reported_cumulative_return == value


def test_r09_rejects_csv_decimal_with_underscore():
    with pytest.raises(ValueError, match="line 2"):
        parse_returns_csv("date,series_id,period_return\n2025-01-03,strategy,1_2\n")


@pytest.mark.parametrize("value", [None, 42, False, []])
def test_r09_rejects_wrong_json_type_for_required_string(value):
    data = contract_with(lambda d: d["series"]["strategy"].update(source_name=value))
    with pytest.raises(ValueError, match=r"series\.strategy\.source_name"):
        parse_contract_json(json.dumps(data))
```


## `tests/unit/test_validate_presets.py`
```
"""Verify the preset validator reports mismatches through its exit status."""

from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from runpy import run_path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate_presets.py"


def test_all_presets_pass(capsys):
    assert run_path(str(_SCRIPT))["main"]() == 0
    assert "Summary: 7/7 passed" in capsys.readouterr().out


def test_rr4_02_waterfall_effect_sum_keeps_deciding_digits():
    validate_waterfall = run_path(str(_SCRIPT))["validate_waterfall"]
    order = ["dividend_basis", "withholding"]
    steps = [
        {"step": order[0], "spread_before": "0", "spread_after": "0",
         "effect": "0.00000000005000000000000000000000000001"},
        {"step": order[1], "spread_before": "0", "spread_after": "0", "effect": "5e-11"},
    ]
    failures = validate_waterfall("report", steps, order, "0", "0")
    assert len(failures) == 1
    assert "waterfall effect sum" in failures[0]


@pytest.mark.parametrize(("extra_effect", "last_effect", "status"), [
    ("1e-10", "1e-85", 1),
    ("-1e-85", "1e-85", 0),
])
def test_rr4_02_bm_b_long_precision_closure(monkeypatch, capsys, extra_effect, last_effect, status):
    main = run_path(str(_SCRIPT))["main"]
    namespace = main.__globals__
    run_audit = namespace["run_audit"]

    def run_audit_with_long_waterfall(*inputs):
        result, report, output = run_audit(*inputs)
        cumulative = report["cumulative"]
        with localcontext(prec=120):
            start = Decimal(cumulative["raw_spread"])
            end = Decimal(cumulative["normalized_spread"]) + Decimal("1e-85")
            change = end - start

        cumulative["normalized_spread"] = format(end, ".90f")
        # Astra's closure case puts the full spread change in the first step.
        steps = report["waterfall"]["steps"]
        effects = (format(change, ".90f"), extra_effect, last_effect, "0", "0")
        for step, effect in zip(steps, effects, strict=True):
            step.update(spread_before=cumulative["normalized_spread"],
                        spread_after=cumulative["normalized_spread"], effect=effect)
        steps[0]["spread_before"] = format(start, ".90f")
        return result, report, output

    monkeypatch.setitem(namespace, "PRESET_IDS", ("BM-B",))
    monkeypatch.setitem(namespace, "run_audit", run_audit_with_long_waterfall)
    assert main() == status
    output = capsys.readouterr().out
    if status:
        assert "BM-B FAIL — report waterfall effect sum=" in output
    else:
        assert "BM-B PASS" in output


def test_rr4_02_waterfall_step_and_endpoint_subtractions_keep_deciding_digits():
    validate_waterfall = run_path(str(_SCRIPT))["validate_waterfall"]
    with localcontext(prec=120):
        end = format(Decimal(2) + Decimal("1e-85"), ".90f")
    steps = [{"step": "dividend_basis", "spread_before": "1", "spread_after": end,
              "effect": "0.9999999999"}]

    failures = validate_waterfall("report", steps, ["dividend_basis"], "1", end)
    assert len(failures) == 2
    assert "waterfall effect at dividend_basis" in failures[0]
    assert "waterfall effect sum" in failures[1]


@pytest.mark.parametrize(
    ("path", "value", "diagnostic"),
    [
        (("differences", 0, "field"), "currency", "difference fields"),
        (("waterfall", "order", 0), "fx", "waterfall order"),
        (("waterfall", "steps", 0, "step"), "fx", "waterfall step order"),
        (("waterfall", "steps", 0, "spread_before"), "0.5", "waterfall raw endpoint"),
        (("waterfall", "steps", 4, "spread_after"), "0.5", "waterfall normalized endpoint"),
        (("waterfall", "steps", 1, "spread_before"), "0.5", "waterfall discontinuity"),
        (("waterfall", "steps", 0, "effect"), "0.5", "waterfall effect"),
        (("reconciliation", "first_divergence_date"), "2025-01-06", "first divergence"),
        (("evidence_level",), "declaration_only", "evidence_level"),
    ],
)
def test_preset_mismatch_exits_nonzero(monkeypatch, capsys, path, value, diagnostic):
    main = run_path(str(_SCRIPT))["main"]
    namespace = main.__globals__
    run_audit = namespace["run_audit"]
    audit_bundle = namespace["audit_bundle"]
    preset_id = "BM-F" if path[0] == "reconciliation" else "BM-A"

    def run_audit_with_mismatch(*inputs):
        result, report, output = run_audit(*inputs)
        location = report
        for key in path[:-1]:
            location = location[key]
        location[path[-1]] = value
        if path[0] == "reconciliation":
            result.first_divergence_date = date.fromisoformat(value)
        return result, report, output

    def audit_bundle_with_mismatch(bundle):
        result = audit_bundle(bundle)
        # Check the stored date even when both entry points agree on a wrong date.
        result.first_divergence_date = date.fromisoformat(value)
        return result

    monkeypatch.setitem(namespace, "PRESET_IDS", (preset_id,))
    monkeypatch.setitem(namespace, "run_audit", run_audit_with_mismatch)
    if path[0] == "reconciliation":
        monkeypatch.setitem(namespace, "audit_bundle", audit_bundle_with_mismatch)
    assert main() == 1
    output = capsys.readouterr().out
    assert f"{preset_id} FAIL" in output
    assert diagnostic in output
```
