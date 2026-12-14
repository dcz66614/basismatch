# P049 FIX-2b independent confirmation · Astra

**Gate failed on R-04.** Tested main 47191b26167e959eb67e5b1518292f6ab5f4e91c against 1b55d0e with Python 3.12.3 and local synthetic inputs only. No production edits.

## R-04 · STILL OPEN (P0)

The original 24 cases in `fix2_variants.py` printed no LEAK. Both previous residuals now redact fully. Three additional filenames still expose the synthetic marker.

| Local path supplied after `from:` | Complete report echo |
|---|---|
| `/home/Private Data/Report.v2 (SECRET)` | `from:[redacted-path] (SECRET)` |
| `~/O'Brien (SECRET)/data.csv` | `from:[redacted-path]'Brien (SECRET)[redacted-path]` |
| `\\server\Private Share\Report.v2 SECRET` | `from:[redacted-path] SECRET` |

Each of nine paths was placed separately in BM-F strategy and benchmark label, source_name, methodology_url, calendar_id, valuation_cutoff and fx_fixing. Each failing path leaked in all 12 echoes, all six corresponding difference values for the last three fields, and all 12 UNKNOWN reports after removing base_currency. No available normalized CSV exposed the marker. Three of nine injected warnings leaked, with the adjacent HTTPS URL preserved in all nine. For example, the first warning became `see [redacted-path] (SECRET) https://example.org/home/guide`.

In io.py, _PATH_EXTENSION treats .v2 followed by whitespace as the end of the filename. _REPORT_PATH stops at an internal apostrophe. Keep ambiguous filename suffixes and internal apostrophes inside the redacted span and retain the mixed URL tests.

## R-07 · CONFIRMED CLOSED

Checked the exact set of non-null cumulative fields. BM-F calendar and fee mismatches each retained audit raw spread but exported six nulls and no normalized CSV. BM-C, asymmetric dates, missing source_name (UNKNOWN), explicit null reported fields (INVALID) and direct duplicate INVALID also exported six nulls. Duplicate and missing row counts were each two in their respective variants.

BM-A/B/D (RECONCILED) and E/F (MATCH_DECLARED) exported all six values. G (RECONCILED) exported only the normalized three. With gross target fees, E remained MATCH_DECLARED and exported all six with raw spread 0.0063184 and normalized spread 0.00632209534. F lacked components, remained MATCH_DECLARED and exported only the raw three with no normalized CSV.

## R-16 · CONFIRMED CLOSED

All seven input_sha256 values matched independently generated baseline reports, including BM-A `4e680de8247db9238f1b3c3ecbcbd2b9bbdf65a42baae580935c6d34af183454`. Eight recursive key rotations per preset preserved the digest. For BM-F all 16 combinations of absent and explicit None for the two reported fields on each side gave the baseline digest in validated models. On JSON intake the absent case passed and all 15 explicit-null variants correctly returned INVALID with a different input digest.

## Regression and fail-before results

Candidate full suite passed 389 tests. Both revisions produced schema-valid, byte-repeatable reports. A/B/D/G remained RECONCILED, C MISMATCH_UNRESOLVED and E/F MATCH_DECLARED. Removing the sole addition, waterfall.units = decimal_return, yielded exact parsed equality for every preset. The script prints each full digest.

For each fix, extracted `git archive FIX^` into a separate temporary directory, overlaid only `git archive FIX <changed tests>` and ran the repository venv's `python -m pytest -q --tb=short <changed tests>` there with PYTHONPATH=src. All used tests/integration/test_io.py. R-07 also used tests/e2e/test_app_flow.py.

| Fix | Parent | Failed | Passed | Failure evidence |
|---|---|---:|---:|---|
| d2521f1 | 4ce67b4 | 13 | 66 | 12 path echoes and mixed warning |
| 247a7ad | d2521f1 | 3 | 88 | Missing dividends report, fee mismatch report and UI |
| f679752 | 247a7ad | 6 | 75 | A/B/C/D/F/G digest assertions |

## Local replay

Run from the candidate root with the evidence scripts present. The extension exits nonzero after printing all cases if any marker survives. Its four counters track complete echoes, differences, CSVs and partial reports in that order.

```bash
export PYTHONPATH=src STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
py="$PWD/.venv/bin/python"
probe="$PWD/evidence/review/fix2b_variants.py"
tmp=$(mktemp -d)
git archive 1b55d0e | tar -xC "$tmp"
(cd "$tmp" && "$py" "$probe") > "$tmp/base.json"
"$py" -m pytest -q
"$py" evidence/review/fix2_variants.py
"$py" "$probe" "$tmp/base.json"
```
