"""Compare both local audit entry points with the seven stored expectations."""

from decimal import Decimal

from basismatch.audit import audit_bundle
from basismatch.decimal_math import exact_difference, within_tolerance
from basismatch.io import run_audit
from basismatch.presets import PRESET_IDS, load_preset

WATERFALL_ORDER = ["dividend_basis", "withholding", "fee", "fx", "compounding"]  # Book §6.5


def spreads_match(actual: str | Decimal | None, expected: str | Decimal | None) -> bool:
    if actual is None or expected is None:
        return actual is expected
    actual_value, expected_value = Decimal(actual), Decimal(expected)
    return (
        actual_value.is_finite()
        and expected_value.is_finite()
        and within_tolerance(actual_value, expected_value)
    )


def validate_waterfall(
    source: str, steps: list[dict], expected_order: list[str],
    raw_spread: str | Decimal | None, normalized_spread: str | Decimal | None,
) -> list[str]:
    failures = []
    order = [step["step"] for step in steps]
    if order != expected_order:
        failures.append(f"{source} waterfall step order={order}; expected {expected_order}")
    if not steps:
        return failures

    start = Decimal(steps[0]["spread_before"])
    end = Decimal(steps[-1]["spread_after"])
    if raw_spread is not None and not spreads_match(start, raw_spread):
        failures.append(f"{source} waterfall raw endpoint={start}; published {raw_spread}")
    if normalized_spread is not None and not spreads_match(end, normalized_spread):
        failures.append(f"{source} waterfall normalized endpoint={end}; published {normalized_spread}")

    previous = start
    published_start = Decimal(raw_spread) if raw_spread is not None else start
    published_end = Decimal(normalized_spread) if normalized_spread is not None else end
    effect_sum = Decimal(0)
    for step in steps:
        before = Decimal(step["spread_before"])
        after = Decimal(step["spread_after"])
        effect = Decimal(step["effect"])
        if not spreads_match(before, previous):
            failures.append(
                f"{source} waterfall discontinuity at {step['step']}: {before} vs {previous}"
            )
        expected_effect = exact_difference(after, before)
        if not spreads_match(effect, expected_effect):
            failures.append(
                f"{source} waterfall effect at {step['step']}={effect}; expected {expected_effect}"
            )
        previous = after
        effect_sum = exact_difference(effect_sum, effect.copy_negate())
    expected_sum = exact_difference(published_end, published_start)
    if not spreads_match(effect_sum, expected_sum):
        failures.append(f"{source} waterfall effect sum={effect_sum}; expected {expected_sum}")
    return failures


def validate_preset(preset_id: str) -> list[str]:
    preset = load_preset(preset_id)
    expected = preset.expected
    direct = audit_bundle(preset.bundle)
    result, report, _ = run_audit(
        (preset.directory / "returns.csv").read_text(encoding="utf-8"),
        (preset.directory / "contract.json").read_text(encoding="utf-8"),
    )
    failures = []
    if result != direct:
        failures.append("audit_bundle and run_audit returned different audit results")

    for source, verdict in (("audit", direct.verdict), ("report", report["verdict"])):
        if verdict != expected["expected_verdict"]:
            failures.append(f"{source} verdict={verdict}; expected {expected['expected_verdict']}")

    # BM-E and BM-F each supply one spread for their matching source and target bases.
    shared_spread = expected.get("geometric_spread", expected.get("spread"))
    for field in ("raw_spread", "normalized_spread"):
        expected_value = expected.get(field, shared_spread)
        for source, actual in (
            ("audit", getattr(direct, field)),
            ("report", report["cumulative"][field]),
        ):
            if not spreads_match(actual, expected_value):
                failures.append(f"{source} {field}={actual}; expected {expected_value}")

    audit_date = direct.first_divergence_date
    for source, actual in (
        ("audit", audit_date.isoformat() if audit_date is not None else None),
        ("report", report["reconciliation"]["first_divergence_date"]),
    ):
        expected_date = expected["first_divergence_date"]
        if actual != expected_date:
            failures.append(f"{source} first divergence={actual}; expected {expected_date}")

    for source, actual in (("audit", direct.evidence_level), ("report", report["evidence_level"])):
        expected_level = expected["expected_evidence_level"]
        if actual != expected_level:
            failures.append(f"{source} evidence_level={actual}; expected {expected_level}")

    expected_fields = set(expected["difference_fields"])
    for source, actual_fields in (
        ("audit", {difference.field for difference in direct.differences}),
        ("report", {difference["field"] for difference in report["differences"]}),
    ):
        if actual_fields != expected_fields:
            failures.append(
                f"{source} difference fields={sorted(actual_fields)}; expected {sorted(expected_fields)}"
            )

    waterfall = report["waterfall"]
    if waterfall["order"] != WATERFALL_ORDER:
        failures.append(f"report waterfall order={waterfall['order']}; expected {WATERFALL_ORDER}")
    expected_order = expected["waterfall_step_order"]
    failures.extend(validate_waterfall(
        "audit", [step.model_dump() for step in direct.waterfall], expected_order,
        direct.raw_spread, direct.normalized_spread,
    ))
    failures.extend(validate_waterfall(
        "report", waterfall["steps"], expected_order,
        report["cumulative"]["raw_spread"], report["cumulative"]["normalized_spread"],
    ))
    return failures


def main() -> int:
    passed = 0
    for preset_id in PRESET_IDS:
        try:
            failures = validate_preset(preset_id)
        except Exception as exc:
            failures = [f"{type(exc).__name__}: {exc}"]
        if failures:
            print(f"{preset_id} FAIL — {'; '.join(failures)}")
        else:
            print(f"{preset_id} PASS")
            passed += 1
    print(f"Summary: {passed}/{len(PRESET_IDS)} passed")
    return int(passed != len(PRESET_IDS))


if __name__ == "__main__":
    raise SystemExit(main())
