"""Run from repository root with PYTHONPATH=src. Synthetic observations at T013."""
import json
from decimal import Decimal as D
from pathlib import Path

from jsonschema import Draft202012Validator as Validator, FormatChecker
from basismatch import io, models
from basismatch.ui_components import build_curve_data


def validator(kind):
    path = Path(f"schemas/basismatch.{kind}.v1.schema.json")
    return Validator(json.loads(path.read_text()), format_checker=FormatChecker())


def preset(letter):
    folder = Path("examples") / ("BM-" + letter)
    return (folder / "returns.csv").read_text(), json.loads((folder / "contract.json").read_text())


schema = validator("report")


def observe(csv, contract):
    args = csv, json.dumps(contract)
    result, report, output = io.run_audit(*args)
    encoded = io.report_to_json(report).encode()
    schema.validate(json.loads(encoded))
    assert encoded == io.report_to_json(io.run_audit(*args)[1]).encode()
    return result, report, output


for letter in "ABCDEFG":
    result, report, output = observe(*preset(letter))
    print(letter, result.verdict, "schema and repeat OK")

csv, c = preset("E")
c["target"]["fee_basis"] = "gross"
r, p, _ = observe(csv, c)
print("closure", r.raw_spread, r.waterfall[0].spread_before,
      sum(s.effect for s in r.waterfall) - (r.normalized_spread - r.raw_spread))

csv, c = preset("E")
bad = csv.replace("strategy,0.015,", "strategy,0.016,")
partial = bad.replace("benchmark,0.012,0.0105,", "benchmark,0.012,,")
r, p, out = observe(partial, c)
print("one-sided", r.verdict, p["reconciliation"], bool(out))
bad = bad.replace("strategy,-0.01,", "strategy,-0.03,")
r, p, out = observe(bad, c)
print("two errors", r.verdict, r.raw_spread, p["cumulative"], p["reconciliation"])
c["series"]["benchmark"]["reported_cumulative_method"] = "geometric"
r, p, _ = observe(csv, c)
print("wrong method", r.warnings, p["differences"])

csv, c = preset("G")
csv = csv.replace(",0.0008", ",")
r, p, out = observe(csv, c)
print("missing net fee", r.verdict, r.evidence_level, r.max_reconstruction_error, bool(out))

csv, c = preset("F")
for side in c["series"].values():
    side.update(currency="EUR")
r, p, _ = observe(csv, c)
print("no fixing", r.verdict, r.raw_spread, p["cumulative"])
csv, c = preset("F")
c["series"]["strategy"]["source_name"] = "source:/home/synthetic/data.csv"
print("path", observe(csv, c)[1]["contracts"]["strategy"]["source_name"])
marker = "91.234%"
for parser in (models.parse_returns_csv, lambda text: io.load_bundle(text, json.dumps(c))):
    try:
        parser(csv.replace("0.008", marker))
    except ValueError as exc:
        print(parser.__name__, "echo", marker in str(exc))
    else:
        raise AssertionError("accepted percent")

for value in (0.25, 1, None, "1_2"):
    c["series"]["strategy"]["reported_cumulative_return"] = value
    try:
        io.load_bundle(csv, json.dumps(c))
    except ValueError:
        print(value, "rejected,", observe(csv, c)[0].verdict, "report")
    else:
        print(value, "accepted, schema valid?", validator("contract").is_valid(c))

csv, c = preset("F")
for key in ("currency", "return_basis", "fee_basis"):
    side = c["series"]["strategy"]
    old = side.pop(key)
    try:
        print(key, observe(csv, c)[0].verdict)
    except ValueError as exc:
        print(key, exc)
    side[key] = old

padded = csv.ljust(5 * 1024**2, "\n")
io.load_bundle(padded, json.dumps(c))
try:
    io.load_bundle(padded + "\n", json.dumps(c))
except ValueError as exc:
    print("5 MiB accepted, +1", exc)
else:
    raise AssertionError("accepted excess byte")

bundle = io.load_bundle(csv, json.dumps(c))
values = [D("0.1"), D("0.21")]
print("UI inferred", build_curve_data([], values, values,
      [x.date for x in bundle.strategy_rows[:2]])["series"]["raw_strategy"]["period_return"])

from basismatch.audit import audit_bundle
bundle.returns.append(bundle.strategy_rows[0])
r = audit_bundle(bundle)
p = io.build_report(bundle, r, None)
schema.validate(p)
print("duplicate direct", r.verdict, p["coverage"], p["cumulative"]["raw_spread"])

from unittest.mock import patch
from streamlit.testing.v1 import AppTest
with patch.object(io, "normalized_to_csv_text", wraps=io.normalized_to_csv_text) as as_csv, \
     patch.object(io, "report_to_json", wraps=io.report_to_json) as as_json:
    app = AppTest.from_file(str(Path("src/basismatch/app.py").resolve()), default_timeout=60).run()
    app.selectbox(key="source").select("BM-A").run()
    next(b for b in app.button if b.label == "Run audit").click().run()
    assert not app.exception
    print("before download", as_csv.call_count, as_json.call_count)

import runpy
main = runpy.run_path("scripts/benchmark_runtime.py")["main"]
with patch.dict(main.__globals__, benchmark=lambda n: 4.0):
    print("simulated target miss, main returns", main())
