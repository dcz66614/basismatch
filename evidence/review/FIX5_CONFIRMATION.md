# FIX-5 independent confirmation · Astra

Candidate main `205d51dd8159ceb314fcda3e428d44395b5596da`. Local synthetic examples only. Both findings pass. Parent comparisons used separate git archives of src, schemas and examples with each tree's own src on PYTHONPATH.

## RR3-01 · PASS · a31cab6 and 0073dd6

Starting from BM-A, change one series member at a time on strategy and benchmark. The 14 original discrepancies cover empty and space for both optional fields and space for all three required fields. Adding empty required strings completes the 20-case cross product.

| Fields | Empty or whitespace on either side | Null | Omitted |
|---|---|---|---|
| methodology_url, fx_fixing | Parsed as None, RECONCILED | RECONCILED | RECONCILED |
| calendar_id, source_name, valuation_cutoff | UNKNOWN with full field path | INVALID | UNKNOWN with full field path |

For each of ten positions I tested empty, ASCII space, tab, NBSP alone, U+2003 followed by U+3000 and newline, 65,536 spaces, 65,536 Z characters, space-padded 文, null, omission, 42, false, empty list and empty object. All four wrong types yielded INVALID. In 16 additional runs with the affected side in JPY, each blank, null or omitted fx_fixing yielded UNKNOWN.

Draft202012Validator, parse_contract_json and load_bundle agreed in both directions on 140/140 mutations (52 accepted, 88 rejected). Required strings use `pattern: "\\S"` in JSON. All 36 required blanks failed declaration validation. run_audit routed all 36 to UNKNOWN and named the missing field. This fits PROJECT_BOOK verdict table (line 96) and R-05. A blank supplies no basis for judging comparability. Treating it as missing preserves uncertainty while keeping the declaration strict. Explicit null on a required string violates its type.

Before a31cab6 (3f99b31), 82 passed schema validation and 54 cases failed alignment checks, including 24 optional blanks and 30 nonempty whitespace-only required strings. Before 0073dd6 (5cb3fb9), declaration alignment passed but all 36 required blanks failed the missing-field check. A single space in strategy.valuation_cutoff returned INVALID.

## RR3-02 · PASS · 5cb3fb9

On BM-A I set strategy label, source_name and methodology_url to MARKER. For each case I compared result.warnings, report warnings and Streamlit AppTest render_evidence warning bullets after removing the bullet prefix. All eight matched exactly and were free of supplied markers, dates, decimal magnitudes and currency codes. AppTest covered the evidence component directly. The initial concurrent run exceeded 15 seconds, and the separate candidate rerun passed with a 150-second limit.

| Additional change | Verdict | Warning content |
|---|---|---|
| First strategy return 0.0115 → 0.123456 | INVALID | Generic reconstruction contradiction |
| Strategy JPY without fixing | UNKNOWN | Side and fx_fixing requirement |
| Omit strategy.calendar_id | UNKNOWN | Missing field path |
| Move first strategy date back one day | MISMATCH_UNRESOLVED | Coverage difference |
| Remove 0.002 dividend yields | MISMATCH_UNRESOLVED | Both sides and gross_dividend_yield |
| Report arithmetic_sum and 0.987654 | RECONCILED | Inconsistency and method caveats |
| Repeat first strategy date | INVALID | Duplicate date and side |
| Supply [“MARKER”] as calendar_id | INVALID | Field path and string_type |

Before 5cb3fb9 (a31cab6), reconstruction warning text included 2025-01-03 and 0.111956, the fixing warning included JPY and coverage included counts. Candidate report reconciliation retains max_abs_error = "0.111956" and first_divergence_date = "2025-01-03" for the contradiction.

I grepped src for warnings and formatted exceptions and traced audit.py, io.py, validation.py and ui_components.py. Dynamic diagnostic text uses fixed side names, component names, field paths and controlled messages. The reported-return, missing-component, missing-fixing, duplicate-date and wrong-type probes exercised those paths. No supplied value appeared in warning text.

## Regression

`.venv/bin/python -m pytest -q` passed 2,084 tests in 83.31 seconds. run_audit verdicts agreed on candidate and all three parents. BM-A, B, D and G were RECONCILED, C was MISMATCH_UNRESOLVED and E and F were MATCH_DECLARED.
