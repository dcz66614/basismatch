"""Run from the archived tree with PYTHONPATH=src, optionally passing 01 or 06."""
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path

from basismatch import io, models

folder = Path("examples/BM-F")
data = (folder / "returns.csv").read_text()
source = (folder / "contract.json").read_text()
marker = "SYNTHETIC"
urls = [
    "https://example.invalid/doc?file=/home/SYNTHETIC/ledger.csv",
    "https://example.invalid/doc,https://SYNTHETIC:dummy@example.invalid/doc",
    "https://example.org/x?f=%2Fhome%2FSYNTHETIC",
    "https://example.org/x?f=../SYNTHETIC",
    "https://example.org/x;https://SYNTHETIC:dummy@example.org/y",
    "https://example.org/x#/home/SYNTHETIC",
    "https://example.org/x#section2",
    "https://example.org/x?page=2&utm_source=a",
    "https://user:pass@example.org/m",
    "see /home/SYNTHETIC/a.csv https://example.org/guide",
    "https://example.org/x?next=https://SYNTHETIC.example.org/",
    "https://example.org/x?a=1&file=/etc/SYNTHETIC&b=2",
]


def exports():
    baseline = io.run_audit(data, source)[2]
    assert baseline
    counts = Counter()
    nested = Counter()
    fields = ("source_name", "methodology_url", "fx_fixing")
    cases = list(product(("strategy", "benchmark"), fields, enumerate(urls)))
    cases.append(("strategy", "calendar_id", (0, urls[0])))
    for side, field, (index, value) in cases:
        contract = json.loads(source)
        contract["series"][side][field] = value
        _, report, csv = io.run_audit(data, json.dumps(contract))
        text = io.report_to_json(report)
        wire = json.loads(text)
        echo = wire["contracts"][side][field]
        mismatch = field == "calendar_id"
        errors = []
        for name, output in (("json", text), ("csv", csv or "")):
            if any(token in output for token in (marker, "dummy", "user:pass")):
                errors.append(name)
        if csv != (None if mismatch else baseline):
            errors.append("csv_state")
        if mismatch and not any(
            d["field"] == field and d["strategy_value"] == echo
            for d in wire["differences"]
        ):
            errors.append("difference")
        if index in (6, 7) and echo != value:
            errors.append("control")
        if index == 8 and echo != "https://redacted@example.org/m":
            errors.append("userinfo")
        if index == 9 and "https://example.org/guide" not in echo:
            errors.append("guide")
        if index == 10:
            nested[echo if marker not in echo else "marker present"] += 1
        if "?" in value and index != 7:
            counts["queries"] += 1
            if any(part.split("=")[0] + "=" not in echo
                   for part in value.split("?")[1].split("&")):
                errors.append("parameter")
        if index == 11 and not ("?a=1&file=" in echo and echo.endswith("&b=2")):
            errors.append("neighbors")
        counts.update(errors)
        counts["failed"] += bool(errors)
        counts["cases"] += 1
        counts["normalized"] += csv == baseline
    print("RR2-01", dict(counts), "nested", dict(nested))
    return counts["failed"]


def chain_hit(error):
    pending = [error.__cause__, error.__context__]
    seen = {id(error)}
    hit = False
    while pending:
        item = pending.pop()
        if item is not None and id(item) not in seen:
            seen.add(id(item))
            hit |= marker in str(item)
            pending.extend((item.__cause__, item.__context__))
    return hit


def diagnostics():
    contracts = {
        "currency": source.replace('"USD"', '"SYNTHETIC"', 1),
        "enum": source.replace('"daily"', '"SYNTHETIC"'),
        "unknown": '{"SYNTHETIC":1,' + source[1:],
        "duplicate": '{"frequency":"SYNTHETIC",' + source[1:],
    }
    rows = {
        "decimal": data.replace("0.008", marker, 1),
        "date": data.replace("2025-01-03", marker, 1),
    }
    return check_diagnostics(contracts, rows)


def check_diagnostics(contracts, rows):
    counts = {}
    for label, bad in (contracts | rows).items():
        assert marker in bad
        if label in contracts:
            parser, pair = models.parse_contract_json, (data, bad)
        else:
            parser, pair = io.parse_returns_csv, (bad, source)
        for func, args in ((parser, (bad,)), (io.load_bundle, pair), (io.run_audit, pair)):
            count = counts.setdefault(func.__name__, Counter())
            count["cases"] += 1
            errors = []
            try:
                result = func(*args)
            except ValueError as exc:
                if func is io.run_audit:
                    errors.append("raised")
                if marker in str(exc):
                    errors.append("direct")
                if chain_hit(exc):
                    errors.append("chain")
            else:
                if func is not io.run_audit:
                    errors.append("accepted")
                else:
                    audit, report, output = result
                    if report["verdict"] != "INVALID" or not report["warnings"] or output is not None:
                        errors.append("state")
                    if marker in str((audit.warnings, report["warnings"])):
                        errors.append("warnings")
            if errors:
                print(func.__name__, label, errors)
            count.update(errors)
            count["failed"] += bool(errors)
    for name, count in counts.items():
        print("RR2-06", name, dict(count))
    return sum(c["failed"] for c in counts.values())


if __name__ == "__main__":
    checks = {"01": exports, "06": diagnostics}
    failures = sum(checks[key]() for key in (sys.argv[1:] or checks))
    sys.exit(int(bool(failures)))
