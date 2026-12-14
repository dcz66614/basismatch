"""Run from the tree under test with PYTHONPATH=src."""
import json
from itertools import product
from pathlib import Path

from basismatch import io

FIELDS = ("label", "source_name", "fx_fixing")
GUIDE = "https://example.org/home/guide"
URL = "https://example.org/a"
URL_CONTROL = "https://example.org/x,/home/SECRET/y"
BRACED = "${HOME}SECRET"
PATHS = (
    "/home/Private Data/Report.v2 (SECRET)",
    "~/O'Brien (SECRET)/data.csv",
    r"\\server\Private Share\Report.v2 SECRET",
    r"C:SECRET\data.csv",
    "c:Users/Sam/SECRET.csv",
    "~sam/SECRET/data.csv",
    "../SECRET/data.csv",
    "../../SECRET",
    "./SECRET/data.csv",
    r"\home\SECRET\data.csv",
    "$HOME/SECRET/data.csv",
    "${HOME}/SECRET",
    r"${HOME}\SECRET",
    r"$env:USERPROFILE\SECRET",
    r"%USERPROFILE%\SECRET\data.csv",
    "file:///home/SECRET/data.csv",
    "file:%2Fhome%2FSECRET",
    "data/SECRET.csv",
    "x/y/SECRET",
    r"C:/Users\SECRET",
    "home /SECRET",
    "/home/SECRET.",
    "x$HOME/SECRET",
    BRACED,
    f"see /home/SECRET/a.csv {GUIDE}",
    f"see {URL} then /home/SECRET end",
)
CONTROLS = (
    "1/2", "base/local", "and/or", "TR/NTR basis", "$HOME", "%PATH%",
    "cost $5/2", GUIDE, URL_CONTROL, "http://example.org/a",
)


def main():
    folder = Path("examples/BM-F")
    data = (folder / "returns.csv").read_text()
    source = (folder / "contract.json").read_text()
    reference = io.run_audit(data, source)[2]
    assert reference
    totals = [0] * 5
    braced = set()
    print("mode    side       group      cases SECRET Private CSV_hits failed")
    for unknown, side, group in product(
        (False, True), ("strategy", "benchmark"), ("paths", "preserve")
    ):
        mode = "UNKNOWN" if unknown else "BM-F"
        counts = [0] * 5
        values = PATHS if group == "paths" else CONTROLS
        for value, field in product(values, FIELDS):
            contract = json.loads(source)
            contract["series"][side][field] = value
            if unknown:
                del contract["base_currency"]
            _, report, csv = io.run_audit(data, json.dumps(contract))
            text = io.report_to_json(report)
            wire = json.loads(text)
            echo = wire["contracts"][side][field]
            if value == BRACED:
                braced.add(echo)
            if value == URL_CONTROL:
                # Exempt only complete JSON string values matching this control.
                text = text.replace(json.dumps(URL_CONTROL), '""')
            secret = text.count("SECRET")
            private = text.count("Private")
            csv_hits = sum((csv or "").count(m) for m in ("SECRET", "Private"))
            failed = bool(
                secret or private or csv_hits
                or wire["verdict"] != ("UNKNOWN" if unknown else "MATCH_DECLARED")
                or csv != (None if unknown else reference)
                or (group == "preserve" and echo != value)
                or any(url in value and url not in echo for url in (GUIDE, URL))
            )
            if failed:
                print(f"FAIL {mode} {side}.{field} {value!r} -> {echo!r}")
            for i, n in enumerate((1, secret, private, csv_hits, failed)):
                counts[i] += n
                totals[i] += n
        print(f"{mode:7} {side:10} {group:9}", *(f"{n:7}" for n in counts))
    print(f"{'total':28}", *(f"{n:7}" for n in totals))
    print(BRACED, "->", sorted(braced))
    return int(bool(totals[-1]))


if __name__ == "__main__":
    raise SystemExit(main())
