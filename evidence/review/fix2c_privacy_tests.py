"""Run from the tree under test with PYTHONPATH=src."""
import json
from itertools import product
from pathlib import Path

from basismatch import io

FIELDS = ("label", "source_name", "fx_fixing")
GUIDE = "https://example.org/home/guide"
URL = "https://example.org/a"
PATHS = (
    "C:/Users/Private/SECRET file.csv",
    r"/home\Private\SECRET",
    f"see {URL} then /home/Private/SECRET end",
    f"see /home/Private/SECRET then {URL}",
    "[/home/Private/SECRET]",
    "/home/Private\u00a0Data/SECRET",
    "/home/Private\tData/SECRET",
    "C:SECRET",
    "~sam/Private/SECRET",
    r"..\..\Private\SECRET",
    "../Private/SECRET",
    "/home/Private/SECRET,notes follow",
    "prefix /home/a/SECRET1 middle /etc/SECRET2 suffix",
    "/SECRET",
    "file:///home/Private/SECRET",
    "/home/Private/SECRET\nsecond line",
    f"data from /home/Private/SECRET (see {GUIDE})",
)
CONTROLS = ("base/local", "ratio 1/2", "TR/NTR basis", "http://example.org/a")


def main():
    folder = Path("examples/BM-F")
    data = (folder / "returns.csv").read_text()
    source = (folder / "contract.json").read_text()
    reference = io.run_audit(data, source)[2]
    assert reference
    groups = {
        "strategy": product(PATHS, FIELDS),
        "benchmark": product(PATHS[:2], FIELDS),
        "UNKNOWN": product(PATHS[2:4], FIELDS),
        "preserve": [*product(CONTROLS, FIELDS), (GUIDE, "methodology_url")],
    }
    totals = [0] * 4
    print("group       cases SECRET Private failed")
    for group, cases in groups.items():
        counts = [0] * 4
        side = "benchmark" if group == "benchmark" else "strategy"
        for value, field in cases:
            contract = json.loads(source)
            contract["series"][side][field] = value
            if group == "UNKNOWN":
                del contract["base_currency"]
            _, report, csv = io.run_audit(data, json.dumps(contract))
            text = io.report_to_json(report)
            wire = json.loads(text)
            exported = wire["contracts"][side][field]
            output = text + (csv or "")
            secret = "SECRET" in output
            private = "Private" in output
            expected = "UNKNOWN" if group == "UNKNOWN" else "MATCH_DECLARED"
            failed = (
                secret or private or wire["verdict"] != expected
                or (csv != reference and (csv is not None or group != "UNKNOWN"))
                or (group == "preserve" and exported != value)
                or any(url in value and url not in exported for url in (URL, GUIDE))
            )
            if failed:
                print(f"FAIL {group} {field} {value!r}")
            for i, flag in enumerate((1, secret, private, failed)):
                counts[i] += flag
                totals[i] += flag
        print(f"{group:11}", *(f"{n:6}" for n in counts))
    print("total      ", *(f"{n:6}" for n in totals))
    return int(bool(totals[-1]))


if __name__ == "__main__":
    raise SystemExit(main())
