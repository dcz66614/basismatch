"""Local synthetic candidate observations. Assertions pin the behavior under review."""
import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from basismatch.io import report_to_json, run_audit_data
from basismatch.models import parse_contract_json


def verify_packs():
    packs = {p.name: p.read_text() for p in ROOT.glob("REVIEW_PACK_*.md")}
    files = []
    for line in (ROOT / "REVIEW_INDEX.md").read_text().splitlines():
        if not line.startswith("| ") or "REVIEW_PACK_" not in line:
            continue
        name, digest, count, pack = map(str.strip, line.strip("|").split("|"))
        data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, name
        assert data.decode().rstrip() in packs[pack], name
        files.append(name)
    assert len(set(files)) == 48 and len(packs) == 7
    print("Pack contents and hashes OK", len(files))


def fixture(letter):
    folder = ROOT / "examples" / ("BM-" + letter)
    return (folder / "returns.csv").read_text(), (folder / "contract.json").read_text()


def schema(kind):
    return Draft202012Validator(json.loads(
        (ROOT / f"schemas/basismatch.{kind}.v1.schema.json").read_text()))


report_schema = schema("report")
wire = schema("contract")


def audit(csv, contract):
    result, report, rows = run_audit_data(csv, contract)
    report_schema.validate(report)
    assert report_to_json(report) == report_to_json(run_audit_data(csv, contract)[1])
    if result.verdict in {"UNKNOWN", "INVALID", "MISMATCH_UNRESOLVED"}:
        assert rows is None and not any(report["cumulative"].values())
    return report


def controls():
    for letter in "ABCDEFG":
        csv, contract = fixture(letter)
        report = audit(csv, contract)
        assert report["input_sha256"] == audit(csv, json.dumps(
            json.loads(contract), sort_keys=True))["input_sha256"]
        c = report["cumulative"]
        w = report["waterfall"]
        assert w["units"] == "decimal_return"
        if w["steps"]:
            steps = w["steps"]
            start = D(steps[0]["spread_before"])
            end = D(steps[-1]["spread_after"])
            if c["raw_spread"] is not None:
                assert start == D(c["raw_spread"])
            assert end == D(c["normalized_spread"])
            assert abs(sum(D(s["effect"]) for s in steps) - (end-start)) <= D("1e-10")
        if letter == "A":
            assert [D(c[k]) for k in ("strategy_raw", "benchmark_raw", "benchmark_normalized",
                                      "raw_spread", "normalized_spread")] == list(map(D, (
                ".024060048375", ".019494", ".025585088", ".004566048375", "-.001525039625")))
            assert [f"{D(c[k])*100:.8f}" for k in ("raw_spread", "normalized_spread")] == [
                "0.45660484", "-0.15250396"]
            assert report["reconciliation"]["first_divergence_date"] == "2025-01-03"
    csv, text = fixture("G")
    for changed in (csv.replace("1.08,", ",", 1), csv.replace(",0.25,", ",,", 1),
                    csv.replace(",0.0008", ",", 1), csv.replace("2025-01-03", "2025-01-02", 1)):
        assert audit(changed, text)["verdict"] == "MISMATCH_UNRESOLVED"
    obj = json.loads(text)
    del obj["series"]["strategy"]["currency"]
    assert audit(csv, json.dumps(obj))["verdict"] == "UNKNOWN"
    assert audit(csv.replace("1.08,", "0,", 1), json.dumps(obj))["verdict"] == "INVALID"
    obj["series"]["strategy"]["currency"] = None
    assert audit(csv, json.dumps(obj))["verdict"] == "INVALID"
    print("Controls OK")


def findings():
    csv, text = fixture("F")
    for token in ("https://example.invalid/doc?file=/home/SYNTHETIC/ledger.csv",
                  "https://example.invalid/doc,https://SYNTHETIC:dummy@example.invalid/doc"):
        altered = text.replace("synthetic", token, 1)
        report = audit(csv, altered)
        assert token in report_to_json(report)
        print("RR2-01 retained", report["contracts"]["strategy"]["source_name"])
    duplicate = text.replace('"currency": "USD"', '"currency":"EUR","currency":"USD"', 1)
    reverse = duplicate.replace('"EUR","currency":"USD"', '"USD","currency":"EUR"')
    pair = [audit(csv, value) for value in (duplicate, reverse)]
    assert pair[0]["input_sha256"] == audit(csv, text)["input_sha256"]
    print("RR2-02", [r["verdict"] for r in pair])
    assert [r["verdict"] for r in pair] == ["MATCH_DECLARED", "UNKNOWN"]
    alias = text.replace('"schema"', '"schema_version"')
    obj = json.loads(text)
    del obj["target"]["compounding"]
    blank = json.loads(text)
    blank["series"]["strategy"]["label"] = ""
    for case, value, valid, verdict in (
        ("RR2-03", alias, False, "MATCH_DECLARED"),
        ("RR2-04", json.dumps(obj), True, "MATCH_DECLARED"),
        ("RR2-05", json.dumps(blank), True, "INVALID"),
    ):
        observed = audit(csv, value)["verdict"]
        print(case, "schema accepts", wire.is_valid(json.loads(value)), observed)
        assert wire.is_valid(json.loads(value)) == valid and observed == verdict
    malformed = text.replace('"USD"', '"SYNTHETIC_MARKER"', 1)
    assert "SYNTHETIC_MARKER" not in report_to_json(audit(csv, malformed))
    try:
        parse_contract_json(malformed)
    except ValueError as error:
        assert "SYNTHETIC_MARKER" in str(error)
        print("RR2-06 direct JSON parser exception includes marker")
    else:
        raise AssertionError("expected rejection")


if __name__ == "__main__":
    verify_packs()
    with patch("socket.socket", side_effect=AssertionError("unexpected socket")) as blocked:
        controls()
        findings()
        blocked.assert_not_called()
