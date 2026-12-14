"""Run without arguments in baseline, then pass its stdout file to candidate."""
import json
import sys
from itertools import product
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from basismatch import io
from basismatch.audit import audit_bundle

schema = Draft202012Validator(json.loads(Path("schemas/basismatch.report.v1.schema.json").read_text()),
                              format_checker=FormatChecker())


def preset(letter):
    folder = Path("examples/BM-" + letter)
    return (folder / "returns.csv").read_text(), (folder / "contract.json").read_text()


def run(data, contract):
    result, report, output = io.run_audit(data, contract)
    schema.validate(report)
    assert result.verdict == report["verdict"]
    return result, report, output


def gate(report, verdict, raw=False, normalized=False):
    assert report["verdict"] == verdict
    expected = set()
    if raw:
        expected.update(("strategy_raw", "benchmark_raw", "raw_spread"))
    if normalized:
        expected.update(("strategy_normalized", "benchmark_normalized", "normalized_spread"))
    values = report["cumulative"]
    assert len(values) == 6 and {k for k, v in values.items() if v is not None} == expected


def reorder(obj, offset):
    if not isinstance(obj, dict):
        return obj
    keys = list(obj)
    pos = offset % len(keys)
    return {k: reorder(obj[k], offset) for k in keys[pos:] + keys[:pos]}


snapshots = {}
for letter in "ABCDEFG":
    data, text = preset(letter)
    report = run(data, text)[1]
    rendered = io.report_to_json(report)
    assert rendered == io.report_to_json(run(data, text)[1])
    snapshots[letter] = json.loads(rendered)
if len(sys.argv) == 1:
    print(json.dumps(snapshots))
    sys.exit()

baseline = json.loads(Path(sys.argv[1]).read_text())
for letter, report in snapshots.items():
    assert "units" not in baseline[letter]["waterfall"]
    assert report["waterfall"].pop("units") == "decimal_return"
    assert report == baseline[letter], letter
    verdict = "MATCH_DECLARED" if letter in "EF" else (
        "MISMATCH_UNRESOLVED" if letter == "C" else "RECONCILED")
    gate(report, verdict, letter not in "CG", letter != "C")
    data, text = preset(letter)
    for offset in range(1, 9):
        changed = json.dumps(reorder(json.loads(text), offset))
        assert run(data, changed)[1]["input_sha256"] == report["input_sha256"]
    print(letter, verdict, report["input_sha256"])

data, text = preset("F")
fields = ("reported_cumulative_return", "reported_cumulative_method")
for mask in range(16):
    obj = json.loads(text)
    for bit, (side, field) in enumerate(product(obj["series"], fields)):
        if mask & (1 << bit):
            obj["series"][side][field] = None
    changed = json.dumps(obj)
    # Model defaults and explicit None must have the same canonical representation.
    bundle = io.load_bundle(data, text)
    bundle.contract = type(bundle.contract).model_validate(obj)
    model_report = io.build_report(bundle, audit_bundle(bundle), None)
    assert model_report["input_sha256"] == baseline["F"]["input_sha256"]
    wire = run(data, changed)[1]
    if mask:
        gate(wire, "INVALID")
        assert wire["input_sha256"] != baseline["F"]["input_sha256"]
    else:
        gate(wire, "MATCH_DECLARED", True, True)

for key in ("calendar_id", "fee_basis", "source_name", "target"):
    obj = json.loads(text)
    benchmark = obj["series"]["benchmark"]
    if key == "source_name":
        del benchmark[key]
        gate(run(data, json.dumps(obj))[1], "UNKNOWN")
    elif key == "target":
        obj[key]["fee_basis"] = "gross"
        result, report, output = run(data, json.dumps(obj))
        gate(report, "MATCH_DECLARED", True)
        assert output is None and any("Re-expression" in w for w in result.warnings)
    else:
        benchmark[key] = "gross" if key == "fee_basis" else "OTHER"
        result, report, output = run(data, json.dumps(obj))
        gate(report, "MISMATCH_UNRESOLVED")
        assert result.raw_spread is not None and output is None
components, source = preset("E")
obj = json.loads(source)
obj["target"]["fee_basis"] = "gross"
result, report, output = run(components, json.dumps(obj))
gate(report, "MATCH_DECLARED", True, True)
assert output and result.evidence_level == "component_reconciled"
assert report["cumulative"]["raw_spread"] != report["cumulative"]["normalized_spread"]
print(report["cumulative"])
print("R07 and R16 passed")

url = "https://example.org/home/guide"
free = ("label", "source_name", "methodology_url", "calendar_id", "valuation_cutoff", "fx_fixing")
failed = []
for path in (
    "/home/Private Data/End SECRET", "/home/Private (SECRET)/data.csv",
    r"C:\Private Data (Q1)\End SECRET", r"\\server\Private Share\(SECRET) final.csv",
    "~/Private (Q1)/End SECRET", '"/home/Private (Q1)/End SECRET"',
    "/home/Private Data/Report.v2 (SECRET)", "~/O'Brien (SECRET)/data.csv",
    r"\\server\Private Share\Report.v2 SECRET",
):
    leaks = [0] * 4
    for side, field in product(("strategy", "benchmark"), free):
        obj = json.loads(text)
        obj["series"][side][field] = "from:" + path
        _, report, output = run(data, json.dumps(obj))
        echo = report["contracts"][side][field]
        leaks[0] += "SECRET" in echo
        if field in free[3:]:
            diff = next(d for d in report["differences"] if d["field"] == field)
            assert diff[side + "_value"] == echo
            leaks[1] += "SECRET" in diff[side + "_value"]
        leaks[2] += "SECRET" in (output or "")
        del obj["base_currency"]
        partial = run(data, json.dumps(obj))[1]
        gate(partial, "UNKNOWN")
        leaks[3] += "SECRET" in io.report_to_json(partial)
    bundle = io.load_bundle(data, text)
    result = audit_bundle(bundle)
    result.warnings = [f"see {path} {url}"]
    report = io.build_report(bundle, result, None)
    schema.validate(report)
    warning = report["warnings"][0]
    assert url in warning
    print(path, leaks, echo, warning)
    if any(leaks) or "SECRET" in warning:
        failed.append(path)
if failed:
    sys.exit(f"R04 STILL OPEN on {len(failed)} paths")
