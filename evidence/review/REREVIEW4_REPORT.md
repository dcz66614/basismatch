# Astra · Round 4 · HOLD

**P0 0 · P1 2 · P2 1** against main `67389ccd57d5a95097dfcef3a2049d0c386c08a0`. Two P1s block the gate. Counts cover the functional review below. Privacy and diagnostic coverage relies on existing regressions and source inspection. I did not perform independent adversarial vulnerability discovery or verify every possible echo and exception path.

Frozen basis was PROJECT_BOOK §§5–8, 10, 13 and IMPLEMENTATION_PLAN §§4, 6 with ../00_control/GATE_ADDENDUM.md. The probe read packs 01–08 and matched all 48 indexed file hashes and source contents. I inspected relevant sections and implementation paths selectively. Prior closures were taken as given.

## Reproduce from repository root

```sh
export PYTHONPATH=src
.venv/bin/python evidence/review/rereview4_probes.py
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/oracle
.venv/bin/python scripts/validate_presets.py
.venv/bin/python scripts/benchmark_runtime.py
```

The probe prints observations for findings and asserts controls. A successful exit permits reproducing all findings together.

## RR4-01 · P1 · Schema accepts five trailing line feeds rejected at intake

Look for `True False INVALID` in the probe's schema, parser and verdict columns. In BM-A replace base_currency or either series currency with JSON string `"USD\n"`, or set either reported_cumulative_return to `"0.01\n"`. Each change is independent. The repository's Python Draft202012Validator accepts each contract. parse_contract_json rejects it and run_audit returns INVALID. No reverse discrepancy appeared in the matrix.

In schemas/basismatch.contract.v1.schema.json the currency and decimal_string patterns end with $. Python regex search allows that anchor immediately before a final LF. The currency model and decimal fullmatch in models.py require the actual end. This is a validator-dependent interoperability failure under class 3. Keep intake strict and disallow line terminators explicitly in the schema. Test both sides and base currency.

## RR4-02 · P1 · Rounding changes the reconstruction verdict

See the last numeric probe line. In BM-A change only the first benchmark period_return to `0.01000000010000000000000000000000000001`. The price component remains 0.01. The supplied value is strictly greater than the exact upper bound 0.0100000001. The probe compares the two Decimals directly. The engine returns RECONCILED with max error 1E-10 after rounding. Controls at 9.9E-11 and 1E-10 reconcile and 1.01E-10 is INVALID.

dividends.py lines 111–115 round the subtraction to 28 digits before applying the gate. decimal_math.within_tolerance also compares a rounded difference. I interpret book §6.6 and plan §4.4 as applying the inclusive threshold to the supplied decimal versus the reconstructed value. The wire has no 28-significant-digit cap. Preserve the 28-digit formula context and compare the residual without losing the deciding digit. The observed numerical excess is tiny but the categorical verdict changes.

## RR4-03 · P2 · Blank optional label survives export

The final probe lines set BM-A strategy.label to two spaces. Parsed label remains two spaces and the report contains that literal label. The same test gives None for methodology_url and fx_fixing. models.py applies its blank validator to those two fields only. Include label for consistent optional text handling. No verdict impact observed. This applies the requested optional-blank rule to display metadata.

## Gate addendum

| Class | Method and result |
|---|---|
| 1 Wire | Duplicate frequency in both orders and identical duplicates, Python alias, case, extra member, numeric versus decimal text, percent, BOM and invalid UTF-8 via UI surrogateescape on either file. Controls rejected as expected. RR4-01 concerns schema acceptance. |
| 2 Required | Compared §5.3 and §4.2 lists to required arrays and deleted each required member individually. No silent defaults. Structural omissions including compounding were INVALID. Missing key metadata was UNKNOWN. |
| 3 Alignment | 193 schema-derived cases across root, target, series and both sides including null, empty, spaces, enums and omissions. Compared both directions and validated every emitted report plus A–G against report schema. Report is output only. Required comparability text blanks routed UNKNOWN, fixed literals INVALID. RR4-01 and RR4-03. |
| 4 Diagnostics | Checked existing integration and UI tests plus parser, load_bundle, audit_bundle, run_audit_data, run_audit and UI handling paths. CSV and contract exception-chain tests, reconstruction and missing-fixing warning regressions and UI tests passed. Partial coverage of all entry points, especially UI exception chains. |
| 5 Verdict | Rotated conflicting duplicate values, checked absent versus malformed declarations, priority regressions and tolerance controls. BM-G missing FX start, dividend, tax or fee separately gave MISMATCH_UNRESOLVED with no normalized spread or CSV. RR4-02. |
| 6 Redaction | Existing integration whitelist, URL userinfo, query, fragment, path and composite cases plus contract, difference, warning, required evidence, CSV and UI regressions passed. No independent exhaustive redaction assessment. |

## Core evidence

- Full suite 2,084 passed. Separate oracle 247 passed including independence and seeded checks. reference_impl uses Decimal and math independently of engine helpers. Preset validator 7/7. A, B, D and G reconciled, C unresolved, E and F MATCH_DECLARED.
- BM-A exact strategy 0.024060048375, benchmark raw 0.019494 and normalized 0.025585088. Spreads 0.004566048375 and -0.001525039625 give +0.45660484 and -0.15250396 pp at book precision. BM-G independently compounded price plus after-tax dividends less fees with end/start FX for EUR. Both normalized endpoints agreed within 1E-10.
- Checked each waterfall transition and final published normalized spread. Used published raw spread where present. For mixed currencies BM-G used the first step opening spread because raw spread is unavailable. No independent published raw endpoint exists there. Report schema passed. BM-E arithmetic warning and geometric recomputation passed.
- UI source and tests cover local status, declaration-only wording, order dependence and evidence. BM-G socket-block regression and telemetry configuration checks passed. No live browser or external data used.
- Python 3.12.3 Linux, four reported CPUs, seed 49. Three repetitions per size. 10k rows per series took 2.078202, 1.717808, 1.725495 seconds, median 1.725495 within 3 seconds. Informational 20k median 3.672707 seconds. Timer covers audit, normalization and report construction on prepared bundles. Generation, parsing, serialization and UI are outside timing. RSS increases of 34.72 and 66.42 MiB are process high-water deltas.
