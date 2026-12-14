"""Run from repository root with PYTHONPATH=src."""
import json
from urllib.parse import quote

from fix4_privacy_tests import check_diagnostics, data, io, marker, source


def nested_exports():
    outer = "https://example.org/x?next="
    middle = "https://middle.invalid/y?dest="
    leaf = "https://leaf.invalid/z"
    private = f"https://{marker}:dummy@leaf.invalid/z"
    masked = "https://redacted@leaf.invalid/z"
    cases = {
        "depth2": (middle + leaf, middle + leaf),
        "path": (leaf + f"?file=/home/{marker}/a", leaf + "?file=[redacted-path]"),
        "userinfo1": (private, masked),
        "userinfo2": (middle + private, middle + masked),
        "encoded": ("%68" + private[1:], quote(masked, safe="")),
        "ftp": (f"ftp://example.invalid/{marker}", None),
    }
    baseline = io.run_audit(data, source)[2]
    assert baseline
    failed = total = 0
    for side in ("strategy", "benchmark"):
        for field in ("source_name", "methodology_url", "fx_fixing"):
            for label, (value, expected) in cases.items():
                contract = json.loads(source)
                contract["series"][side][field] = outer + value
                _, report, csv = io.run_audit(data, json.dumps(contract))
                text = io.report_to_json(report)
                echo = json.loads(text)["contracts"][side][field]
                target = outer + expected if expected is not None else "[redacted-path]"
                total += 1
                if (echo != target or csv != baseline
                        or any(key in text + (csv or "") for key in (marker, "dummy"))):
                    print("failed", side, field, label)
                    failed += 1
    print("RR2-01", total, "failed", failed)
    return failed


if __name__ == "__main__":
    contracts = {
        "duplicate": '{"frequency":"' + marker + '",' + source[1:],
        "enum": source.replace('"daily"', json.dumps(marker), 1),
    }
    rows = {
        "decimal": data.replace("0.008", marker, 1),
        "date": data.replace("2025-01-03", marker, 1),
        "header": data.replace("period_return", marker, 1),
        "length": data.replace("0.008", "0.008," + marker, 1),
    }
    failures = nested_exports() + check_diagnostics(contracts, rows)
    raise SystemExit(bool(failures))
