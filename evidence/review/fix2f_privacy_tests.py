"""Run from the tree under test with PYTHONPATH=src."""
import json
from itertools import product
from pathlib import Path

from basismatch import io

CONTROLS = (
    "https://example.org/home/guide", "https://example.org/x,/home/SECRET/y",
    "1/2", "2025/01/03", "base/local", "and/or", "NYSE/NASDAQ",
    "$HOME", "%PATH%", "cost $5/2", "plain prose without separators",
)
FIELDS = ("label", "source_name", "methodology_url", "calendar_id",
          "valuation_cutoff", "fx_fixing")


CREDENTIAL_URL = "https://user:pass@example.org/SECRET"
MASKED_CREDENTIAL_URL = "https://redacted@example.org/SECRET"
PATHS = (
    "source:/home/SECRET/x.csv", "/home/Private Data/End SECRET",
    "/home/Private (SECRET)/data.csv", "/home/Private Data/Report.v2 (SECRET)",
    "~/O'Brien (SECRET)/data.csv", r"\\server\Private Share\Report.v2 SECRET",
    r"C:SECRET\data.csv", "c:Users/Sam/SECRET.csv", "~sam/SECRET/data.csv",
    "../SECRET/data.csv", "../../SECRET", "./SECRET/data.csv",
    r"\home\SECRET\data.csv", r"C:/Users\SECRET", "[/home/SECRET]",
    "/home/Private\u00a0Data/SECRET", "/home/Private\tData/SECRET",
    '"/home/SECRET"', "//home/SECRET", "/home/SECRET.", "$HOME/SECRET",
    "${HOME}/SECRET", "${HOME}SECRET", r"%USERPROFILE%\SECRET",
    r"$env:USERPROFILE\SECRET", "file:///home/SECRET", "file:%2Fhome%2FSECRET",
    "%2Fhome%2FSECRET", "/home/\u200bSECRET", "data/SECRET.csv", "x/y/SECRET",
    "home /SECRET", "example.org/guide", "ftp://host/SECRET", "a/b/c",
    "x/data.csv", "mailto:a@b/SECRET", "/home/SECRET?x=1", "/home/SECRET;param",
    "path=/home/SECRET", "/home/SECRET|pipe", "-/home/SECRET", "/home///SECRET",
    "/home/verylongsegmentnamethatexceedssixteenchars/SECRET", CREDENTIAL_URL,
    f"see /home/SECRET/a.csv {CONTROLS[0]}",
    # Additional ordinary local file and directory formats.
    r"D:\Reports\SECRET.xlsx", r".\SECRET\returns.csv", r"..\Archive\SECRET",
    "/Volumes/Reports/SECRET/", "/tmp/.SECRET.csv", "~/Documents/SECRET.tar.gz",
    "file://localhost/Users/SECRET.csv", "/mnt/資料/SECRET.csv",
    "reports/2025/Q1/SECRET-01.csv", "http://example.org/a then /tmp/SECRET",
)


def main():
    folder = Path("examples/BM-F")
    data = (folder / "returns.csv").read_text()
    source = (folder / "contract.json").read_text()
    baseline = io.run_audit(data, source)[2]
    assert baseline
    total = secret = private = csv_hits = preserved = credentials = 0
    failures = set()
    for unknown, side, field, value in product(
        (False, True), ("strategy", "benchmark"), FIELDS, PATHS + CONTROLS
    ):
        contract = json.loads(source)
        contract["series"][side][field] = value
        if unknown:
            del contract["base_currency"]
        _, report, csv = io.run_audit(data, json.dumps(contract))
        text = io.report_to_json(report)
        wire = json.loads(text)
        echo = wire["contracts"][side][field]
        mismatch = field in ("calendar_id", "valuation_cutoff")
        verdict = "MISMATCH_UNRESOLVED" if mismatch else "MATCH_DECLARED"
        valid = wire["verdict"] == ("UNKNOWN" if unknown else verdict)
        valid &= csv == (None if unknown or mismatch else baseline)
        outputs = [csv]
        if mismatch and not unknown:
            # Also exercise normalized export for these same inputs.
            for series in contract["series"].values():
                series[field] = value
            _, aligned, output = io.run_audit(data, json.dumps(contract))
            outputs.append(output)
            valid &= output == baseline
            text += "\n" + io.report_to_json(aligned)
            valid &= aligned["contracts"][side][field] == echo
        if value == CREDENTIAL_URL:
            valid &= echo == MASKED_CREDENTIAL_URL and "user:pass" not in text
            credentials += valid
            text = text.replace(json.dumps(MASKED_CREDENTIAL_URL), '""')
        if value == CONTROLS[1]:
            text = text.replace(json.dumps(value), '""')
        for url in (CONTROLS[0], "http://example.org/a"):
            if url in value:
                valid &= url in echo
        hit = any(m in (out or "") for out in outputs for m in ("SECRET", "Private"))
        total += 1
        secret += "SECRET" in text
        private += "Private" in text
        csv_hits += hit
        valid &= not (hit or "SECRET" in text or "Private" in text)
        if value in CONTROLS:
            valid &= echo == value
            preserved += valid
        if not valid and value not in failures:
            failures.add(value)
            print("FAIL", wire["verdict"], side, field, repr(value), "->", repr(echo))
    print("cases run:", total)
    print("cases with SECRET in JSON:", secret)
    print("cases with Private in JSON:", private)
    print("cases with marker in CSV:", csv_hits)
    print("preservation cases passed:", preserved)
    print("credential URLs masked:", credentials)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
