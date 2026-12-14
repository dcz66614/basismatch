"""Run with PYTHONPATH=src from the repository root on synthetic presets."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from streamlit.testing.v1 import AppTest

from basismatch import io, models
from basismatch.audit import audit_bundle


def validator(kind):
    path = Path(f"schemas/basismatch.{kind}.v1.schema.json")
    return Draft202012Validator(json.loads(path.read_text()), format_checker=FormatChecker())


schema = validator("report")
wire = validator("contract")
folder = Path("examples/BM-F")
csv = (folder / "returns.csv").read_text()
text = (folder / "contract.json").read_text()


def check(data=csv, contract=text, expected=None):
    result, report, output = io.run_audit(data, contract)
    schema.validate(report)
    assert result.verdict == report["verdict"]
    assert expected is None or expected == result.verdict
    assert report["waterfall"]["units"] == "decimal_return"
    if result.verdict in ("UNKNOWN", "INVALID") or expected == "MISMATCH_UNRESOLVED":
        assert all(v is None for v in report["cumulative"].values())
    return report, output


def rejected(call, *args):
    try:
        call(*args)
    except ValueError as exc:
        return str(exc)
    raise AssertionError(call)


for value in (0.25, True, "1.", ".5", "+1", " 0.25", "1e2"):
    c = json.loads(text)
    c["series"]["strategy"]["reported_cumulative_return"] = value
    assert wire.is_valid(c) == (value == "1e2"), value
    if value == "1e2":
        bundle = io.load_bundle(csv, json.dumps(c))
        assert bundle.contract.series.strategy.reported_cumulative_return == 100
        wire.validate(json.loads(bundle.contract.model_dump_json(by_alias=True)))
    else:
        rejected(io.load_bundle, csv, json.dumps(c))
        check(csv, json.dumps(c), "INVALID")
print("R09 JSON OK")

for data, marker in [
    (csv.replace("0.008", v), v) for v in ("1_2", "+0.01", "PRIVATE" * 25000)
] + [
    (csv.replace("fee_drag", h), "PRIVATE")
    for h in ("PRIVATE", "PRIVATE,PRIVATE")
] + [(csv.replace("2025-01-03", "PRIVATE-date", 1), "PRIVATE")]:
    direct = rejected(models.parse_returns_csv, data)
    wrapped = rejected(io.load_bundle, data, text)
    report, _ = check(data, text, "INVALID")
    assert report["warnings"]
    assert marker[:7] not in direct + wrapped + str(report["warnings"])
    print(direct, wrapped, report["warnings"])

for key in ("calendar_id", "valuation_cutoff", "source_name", "currency",
            "fee_basis", "return_basis", "target.return_basis", "target.fee_basis",
            "base_currency"):
    c = json.loads(text)
    parent = c if key == "base_currency" else (
        c["target"] if "." in key else c["series"]["benchmark"])
    del parent[key.split(".")[-1]]
    absent = json.dumps(c)
    check(csv, absent, "UNKNOWN")
    check(csv, absent[:-1], "INVALID")
    check(csv.replace("0.008", "oops"), absent, "INVALID")
    c["series"]["strategy"]["currency"] = "usd"
    check(csv, json.dumps(c), "INVALID")
print("R05 matrix OK")

bundle = io.load_bundle(csv, text)
bundle.returns.extend([bundle.strategy_rows[0], bundle.benchmark_rows[1]])
p = io.build_report(bundle, audit_bundle(bundle), None)
schema.validate(p)
assert p["coverage"]["duplicate_rows"] == 2 and p["verdict"] == "INVALID"
assert all(v is None for v in p["cumulative"].values())
p, _ = check(csv.replace("2025-01-07,benchmark", "2025-01-08,benchmark"),
             text, "MISMATCH_UNRESOLVED")
assert p["coverage"]["missing_rows"] == 2
print("R07 OK")

url = "https://example.org/home/guide"
for path in (r"C:\Private Folder\SECRET.csv", r"\\server\share\SECRET.csv",
             "~/Private/SECRET.csv", "/home/Private Data/SECRET file.csv",
             "/home/Private Data/End SECRET", "/home/Private (SECRET)/data.csv"):
    for field in ("label", "source_name", "fx_fixing", "calendar_id"):
        c = json.loads(text)
        c["series"]["strategy"].update({field: "from:" + path}, methodology_url=url)
        p, output = check(csv, json.dumps(c))
        rendered = io.report_to_json(p)
        assert url in rendered and "SECRET" not in (output or "")
        print(field, p["contracts"]["strategy"][field], bool(output),
              [d["field"] for d in p["differences"]], "LEAK" if "SECRET" in rendered else "OK")

app = AppTest.from_file(str(Path("src/basismatch/app.py").resolve()), default_timeout=60).run()
app.file_uploader(key="returns_0").upload("returns.csv", csv.encode())
app.file_uploader(key="contract_0").upload("contract.json", absent.encode()).run()
next(b for b in app.button if b.label == "Run audit").click().run()
assert not app.exception and not app.error and app.session_state["phase"] == "RESULT"
assert "UNKNOWN" in app.warning[0].value
print(app.warning[0].value)

c = json.loads(text)
c["series"]["benchmark"]["fee_basis"] = "gross"
p, output = check(csv, json.dumps(c))
print("Same-currency fee difference", p["verdict"], p["cumulative"])
