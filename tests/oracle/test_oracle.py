"""Seeded comparisons against the independent section 6 oracle."""

import ast
import random
from collections import defaultdict
from datetime import date
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest

from basismatch.attribution import build_waterfall
from basismatch.audit import audit_bundle, normalize_pair
from basismatch.io import build_report
from basismatch.models import AuditBundle, ContractFile, ReturnRow, SeriesContract

from . import reference_impl as ref

SEED = 20261213
LIMIT = D("1e-10")
STEPS = ("dividend_basis", "withholding", "fee", "fx", "compounding")


def test_independence():
    tree = ast.parse(Path(ref.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] != "basismatch" for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert not node.level and node.module.split(".")[0] != "basismatch"


def _basis(rng):
    return dict(return_basis=rng.choice(("price", "gross_total", "net_total")),
                fee_basis=rng.choice(("gross", "net")))


def _contract(rng):
    return dict(**_basis(rng), currency=rng.choice(("USD", "EUR")),
                reported_cumulative_method=rng.choice(("geometric", "arithmetic_sum")),
                calendar_id="synthetic", valuation_cutoff="16:00 UTC",
                source_name="synthetic", fx_fixing="16:00 UTC")


def _row(source, price, d, w, fee, start, end):
    period = ref.ref_local_return(price, source["return_basis"], d, w,
                                  source["fee_basis"], fee)
    return dict(period_return=period, price_return=price, gross_dividend_yield=d,
                withholding_tax_rate=w, fee_drag=fee, fx_rate_start=start, fx_rate_end=end)


def _random_row(rng, source):
    def sample(low, high):
        return D(rng.randint(low, high)).scaleb(-6)

    return _row(source, sample(-49999, 49999), sample(0, 5000),
                rng.choice((D(0), D("0.15"), D("0.3"))), sample(0, 1000),
                sample(800000, 1300000), sample(800000, 1300000))


def _cases():
    rng = random.Random(SEED)
    for index in range(240):
        length = rng.randint(1, 12)
        s = _contract(rng)
        b = _contract(rng) if index % 8 else s.copy()
        target = dict(**_basis(rng), base_currency="USD")
        yield s, b, target, [_random_row(rng, s) for _ in range(length)], [
            _random_row(rng, b) for _ in range(length)
        ]

    # Single-period dividend removal and fee add-back with unchanged FX.
    s = dict(_contract(rng), return_basis="net_total", fee_basis="net", currency="EUR")
    b = dict(s, return_basis="price", fee_basis="gross", currency="USD")
    target = dict(return_basis="price", fee_basis="gross", base_currency="USD")
    for tax in (D(0), D(1)):
        yield s, b, target, [
            _row(s, D("-0.499"), D("0.005"), tax, D("0.001"), D(1), D(1))
        ], [_row(b, D("-0.49"), D(0), D(0), D(0), D(1), D(1))]

    # R-01: nonzero cross-period products, arithmetic declarations and a
    # change to total return for both matching and differing source bases.
    s = dict(_contract(rng), return_basis="price", fee_basis="gross", currency="USD",
             reported_cumulative_method="arithmetic_sum")
    target = dict(return_basis="gross_total", fee_basis="gross", base_currency="USD")
    for basis in ("price", "net_total"):
        b = dict(s, return_basis=basis)
        sr = [_random_row(rng, s) for _ in range(3)]
        br = [_random_row(rng, b) for _ in range(3)]
        strategy = dict(s, reported_cumulative_return=sum(r["period_return"] for r in sr))
        benchmark = dict(b, reported_cumulative_return=sum(r["period_return"] for r in br))
        yield strategy, benchmark, target, sr, br


def _bundle(s, b, target, sr, br):
    contract = ContractFile(
        schema="basismatch.contract/1", frequency="daily", date_semantics="period_end",
        calendar_policy="exact", base_currency=target["base_currency"],
        target={k: target[k] for k in ("return_basis", "fee_basis")},
        series=dict(strategy=SeriesContract(**s), benchmark=SeriesContract(**b)),
    )
    returns = [
        ReturnRow(date=date(2026, 1, day), series_id=side, **row)
        for side, rows in (("strategy", sr), ("benchmark", br))
        for day, row in enumerate(rows, 1)
    ]
    return AuditBundle(contract=contract, returns=returns)


def _check_case(index, case, errors):
    s, b, target, sr, br = case

    def check(field, actual, expected):
        error = abs(actual - expected)
        errors[field] = max(errors[field], error)
        assert error <= LIMIT, (SEED, index, field, actual, expected, case)

    expected = ref.ref_waterfall(sr, br, s, b, target)
    spreads = expected["spreads"]
    bundle = _bundle(*case)
    result = audit_bundle(bundle)
    normalized = normalize_pair(bundle)
    assert len(normalized) == len(sr)
    for side, rows, source in (("strategy", sr, s), ("benchmark", br, b)):
        history = []
        for day, (row, actual) in enumerate(zip(rows, normalized, strict=True), 1):
            assert actual.date == date(2026, 1, day)
            history.append(ref.ref_normalize_row(row, source, target))
            check("period", getattr(actual, side + "_return"), history[-1])
            check("cumulative", getattr(actual, side + "_cumulative"), ref.ref_geometric(history))

    check("normalized_spread", result.normalized_spread, spreads[-1])
    steps = build_waterfall(*bundle.series_inputs(), bundle.contract.to_audit_target())
    for waterfall in (steps, result.waterfall) if result.waterfall else (steps,):
        assert tuple(step.step for step in waterfall) == STEPS
        for i, step in enumerate(waterfall):
            check("spread", step.spread_before, spreads[i])
            check("spread", step.spread_after, spreads[i + 1])
            check(step.step, step.effect, expected["effects"][i])
        check("closure", sum(step.effect for step in waterfall),
              result.normalized_spread - spreads[0])


def _check_endpoints(steps, raw, normalized, source_spread, comparable, required):
    if comparable:
        assert raw is not None
        assert abs(raw - source_spread) <= LIMIT
    else:
        assert raw is None
    if not required:
        assert not steps
        return

    assert tuple(step["step"] for step in steps) == STEPS
    before = D(steps[0]["spread_before"])
    after = D(steps[-1]["spread_after"])
    assert abs(before - source_spread) <= LIMIT
    assert abs(sum(D(step["effect"]) for step in steps) - (after - before)) <= LIMIT
    if raw is not None:
        assert abs(before - raw) <= LIMIT
    assert abs(after - normalized) <= LIMIT


@pytest.mark.parametrize("case", _cases())
def test_published_endpoints(case):
    s, b, target, sr, br = case
    bundle = _bundle(*case)
    result = audit_bundle(bundle)
    assert result.verdict in ("RECONCILED", "MATCH_DECLARED")
    assert result.normalized_spread is not None
    reexpressed = any(
        source["currency"] != target["base_currency"]
        or source["return_basis"] != target["return_basis"]
        or source["fee_basis"] != target["fee_basis"]
        for source in (s, b)
    )
    required = result.verdict == "RECONCILED" or reexpressed
    comparable = s["currency"] == b["currency"]
    source_spread = ref.ref_source_spread(sr, br)
    _check_endpoints([step.model_dump() for step in result.waterfall],
                     result.raw_spread, result.normalized_spread,
                     source_spread, comparable, required)

    report = build_report(bundle, result, normalize_pair(bundle))
    cumulative = report["cumulative"]
    raw = cumulative["raw_spread"]
    _check_endpoints(report["waterfall"]["steps"], None if raw is None else D(raw),
                     D(cumulative["normalized_spread"]), source_spread, comparable, required)


def test_seeded_oracle():
    errors = defaultdict(D)
    with localcontext(prec=28):
        for count, case in enumerate(_cases(), 1):
            _check_case(count, case, errors)
    assert count >= 200
    print(f"oracle v1 seed={SEED} count={count} max_error={max(errors.values())}",
          " ".join(f"{key}={value}" for key, value in errors.items()))


def test_seeded_verdicts():
    failures = []
    for index, case in enumerate(_cases(), 1):
        s, b, target, sr, br = case
        # PROJECT_BOOK §6.4 and BM-E treat source cumulative reporting as
        # diagnostic metadata. Arithmetic sums are flagged and recomputed.
        dimensions = ("return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff")
        if any(source["currency"] != target["base_currency"] for source in (s, b)):
            dimensions += ("fx_fixing",)
        matches = all(s[key] == b[key] for key in dimensions)
        expected = "MATCH_DECLARED" if matches else "RECONCILED"

        arithmetic = False
        for source, rows in ((s, sr), (b, br)):
            if source["reported_cumulative_method"] == "arithmetic_sum":
                arithmetic = True
                source["reported_cumulative_return"] = sum(row["period_return"] for row in rows)
        result = audit_bundle(_bundle(*case))
        if arithmetic:
            assert any("arithmetic" in warning.lower() for warning in result.warnings), (
                SEED, index, result.warnings
            )
        actual = result.verdict
        if actual != expected:
            differences = {key: (s[key], b[key]) for key in dimensions if s[key] != b[key]}
            failures.append(
                f"case {index} ({len(sr)} periods) {differences} target={target} "
                f"expected {expected}, got {actual}"
            )
    assert not failures, f"seed={SEED}\n" + "\n".join(failures)
