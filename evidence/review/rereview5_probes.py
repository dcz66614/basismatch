"""Run from repository root with PYTHONPATH=src."""
import csv
import hashlib
import json
import re
from decimal import Decimal as D, localcontext
from math import prod
from pathlib import Path

from jsonschema import Draft202012Validator
from basismatch.io import run_audit
from basismatch.models import parse_contract_json

index = Path("REVIEW_INDEX.md").read_text()
entries = re.findall(r"\| (\S+) \| (\w{64}) \| \d+ \| (REVIEW_PACK_\d+.md)", index)
assert len(entries) == 48
for name, digest, pack in entries:
    data = Path(name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest, name
    assert data.rstrip() in Path(pack).read_bytes(), name
print("48 indexed files verified")


def validator(kind):
    return Draft202012Validator(json.loads(Path(f"schemas/basismatch.{kind}.v1.schema.json").read_text()))


contract, report = map(validator, ("contract", "report"))
base = json.loads(Path("examples/BM-E/contract.json").read_text())
counts = [0, 0]


def compare(obj):
    valid = contract.is_valid(obj)
    try:
        parse_contract_json(json.dumps(obj))
        accepted = True
    except ValueError:
        accepted = False
    assert valid == accepted, obj
    counts[valid] += 1


def walk(obj, schema):
    if "$ref" in schema:
        schema = contract.schema["$defs"][schema["$ref"].split("/")[-1]]
    for key, sub in schema.get("properties", {}).items():
        original = obj.pop(key)
        compare(base)
        domain = contract.schema["$defs"][sub["$ref"].split("/")[-1]] if "$ref" in sub else sub
        for value in [None, "", " ", *domain.get("enum", [])]:
            obj[key] = value
            compare(base)
        obj[key] = original
        walk(original, sub)


walk(base, contract.schema)
print("schema rejected/accepted", counts)
for letter in "ABCDEFG":
    folder = Path("examples/BM-" + letter)
    data, meta = [(folder / f).read_text() for f in ("returns.csv", "contract.json")]
    expected = json.loads((folder / "expected.json").read_text())
    result, output, _ = run_audit(data, meta)
    report.validate(output)
    assert result.verdict == expected["expected_verdict"]
    c = output["cumulative"]
    steps = output["waterfall"]["steps"]
    with localcontext() as ctx:
        ctx.prec = 80
        rows = list(csv.DictReader(data.splitlines()))
        def cumulative(side, normalized=False):
            factors = []
            for row in rows:
                if row["series_id"] != side:
                    continue
                value = D(row["period_return"])
                if normalized:
                    value = D(row["price_return"]) + D(".003") * D(".75") - D(row["fee_drag"])
                factors.append(1 + value)
            growth = prod(factors)
            if normalized and side == "strategy":
                growth = growth * 110 / 108
            return growth - 1

        raw = cumulative("strategy") - cumulative("benchmark")
        for key, anchor in expected.items():
            if key.endswith("spread"):
                field = "normalized_spread" if key == "normalized_spread" else "raw_spread"
                assert D(c[field]) == D(anchor)
            elif "cumulative" in key:
                side = key.split("_")[0]
                if "normalized" in key:
                    assert D(c[side + "_normalized"]) == D(anchor)
                else:
                    assert cumulative(side) == D(anchor)
                    if c[side + "_raw"] is not None:
                        assert D(c[side + "_raw"]) == D(anchor)
            elif key.endswith("arithmetic_sum"):
                assert sum(D(r["period_return"]) for r in rows
                           if r["series_id"] == "benchmark") == D(anchor)
        if steps:
            start = D(c["raw_spread"]) if c["raw_spread"] else raw
            assert start == raw
            for step in steps:
                assert D(step["spread_before"]) == start
                start += D(step["effect"])
                assert abs(start - D(step["spread_after"])) <= D("1e-10")
            assert abs(start - D(c["normalized_spread"])) <= D("1e-10")
        if letter == "G":
            assert c["raw_spread"] is None
            assert abs(cumulative("strategy", True) - cumulative("benchmark", True)
                       - D(c["normalized_spread"])) < D("1e-27")
        if letter == "A":
            assert list(map(c.get, ["strategy_raw", "benchmark_raw", "benchmark_normalized",
                                    "raw_spread", "normalized_spread"])) == [
                "0.024060048375", "0.019494", "0.025585088", "0.004566048375", "-0.001525039625"]
    print(letter, result.verdict, len(steps))
    if letter == "B":
        for suffix in ["", "00000000000000000001"]:
            changed = data.replace(",0.014,", ",0.0140000001" + suffix + ",", 1)
            verdict = run_audit(changed, meta)[0].verdict
            print("tolerance", suffix or "equal", verdict)
            assert (verdict == "RECONCILED") == (not suffix)
