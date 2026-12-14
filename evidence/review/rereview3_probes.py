"""Astra round 3. Run from repository root with PYTHONPATH=src."""
import hashlib
import json
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path

from jsonschema import Draft202012Validator as Validator
from basismatch.io import run_audit, load_bundle, build_report
from basismatch.models import parse_contract_json, parse_returns_csv

packs = {p.name: p.read_text() for p in Path().glob("REVIEW_PACK_*.md")}
count = 0
for line in Path("REVIEW_INDEX.md").read_text().splitlines()[6:]:
    if not line.startswith("| "):
        continue
    name, digest, _, pack = map(str.strip, line.split("|")[1:5])
    data = Path(name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest
    assert data.decode().rstrip() in packs[pack], name
    count += 1
assert count == 48 and len(packs) == 8

def schema(kind):
    return json.loads(Path(f"schemas/basismatch.{kind}.v1.schema.json").read_text())

cs, rs = schema("contract"), schema("report")
cv, rv = Validator(cs), Validator(rs, format_checker=Validator.FORMAT_CHECKER)
for letter in "ABCDEFG":
    folder = Path("examples/BM-" + letter)
    csv, raw = [(folder / name).read_text() for name in ("returns.csv", "contract.json")]
    result, report, export = run_audit(csv, raw)
    rv.validate(report)
    c = report["cumulative"]
    steps = report["waterfall"]["steps"]
    if steps:
        start = steps[0]["spread_before"]
        if c["raw_spread"] is not None:
            assert D(start) == D(c["raw_spread"])
        assert D(steps[-1]["spread_after"]) == D(c["normalized_spread"])
        assert abs(sum(D(s["effect"]) for s in steps) -
                   (D(c["normalized_spread"]) - D(start))) <= D("1e-10")
    print(letter, result.verdict, c["raw_spread"], c["normalized_spread"], len(steps))
    if letter == "A":
        a, text, base, sample = csv, raw, json.loads(raw), report
        assert [f"{D(c[k])*100:.8f}" for k in ("raw_spread","normalized_spread")] == [
            "0.45660484", "-0.15250396"]
        assert report["reconciliation"]["first_divergence_date"] == "2025-01-03"

def boundaries(root, node, obj, path=()):
    if "$ref" in node:
        node = root["$defs"][node["$ref"].split("/")[-1]]
    for key, sub in node.get("properties", {}).items():
        spec = root["$defs"][sub["$ref"].split("/")[-1]] if "$ref" in sub else sub
        values = [None, "", " ", "文", "USD", "usd", "0", 0, "1e-5", *spec.get("enum", [])]
        if "const" in spec:
            values.append(spec["const"])
        if "minLength" in spec:
            values.append("x"*spec["minLength"])
        for limit in ("minimum", "maximum"):
            if limit in spec:
                values.append(spec[limit])
        for v in values:
            yield path+(key,), v
        if isinstance(obj.get(key), dict):
            yield from boundaries(root, sub, obj[key], path+(key,))
        if isinstance(obj.get(key), list) and obj[key] and isinstance(obj[key][0], dict):
            yield from boundaries(root, sub["items"], obj[key][0], path+(key,0))

def parent(obj, path):
    for key in path[:-1]:
        obj = obj[key]
    return obj

def accepts(fn, *args):
    try:
        fn(*args)
    except ValueError as exc:
        seen = set()
        stack = [exc]
        while stack:
            error = stack.pop()
            if error is None or id(error) in seen:
                continue
            seen.add(id(error))
            assert "SYNTHETIC_MARKER" not in str(error)
            stack.extend([error.__context__, error.__cause__])
        return False
    return True

for doc, root, validator in [(base, cs, cv), (sample, rs, rv)]:
    valid = invalid = 0
    gaps = []
    paths = set()
    for path, v in boundaries(root, root, doc):
        paths.add(path)
        value = deepcopy(doc)
        parent(value, path)[path[-1]] = v
        ok = validator.is_valid(value)
        valid += ok
        invalid += not ok
        if root is cs:
            encoded = json.dumps(value)
            parsed = accepts(parse_contract_json, encoded)
            if ok != parsed:
                gaps.append((".".join(path), repr(v), ok, parsed))
            rv.validate(run_audit(a, encoded)[1])
    print(root["$id"], valid, invalid, "gaps", gaps)
    if root is cs:
        for path in sorted(paths):
            if path[-1] in {"label","fx_fixing","methodology_url","reported_cumulative_method",
                            "reported_cumulative_return"}:
                continue
            modified = deepcopy(base)
            del parent(modified, path)[path[-1]]
            encoded = json.dumps(modified)
            assert not cv.is_valid(modified) and not accepts(parse_contract_json, encoded)
            assert run_audit(a, encoded)[0].verdict in ("UNKNOWN", "INVALID")
for col in ("date","series_id","period_return"):
    assert not accepts(parse_returns_csv, a.replace(col, "", 1))
for bad in (a.replace("0.0115","SYNTHETIC_MARKER"), "\ufeff"+a, a.replace("0.0115"," 0.0115")):
    assert not accepts(parse_returns_csv, bad) and not accepts(load_bundle,bad,text)
    assert run_audit(bad,text)[0].verdict == "INVALID"
for bad in (text.replace("daily","SYNTHETIC_MARKER"), "\ufeff"+text,
            text.replace('"schema"', '"schema_"'), text.replace('"USD"', '"usd"')):
    assert not accepts(parse_contract_json,bad) and not accepts(load_bundle,a,bad)
    assert run_audit(a,bad)[0].verdict == "INVALID"
for p in [(), ("target",), ("series",), ("series","strategy"), ("series","benchmark")]:
    obj = parent(base, p+("",))
    part = json.dumps(obj)
    key = next(iter(obj))
    duplicate = '{"'+key+'":null,'+part[1:]
    assert run_audit(a,json.dumps(base).replace(part, duplicate))[0].verdict == "INVALID"
lines = a.splitlines()
assert run_audit("\n".join(lines[:1]+lines[4:]+lines[1:4]),json.dumps(base,sort_keys=True))[1]["cumulative"] == sample["cumulative"]
missing = deepcopy(base)
del missing["series"]["strategy"]["currency"]
assert run_audit(a,json.dumps(missing))[0].verdict == "UNKNOWN"
assert run_audit(a+lines[-1]+"\n",json.dumps(missing))[0].verdict == "INVALID"
for x, expected in [("0.011500000099","RECONCILED"),("0.0115000001","RECONCILED"),
                    ("0.011500000101","INVALID")]:
    changed = a.replace("0.0115",x)
    result, report, _ = run_audit(changed,text)
    assert result.verdict == expected
    print(x, result.verdict, result.warnings, build_report(load_bundle(changed,text),result,None)["warnings"])
foreign = deepcopy(base)
foreign["series"]["strategy"]["currency"] = "EUR"
print("missing fixing",run_audit(a,json.dumps(foreign))[1]["warnings"])
assert "1.01E-10" in result.warnings[0] and "2025-01-03" in report["warnings"][0]
for bad in (a+"\udcff",):
    assert run_audit(bad,text)[0].verdict == "INVALID"
assert run_audit(a,text+"\udcff")[0].verdict == "INVALID"
assert run_audit(a," \n"+text)[0].verdict == "RECONCILED"
for i in range(3):
    stripped = "\n".join(",".join(x for j,x in enumerate(line.split(",")) if j != i)
                         for line in lines)
    assert not accepts(parse_returns_csv,stripped)
for value in (0, "1%", "+1", " 0.5", "NaN"):
    copy = deepcopy(base)
    copy["series"]["benchmark"]["reported_cumulative_return"] = value
    assert not accepts(parse_contract_json,json.dumps(copy))
for token in ('"schema_version"', '"schema_"'):
    assert not accepts(parse_contract_json,text.replace('"schema"',token))
assert run_audit(a.replace("strategy","Strategy"),text)[0].verdict == "INVALID"
assert run_audit(a,text.replace('"daily"','"Daily"'))[0].verdict == "INVALID"
assert run_audit(a,text.replace('"daily"','"daily","extra":1'))[0].verdict == "INVALID"
from streamlit.testing.v1 import AppTest
app = AppTest.from_file(str(Path("src/basismatch/app.py").resolve()), default_timeout=60).run()
app.file_uploader(key="returns_0").upload("returns.csv",changed.encode())
app.file_uploader(key="contract_0").upload("contract.json",text.encode()).run()
next(b for b in app.button if b.label == "Run audit").click().run()
assert not app.exception
print("UI", [item.value for item in app.text if "Reconstruction on" in item.value])
