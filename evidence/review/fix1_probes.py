"""Run with PYTHONPATH=src from repository root on synthetic presets."""
import csv
import json
from decimal import Decimal as D
from io import StringIO
from math import prod
from pathlib import Path

from basismatch import io
from basismatch.decimal_math import TOLERANCE

assert TOLERANCE == D("1e-10")


def preset(letter):
    folder = Path("examples") / f"BM-{letter}"
    rows = list(csv.DictReader((folder / "returns.csv").read_text().splitlines()))
    return rows, json.loads((folder / "contract.json").read_text())


def run(rows, contract):
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
    return io.run_audit(stream.getvalue(), json.dumps(contract))


def cumulative(rows):
    return prod(1 + D(row["period_return"]) for row in rows) - 1


for letter, both in [("E", False), ("E", True), ("G", True)]:
    rows, c = preset(letter)
    c["target"]["fee_basis"] = "gross"
    half = len(rows) // 2
    for side, group in zip(("strategy", "benchmark"), (rows[:half], rows[half:])):
        arithmetic = both or side == "strategy"
        amount = sum(D(x["period_return"]) for x in group) if arithmetic else cumulative(group)
        c["series"][side].update(reported_cumulative_return=str(amount),
                                 reported_cumulative_method="arithmetic_sum" if arithmetic else "geometric")
    r, p, out = run(rows, c)
    start = cumulative(rows[:half]) - cumulative(rows[half:])
    assert out and r.raw_spread == (start if letter == "E" else None)
    assert r.waterfall[0].spread_before == start
    assert r.waterfall[-1].spread_after == r.normalized_spread
    effects = {s.step: s.effect for s in r.waterfall}
    assert effects["fee"] and (letter != "G" or effects["fx"])
    residual = sum(effects.values()) - (r.normalized_spread - start)
    steps = p["waterfall"]["steps"]
    end = D(p["cumulative"]["normalized_spread"])
    assert D(steps[0]["spread_before"]) == start and D(steps[-1]["spread_after"]) == end
    assert abs(residual) <= TOLERANCE
    assert abs(sum(D(s["effect"]) for s in steps) - (end - start)) <= TOLERANCE
    print("R-01", letter, "both" if both else "strategy", start, end, residual)

for label, changes, missing, date, maximum in [
    ("R-08", {0: ".016", 3: ".014", 5: "-.015"}, [], "03", ".04"),
    ("R-08", {3: ".013", 4: "-.048", 5: ".029"}, [], "03", ".03"),
    ("R-02", {5: ".027"}, [0, 4], "07", ".002"),
    ("R-02", {1: "-.013"}, [2, 3], "06", ".003"),
    ("gate", {0: ".0150000001001"}, [], "03", ".0000000001001"),
]:
    rows, c = preset("E")
    for i, value in changes.items():
        rows[i]["period_return"] = value
    for i in missing:
        rows[i]["price_return"] = ""
    r, p, out = run(rows, c)
    rec = p["reconciliation"]
    assert r.verdict == "INVALID" and not out
    assert r.max_reconstruction_error == D(maximum) == D(rec["max_abs_error"])
    assert str(r.first_divergence_date) == rec["first_divergence_date"] == "2025-01-" + date
    print(label, r.verdict, rec, bool(out))

rows, c = preset("E")
rows[0]["period_return"] = ".0150000001"
r, _, _ = run(rows, c)
assert r.verdict == "MATCH_DECLARED" and r.max_reconstruction_error == TOLERANCE
print("gate", r.verdict, r.max_reconstruction_error)
rows[2]["price_return"] = rows[4]["fee_drag"] = ""
r, _, _ = run(rows, c)
assert r.verdict == "MATCH_DECLARED" and r.evidence_level == "declaration_only"
assert any("Partial" in w for w in r.warnings)
print("R-02", r.verdict, r.evidence_level)

for field in ["fee_drag", "withholding_tax_rate", "price_return", "fx_rate_start", "fx_rate_end"]:
    rows, c = preset("G")
    rows[2][field] = ""
    r, p, out = run(rows, c)
    assert r.verdict == "MISMATCH_UNRESOLVED" and r.evidence_level == "insufficient"
    assert not out and r.normalized_spread is None and not r.waterfall
    assert any(field in diff["required_evidence"] for diff in p["differences"])
    print("R-03", field, r.verdict, r.evidence_level, bool(out))

for method, amount, expected in [
    ("geometric", ".019", "matches arithmetic_sum"),
    ("arithmetic_sum", ".0186286", "matches geometric"),
    ("arithmetic_sum", ".05", "inconsistent"),
    ("geometric", ".05", "inconsistent"),
]:
    rows, c = preset("E")
    c["series"]["benchmark"].update(reported_cumulative_method=method,
                                    reported_cumulative_return=amount)
    r, p, _ = run(rows, c)
    assert r.verdict == "MATCH_DECLARED" and p["warnings"] == r.warnings
    assert any(expected in w and "benchmark" in w for w in r.warnings)
    print("R-06", method, amount, r.warnings[0])
