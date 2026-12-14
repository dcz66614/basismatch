"""FIX-R1-04m perf regression: many-reference single-cue segments.

The round-12 confirmer found a pre-existing quadratic in the
redaction export path: a single cue segment holding many URL
references that does not end exactly at a masking opaque scaled
x4 per doubling (n=1000 took ~67s). The fix memoizes the leftward
name walk and the extent machinery, so the shape must stay linear.

Bounds carry wide headroom over measured linear times (~2.5s at
n=2000 on the build VM, min of three runs) so the tests stay
stable on slow runners while still failing on any quadratic
regression (n=2000 would take minutes).
"""
import json
import time
from pathlib import Path

from basismatch.io import report_to_json, run_audit_data

NV = "Zx9Qw8Er7Ty6Ui5"
PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
RETURNS = (PRESET / "returns.csv").read_text(encoding="utf-8")
CONTRACT_TEXT = (PRESET / "contract.json").read_text(encoding="utf-8")


def _export_seconds(shape: str) -> tuple[float, str]:
    contract = json.loads(CONTRACT_TEXT)
    contract["series"]["strategy"]["label"] = shape
    best = float("inf")
    exported = ""
    for _ in range(3):
        start = time.perf_counter()
        _, report, _ = run_audit_data(RETURNS, json.dumps(contract))
        best = min(best, time.perf_counter() - start)
        exported = report_to_json(report)
    return best, exported


def test_many_reference_segment_linear():
    seconds, exported = _export_seconds(
        "password " + "https://a.test/ correct " * 2000 + NV + " report"
    )
    assert NV not in exported
    assert seconds < 8.0


def test_many_reference_segment_scaling():
    small, _ = _export_seconds(
        "password " + "https://a.test/ correct " * 500 + NV + " report"
    )
    large, exported = _export_seconds(
        "password " + "https://a.test/ correct " * 2000 + NV + " report"
    )
    assert NV not in exported
    # Linear scaling is x4 for a 4x input; quadratic would be x16.
    assert large < max(6.0 * small, small + 4.0)


def test_many_reference_segment_no_cue_linear():
    seconds, _ = _export_seconds(
        "https://a.test/ correct " * 2000 + NV + " report"
    )
    assert seconds < 8.0


def test_reference_dense_segment_linear():
    seconds, exported = _export_seconds(
        "password " + "https://x.test/ correct " * 3000 + NV
    )
    assert NV not in exported
    assert seconds < 8.0
