# FIX-R1-03 Independent Confirmation

**Verdict: FIX-R1-03: CONFIRMED CLOSED**

- Fix: `f340d6d` (merge `4ba8f41`), confirmed at main HEAD `c1d3446`
- GPT R1 finding (P2): raw spread published under differing return definitions without a non-comparability label
- Confirmer: independent (did not build the fix); executed probes only, no code modified
- Probe script output: `~/workspace/p049-establishment/r1-fix-evidence/confirm03_probes.txt`
- Astra judgment: `~/workspace/p049-establishment/r1-fix-evidence/confirm03_astra.txt`

## Fix claims vs. evidence

| # | Claim | Probe | Result |
|---|---|---|---|
| 1 | Report cumulative always carries `raw_spread_comparable` + `raw_spread_basis`, incl. failure reports | BM-A..G via `run_audit`; malformed input (`garbage,csv` / `{not json`) | PASS — all 7 presets + failure report carry both fields; failure report = `False`/`source_basis_diagnostic` |
| 2 | Comparable only when currency, return_basis, fee_basis, calendar_id, valuation_cutoff equal AND fx_fixing equal-or-both-base | 13 constructed contract pairs against `raw_spread_comparable` | PASS — see rule table below |
| 3 | `reported_cumulative_method` excluded | Method-only pair; BM-E preset | PASS — True; BM-E label True/comparable |
| 4 | Numeric raw_spread and waterfall unchanged | All 7 presets executed at `090ed80` (pre-fix worktree) and HEAD; raw/normalized spreads + every waterfall step compared | PASS — byte-identical numbers; BM-A waterfall 0.4566048375 pp → −0.1525039625 pp |
| 5 | UI labels non-comparable spreads | `verdict_display` + `waterfall_figure` executed | PASS — see UI table below |
| 6 | Report schema requires both fields | jsonschema validation of generated report; deletions; bad enum | PASS — missing either field or bad enum rejected |

### Probe 1 — presets (raw_spread vs expected.json, exact)

| Preset | raw_spread | Labels | Verdict |
|---|---|---|---|
| BM-A | 0.004566048375 = expected | False / source_basis_diagnostic | RECONCILED |
| BM-B | 0.003672085248 = expected | False / source_basis_diagnostic | RECONCILED |
| BM-C | None = expected | False / source_basis_diagnostic | MISMATCH_UNRESOLVED |
| BM-D | −0.003060677 = expected (fee-only diff) | False / source_basis_diagnostic | RECONCILED |
| BM-E | 0.0063184 = `geometric_spread` in expected.json (reported-method-only diff) | True / comparable | MATCH_DECLARED |
| BM-F | 0.001998954 = `spread` in expected.json | True / comparable | MATCH_DECLARED |
| BM-G | None = expected | False / source_basis_diagnostic | RECONCILED |

Note: BM-E/BM-F expected.json store the spread under `geometric_spread`/`spread`, not `raw_spread`; values match exactly.

### Probe 2 — comparability rule (13 pairs, all as expected)

False: dividend-only (return_basis), fee-only, calendar-only, cutoff-only, currency diff, fx_fixing diff non-base (EUR), fx one-None-vs-set non-base.
True: fx_fixing diff both base USD, fx_fixing diff both base EUR (target base EUR), fx one-None-vs-set both base, reported-method-only, identical, source_name/label-only.

### Probe 4 — UI strings

- Non-comparable: `Raw spread (source-basis diagnostic — definitions differ, not comparable)` — contains both required phrases.
- Comparable: plain `Raw spread`.
- Hidden-value case (verdict UNKNOWN, value suppressed): plain `Raw spread` label with `—` value (R-07 behaviour preserved).
- Waterfall baseline: `Raw spread (source-basis diagnostic)` when non-comparable; plain `Raw spread` when comparable.

### Probe 5 — diff inspection

`git diff 090ed80..f340d6d -- src/`: numeric-computation files untouched (`decimal_math.py`, `attribution.py`, `compounding.py`, `dividends.py`, `fees.py`, `fx.py` — zero diff). Changes are: `contract_diff.py` (new `raw_spread_comparable` delegating to the pre-existing `contracts_match`), `audit.py` (one assignment after `_audit_bundle`), `io.py` (report assembly adds the two fields), `models.py` (field default `False` + derived `raw_spread_basis` property), `ui_components.py`/`app.py` (labels/captions). Executed pre/post numeric identity (Probe 4 in table above) corroborates.

### Probe 6 — suite

`pytest -q`: **2292 passed**. `scripts/validate_presets.py`: **7/7 passed**.

## Astra judgment (WorkBuddy gpt-6.2-astra)

Verdict: **CONFIRMED CLOSED**.

1. Rule matches §7.3 semantics: currency/return_basis/fee_basis establish what the returns measure; calendar/cutoff establish the period; fx_fixing must agree unless both series are already in base currency. No field evidently missing or wrongly included.
2. Excluding `reported_cumulative_method` is sound: both raw cumulatives use the same geometric calculation on period returns (§6.4); the source's method matters to reconstruction checking, not to the published spread.
3. No non-comparable numeric spread is published unmarked in the verified paths. Caveat: the schema does not reject contradictory pairs (`comparable=true` + `basis=source_basis_diagnostic`) in hand-authored reports.

## Confirmer's notes

- Astra's caveat verified by execution: a hand-edited report with a contradictory pair validates against the schema (no cross-field constraint). Generated reports cannot produce it — `raw_spread_basis` is a derived property of the boolean in `models.py`, and failure reports default to `False`. This is outside the fix's claim (schema requires both fields, which holds) and does not reopen the P2; recorded here as a known limitation for any future schema tightening.
- `AuditResult.raw_spread_comparable` defaults to `False`, so any path that forgets to set it labels conservatively (diagnostic) rather than comparable — fail-safe direction.
- Builder evidence (`fix03_fail_before.txt` / `fix03_pass_after.txt`) is consistent with these probes: pre-fix BM-A cumulative lacked both fields and `verdict_display` had no label; post-fix 2153 passed at fix time (2292 now, after later fixes merged).
