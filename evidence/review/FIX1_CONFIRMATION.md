# P049 FIX-1 independent confirmation by Astra

Candidate `16f28dec1c2cc5b16b6b18a8d4f2979e7262ea58` matched main. All five findings are **CONFIRMED CLOSED**. No new findings surfaced in this scope. Other review findings remain outside this decision.

## Method

I ran the unmodified review script on d0833e8 and the candidate, then added synthetic variants on the candidate. Commands from the repository root:

```sh
PYTHONPATH=src .venv/bin/python evidence/review/reproduce.py
PYTHONPATH=src .venv/bin/python evidence/review/fix1_probes.py
PYTHONPATH=src .venv/bin/python -m pytest -q
```

For each fail-before run I used an isolated tree of the immediate parent. R-01 used a detached Git worktree. The other four used separate temporary directories populated by `git archive <fix>^`. I overlaid only the changed unit test files from `git show <fix>:<path>`, leaving production and oracle code at the parent. From each tree I ran the candidate virtual environment's Python with `PYTHONPATH=src` and `-m pytest -q <changed unit test files> --tb=short`. Counts below cover those files. Each run exited 1 with substantive regression failures. Some parameterized controls already passed on the parent.

## R-01 · P0 · CONFIRMED CLOSED

On d0833e8 with e2f7787's test_attribution.py, 2 failed and 11 passed. The BM-E published-spread regression saw 0.0059470 instead of 0.006318400. The compounding step was 0.000371400 instead of zero.

Original BM-E gross-fee probe residual fell from 0.000371400000 to 0E-12. Strategy-only and dual arithmetic reporting both closed against independently compounded returns. BM-G with both arithmetic reports and gross target fees had nonzero fee and FX effects. Its mixed-currency raw spread stayed null. The local geometric difference below is the internal waterfall start. Both result and serialized steps passed endpoint and closure checks.

## R-08 · P1 · CONFIRMED CLOSED

On e2f7787 with 72352cc's test_audit_reconciled.py and test_dividends.py, 2 failed and 51 passed. The audit maximum regression returned 0.0010 instead of 0.02. The partial-row helper raised MissingEvidenceError on price_return.

The original two-error report now gives 0.02 and retains January 3 as the earliest contradiction. Three errors split across sides peaked on the last benchmark row at 0.04. Three benchmark errors peaked on the middle row at 0.03. Both retained the first date.

## R-02 · P0 · CONFIRMED CLOSED

On 72352cc with 41db3c6's test_audit_reconciled.py, 4 failed and 26 passed. Two contradiction tests got MATCH_DECLARED, the earliest-date test got January 6 instead of January 3, and the partial warning was absent.

The original one-sided error of 0.001 changed from MATCH_DECLARED with CSV to INVALID without CSV. With prices missing on both sides, a later benchmark contradiction and a later strategy contradiction were each detected. Consistent partial rows kept declaration-only status with a warning.

## R-03 · P0 · CONFIRMED CLOSED

On 41db3c6 with 0c63c79's test_audit_reconciled.py and test_contract_diff.py, 5 failed and 44 passed. BM-G missing fee and BM-A missing withholding incorrectly reconciled. Three evidence-list cases omitted source requirements.

Blanking every BM-G strategy fee now blocks normalization. The zero maximum reflects checked rows only. Removing individual fields on the third strategy row, including either FX rate with net fees intact, also blocked normalization. Each report named the missing field in required_evidence.

## R-06 · P1 · CONFIRMED CLOSED

On 0c63c79 with 0629f81's test_audit_verdicts.py, 2 failed and 21 passed. Both opposite-method warning assertions failed. The original BM-E benchmark case now warns in both result and report. The reverse case names geometric, and neither-match cases give the inconsistency warning. All retained MATCH_DECLARED.

## Shared gates and original candidate output

316 tests passed. The priority and tolerance subset of test_audit_verdicts.py passed all 11 selected cases, including structural errors before missing fixing and date mismatch before contract comparison. Source error 1e-10 passed and 1.001e-10 failed. The first seven output lines matched d0833e8 exactly. Each preset report passed schema validation and repeat serialization.

```text
A RECONCILED schema and repeat OK
B RECONCILED schema and repeat OK
C MISMATCH_UNRESOLVED schema and repeat OK
D RECONCILED schema and repeat OK
E MATCH_DECLARED schema and repeat OK
F MATCH_DECLARED schema and repeat OK
G RECONCILED schema and repeat OK
closure 0.006318400 0.006318400 0E-12
one-sided INVALID {'max_abs_error': '0.001', 'first_divergence_date': '2025-01-03'} False
two errors INVALID None {'strategy_raw': '0.0052304', 'benchmark_raw': '0.0186286', 'strategy_normalized': None, 'benchmark_normalized': None, 'raw_spread': '-0.0133982', 'normalized_spread': None} {'max_abs_error': '0.02', 'first_divergence_date': '2025-01-03'}
wrong method ['benchmark: The reported cumulative matches arithmetic_sum but method declares geometric.'] []
missing net fee MISMATCH_UNRESOLVED insufficient 0.000 False
```

## Extended candidate output

R-01 columns after the reporting side give start, normalized end and residual. Trailing False on blocked cases means no normalized CSV.

```text
R-01 E strategy 0.006318400 0.00632209534 0E-12
R-01 E both 0.006318400 0.00632209534 0E-12
R-01 G both 0.00589923937945550625 0.019055290029953776041666666 0E-27
R-08 INVALID {'max_abs_error': '0.04', 'first_divergence_date': '2025-01-03'} False
R-08 INVALID {'max_abs_error': '0.03', 'first_divergence_date': '2025-01-03'} False
R-02 INVALID {'max_abs_error': '0.002', 'first_divergence_date': '2025-01-07'} False
R-02 INVALID {'max_abs_error': '0.003', 'first_divergence_date': '2025-01-06'} False
gate INVALID {'max_abs_error': '0.0000000001001', 'first_divergence_date': '2025-01-03'} False
gate MATCH_DECLARED 1E-10
R-02 MATCH_DECLARED declaration_only
R-03 fee_drag MISMATCH_UNRESOLVED insufficient False
R-03 withholding_tax_rate MISMATCH_UNRESOLVED insufficient False
R-03 price_return MISMATCH_UNRESOLVED insufficient False
R-03 fx_rate_start MISMATCH_UNRESOLVED insufficient False
R-03 fx_rate_end MISMATCH_UNRESOLVED insufficient False
R-06 geometric .019 benchmark: The reported cumulative matches arithmetic_sum but method declares geometric.
R-06 arithmetic_sum .0186286 benchmark: The reported cumulative matches geometric but method declares arithmetic_sum.
R-06 arithmetic_sum .05 benchmark: The reported cumulative return is inconsistent with the period returns.
R-06 geometric .05 benchmark: The reported cumulative return is inconsistent with the period returns.
```
