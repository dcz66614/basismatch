# P049 FIX-R2-01 independent confirmation

FIX-R2-01: CONFIRMED CLOSED (after one remediation round, FIX-R2-01b)

Scope: GPT final-review R2 P1-R2-01 (blocking) — `ReturnRow` post-construction
attribute assignment bypassed the Decimal input bounds of book §6.6 (adjusted
exponent ±100, scale ±100, ≤80 coefficient digits), and the 300-digit residual
cap rounded a true residual of `1e-10 + 1e-400` to exactly `1e-10`, so
`audit_bundle` returned a false `MATCH_DECLARED` for a reconstruction
contradiction that §6.6 requires to be `INVALID`. Confirmed on branch
`fix-r2-01` (commits `dfd326e`, `28b1447`, `cc22734`), merged to main
`b853994`. Confirmers did not build the fix and modified no code. Probe
scripts and raw output: `~/workspace/p049-establishment/r2-fix-evidence/`
(`fix_r2_01_confirm_probe*.py/.txt`, `fix_r2_01b_confirm_probe*.py/.txt`,
`fix_r2_01_evil_date_repro.py`, full-suite logs).

## Fix (three structural layers)

1. `validate_assignment=True` on the input models (`ReturnRow`, `TargetSpec`,
   `SeriesMap`, `SeriesInput`, `AuditBundle`); output models unchanged.
2. Entry re-validation at every §7.2 core interface (`audit_bundle`,
   `normalize_series`, `normalize_pair`, `build_waterfall`) before any
   arithmetic: the input model is serialized and re-validated so every field
   validator re-runs. `audit_bundle` returns `INVALID` on failure without
   touching arithmetic; the other entries raise `ValueError`. The round trip
   is JSON (`model_dump_json` → `model_validate_json`) with a Decimal
   serializer that reads the true coefficient/exponent via the unbound
   `Decimal.as_tuple`, so subclass `__str__` lies, floats and non-finite
   values fail closed instead of being laundered into legal values.
3. `exact_difference` fails closed: a residual span above the 300-digit exact
   precision range raises `ValueError` instead of truncating. For
   parse-bounded inputs the span never exceeds ~230 digits, so the cap is
   exact on every reachable verdict path; the raise is defence in depth for
   direct API use. The §6.6 boundary stays inclusive: a residual of exactly
   `1e-10` is within tolerance.

`pair_normalized` additionally re-validates its rows (finite Decimals, plain
dates) and raises `ValueError` on forged rows; it consumes computed
`NormalizedSeriesRow` values, which carry no input bounds by design, and no
verdict path consumes externally supplied rows.

## Confirmation rounds

Round 1 (on `28b1447`): **NOT CLOSED**. The original Decimal bypass was fully
closed (112 probes: `object.__setattr__`, `model_copy(update=...)`,
`model_construct`, list mutation, contract tampering, six Decimal fields,
all four entries, Decimal/str subclasses, `10**500`, bool/float/NaN/sNaN —
all rejected or `INVALID`), but one same-class residue leaked: a `date`
subclass overriding `__le__` survived the then python-mode re-validation
(Pydantic keeps date subclass instances), so out-of-order strategy dates
passed `check_date_uniqueness_and_order` and produced
`MATCH_DECLARED / component_reconciled` where §6.6/plan §4.4.1 require
`INVALID`. Reproduced by the confirmer and independently by the coordinator.

Round 2 (on `cc22734`, FIX-R2-01b): **CONFIRMED CLOSED**. 103 probes, no
leaks: date subclasses lying via `__le__`/`__lt__`/`__eq__`/`__hash__`/
`toordinal`/`isoformat`/`year`, `datetime` posing as `date`, model subclasses
lying via `__getattribute__` — out-of-order and duplicate dates all
`INVALID`; an honest date subclass audits identically to plain `date`.
Decimal/str subclass lies serialize by true value and are rejected;
float/NaN/sNaN/Infinity/bool tampering via `__dict__` or `model_copy` all
fail closed. Semantics unchanged: BM-A/B/D/G `RECONCILED`, BM-C
`MISMATCH_UNRESOLVED`, BM-E/F `MATCH_DECLARED`, JSON round trip verdict-equal;
11 Decimal boundary values round-trip tuple-identical; a lone-surrogate text
field yields `INVALID` and the report still renders. Full suite personally
re-run by the confirmer: 5,696 passed; presets 7/7.

## Fail-before evidence

New regression file `tests/integration/test_fix_r2_01_decimal_entry_validation.py`:
on the unfixed R2 freeze, 32 of 48 initial tests failed (assignment raised
nothing, tampered bundle returned `MATCH_DECLARED`,
`within_tolerance(1e-10, -1e-400)` returned `True`). The 01b additions
(61 tests) failed 17 on `28b1447` (EvilDate order bypass and serializer
surface). After the fix: GPT's exact case raises `ValidationError` at
assignment; a `__dict__`-forced tampered state audits `INVALID` with a
value-free warning (`returns.0.price_return (value_error)`);
`within_tolerance(1e-10, -1e-400)` raises `ValueError`;
`within_tolerance(1e-10, 0)` is `True`.

## Notes for the reviewer

- `normalize_series` does not itself check date order (plain and subclass
  dates behave identically; order is enforced by `audit_bundle` and
  `pair_normalized`). Semantics are unchanged from R2; stated here so the
  boundary is explicit.
- Extreme but legal inputs whose accumulated residual span exceeds 300
  digits now yield `INVALID` rather than a decisive mismatch verdict. That is
  the direct consequence of "never truncate" and fails closed; no baseline
  test is affected.
- JSON round-trip cost: `audit_bundle` at 10k rows/series 0.58 s → 0.66 s,
  20k/series 1.04 s → 1.51 s (same machine, before/after). Same order of
  magnitude; see the R3 benchmark log.
