"""Check preservation of synthetic metadata in BM-F exports. Run with PYTHONPATH=src."""
import json
from itertools import product
from pathlib import Path

from basismatch import io
from basismatch.audit import audit_bundle

fields = ("label", "source_name", "methodology_url", "calendar_id", "valuation_cutoff", "fx_fixing")
controls = (
    "base/local",
    "ratio 1/2",
    "gross/net and base/local",
    "http://example.invalid/A/b?x=1&y=2#Table",
    "https://example.invalid/Notes%20A/v2?ratio=1%2F2",
    "See https://example.invalid/Fund/A and http://example.invalid/B",
)


def main():
    folder = Path("examples/BM-F")
    data = (folder / "returns.csv").read_text()
    source = (folder / "contract.json").read_text()
    reference = io.run_audit(data, source)[2]
    assert reference
    count = 0
    for value, side, field, partial in product(
        controls, ("strategy", "benchmark"), fields, (False, True)
    ):
        contract = json.loads(source)
        contract["series"][side][field] = value
        if partial:
            del contract["base_currency"]
        _, report, csv = io.run_audit(data, json.dumps(contract))
        wire = json.loads(io.report_to_json(report))
        assert (wire["verdict"] == "UNKNOWN") == partial
        assert wire["contracts"][side][field].encode() == value.encode(), (side, field, partial, value)
        if csv is not None:
            assert csv == reference
        count += 1
    print(count, "metadata preservation cases passed")

    bundle = io.load_bundle(data, source)
    bundle.contract.series.strategy.calendar_id = "OTHER"
    for value in controls:
        result = audit_bundle(bundle)
        result.warnings = [value]
        result.differences[0].required_evidence = [value]
        wire = json.loads(io.report_to_json(io.build_report(bundle, result, None)))
        assert wire["warnings"] == [value]
        assert wire["differences"][0]["required_evidence"] == [value]
    print(len(controls), "paired warning and evidence cases passed")


if __name__ == "__main__":
    main()
