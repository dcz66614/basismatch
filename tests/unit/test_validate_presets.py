"""Verify the preset validator reports mismatches through its exit status."""

from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from runpy import run_path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate_presets.py"


def test_all_presets_pass(capsys):
    assert run_path(str(_SCRIPT))["main"]() == 0
    assert "Summary: 7/7 passed" in capsys.readouterr().out


def test_rr4_02_waterfall_effect_sum_keeps_deciding_digits():
    validate_waterfall = run_path(str(_SCRIPT))["validate_waterfall"]
    order = ["dividend_basis", "withholding"]
    steps = [
        {"step": order[0], "spread_before": "0", "spread_after": "0",
         "effect": "0.00000000005000000000000000000000000001"},
        {"step": order[1], "spread_before": "0", "spread_after": "0", "effect": "5e-11"},
    ]
    failures = validate_waterfall("report", steps, order, "0", "0")
    assert len(failures) == 1
    assert "waterfall effect sum" in failures[0]


@pytest.mark.parametrize(("extra_effect", "last_effect", "status"), [
    ("1e-10", "1e-85", 1),
    ("-1e-85", "1e-85", 0),
])
def test_rr4_02_bm_b_long_precision_closure(monkeypatch, capsys, extra_effect, last_effect, status):
    main = run_path(str(_SCRIPT))["main"]
    namespace = main.__globals__
    run_audit = namespace["run_audit"]

    def run_audit_with_long_waterfall(*inputs):
        result, report, output = run_audit(*inputs)
        cumulative = report["cumulative"]
        with localcontext(prec=120):
            start = Decimal(cumulative["raw_spread"])
            end = Decimal(cumulative["normalized_spread"]) + Decimal("1e-85")
            change = end - start

        cumulative["normalized_spread"] = format(end, ".90f")
        # Astra's closure case puts the full spread change in the first step.
        steps = report["waterfall"]["steps"]
        effects = (format(change, ".90f"), extra_effect, last_effect, "0", "0")
        for step, effect in zip(steps, effects, strict=True):
            step.update(spread_before=cumulative["normalized_spread"],
                        spread_after=cumulative["normalized_spread"], effect=effect)
        steps[0]["spread_before"] = format(start, ".90f")
        return result, report, output

    monkeypatch.setitem(namespace, "PRESET_IDS", ("BM-B",))
    monkeypatch.setitem(namespace, "run_audit", run_audit_with_long_waterfall)
    assert main() == status
    output = capsys.readouterr().out
    if status:
        assert "BM-B FAIL — report waterfall effect sum=" in output
    else:
        assert "BM-B PASS" in output


def test_rr4_02_waterfall_step_and_endpoint_subtractions_keep_deciding_digits():
    validate_waterfall = run_path(str(_SCRIPT))["validate_waterfall"]
    with localcontext(prec=120):
        end = format(Decimal(2) + Decimal("1e-85"), ".90f")
    steps = [{"step": "dividend_basis", "spread_before": "1", "spread_after": end,
              "effect": "0.9999999999"}]

    failures = validate_waterfall("report", steps, ["dividend_basis"], "1", end)
    assert len(failures) == 2
    assert "waterfall effect at dividend_basis" in failures[0]
    assert "waterfall effect sum" in failures[1]


@pytest.mark.parametrize(
    ("path", "value", "diagnostic"),
    [
        (("differences", 0, "field"), "currency", "difference fields"),
        (("waterfall", "order", 0), "fx", "waterfall order"),
        (("waterfall", "steps", 0, "step"), "fx", "waterfall step order"),
        (("waterfall", "steps", 0, "spread_before"), "0.5", "waterfall raw endpoint"),
        (("waterfall", "steps", 4, "spread_after"), "0.5", "waterfall normalized endpoint"),
        (("waterfall", "steps", 1, "spread_before"), "0.5", "waterfall discontinuity"),
        (("waterfall", "steps", 0, "effect"), "0.5", "waterfall effect"),
        (("reconciliation", "first_divergence_date"), "2025-01-06", "first divergence"),
        (("evidence_level",), "declaration_only", "evidence_level"),
    ],
)
def test_preset_mismatch_exits_nonzero(monkeypatch, capsys, path, value, diagnostic):
    main = run_path(str(_SCRIPT))["main"]
    namespace = main.__globals__
    run_audit = namespace["run_audit"]
    audit_bundle = namespace["audit_bundle"]
    preset_id = "BM-F" if path[0] == "reconciliation" else "BM-A"

    def run_audit_with_mismatch(*inputs):
        result, report, output = run_audit(*inputs)
        location = report
        for key in path[:-1]:
            location = location[key]
        location[path[-1]] = value
        if path[0] == "reconciliation":
            result.first_divergence_date = date.fromisoformat(value)
        return result, report, output

    def audit_bundle_with_mismatch(bundle):
        result = audit_bundle(bundle)
        # Check the stored date even when both entry points agree on a wrong date.
        result.first_divergence_date = date.fromisoformat(value)
        return result

    monkeypatch.setitem(namespace, "PRESET_IDS", (preset_id,))
    monkeypatch.setitem(namespace, "run_audit", run_audit_with_mismatch)
    if path[0] == "reconciliation":
        monkeypatch.setitem(namespace, "audit_bundle", audit_bundle_with_mismatch)
    assert main() == 1
    output = capsys.readouterr().out
    assert f"{preset_id} FAIL" in output
    assert diagnostic in output
