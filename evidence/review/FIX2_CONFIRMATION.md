# P049 FIX-2 independent confirmation · Astra

Candidate main 63c273e3fbdc129a5053b717dac8b5752c463a84 against 1b55d0e. **Gate failed.** Local synthetic data only, Python 3.12.3. No production edits.

## Findings

- **R-09 CONFIRMED CLOSED.** BM-F intake rejected JSON number 0.25, integer 1, true, null and strings `1_2`, `1.`, `.5`, `+1`, ` 0.25`. Audits returned INVALID. Schema-valid `"1e2"` loaded as 100 and reserialized within schema. CSV `1_2` and `+0.01` failed both parsers.
- **R-10 CONFIRMED CLOSED.** Percent marker, unknown and duplicated private headers, invalid date and 175,000-character field produced no marker in direct or wrapped messages. Variant audit warnings contained only structural details, e.g. `returns.csv: CSV line 2: invalid CSV structure`. The original percent probe checked both parser messages.
- **R-05 CONFIRMED CLOSED.** Original strategy omissions and all nine independent omissions returned schema-valid UNKNOWN. These covered benchmark currency, fee_basis, return_basis, calendar_id, valuation_cutoff, source_name, target return_basis and fee_basis, and root base_currency. Each of the nine paired separately with a bad CSV decimal, lowercase strategy currency or truncated JSON with valid CSV gave INVALID (27/27). AppTest uploaded missing base_currency, reached RESULT and rendered UNKNOWN without error or exception.
- **R-04 STILL OPEN (P0).** Original colon prefix now redacts. Windows drive, UNC, tilde and spaced POSIX filenames passed across four fields. The URL `https://example.org/home/guide` survived. But `from:/home/Private Data/End SECRET` becomes `from:[redacted-path] SECRET` and `from:/home/Private (SECRET)/data.csv` becomes `from:[redacted-path] (SECRET)[redacted-path]`. Both expose the marker in label, source_name, fx_fixing and calendar_id, including the latter two difference values. Eight leaking JSON reports out of 24. All 18 available normalized CSVs were clean. Calendar mismatch suppressed the other six. Extend io.py's path matching through spaced extensionless names and parentheses, retaining URL handling.
- **R-07 STILL OPEN under the requested all-null MISMATCH check.** Original availability defects passed. BM-E double contradiction, BM-F missing fixing, direct duplicate INVALID, BM-C and asymmetric dates had six nulls. Adding one duplicate per side counted two. Moving only the final benchmark date from Jan 7 to Jan 8 counted two missing rows. All presets had schema-valid waterfall units `decimal_return`. However BM-F with only benchmark fee_basis set to gross gives MISMATCH_UNRESOLVED with strategy_raw 0.010007936, benchmark_raw 0.008008982 and raw_spread 0.001998954. Only normalized fields are null. This is a scope distinction. The exporter honors the audit's available raw spread, as the original R-07 requires. The stricter blanket null check fails because io.py build_report gates raw fields on spread availability. Existing unit tests also expect audit-level raw spread for calendar mismatches. Apply any blanket suppression at report level.

## Fail-before evidence

For each row, extracted `git archive FIX^` into a fresh temporary directory, overlaid only `git archive FIX <changed test files>` from that fix, then ran the repository venv's `python -m pytest -q --tb=short <changed test files>` there with PYTHONPATH=src. Counts include existing tests in those files. All collected and ran.

| Fix | Failed | Passed | Observed failures |
|---|---:|---:|---|
| 03a6c69 | 15 | 73 | Eight JSON and one CSV rejection failures, six invalid null round trips |
| c2fd2d6 | 6 | 28 | Three direct marker leaks and three wrapper diagnostic expectation failures |
| f06b8ed | 28 | 48 | 15 omissions, 10 priority cases, two UI flows and one privacy test expecting an audit report |
| 915f0d8 | 3 | 59 | Complete and incomplete echoes and mixed URL/path warnings |
| 6d24ec0 | 5 | 123 | Two unavailable results, duplicate count, absent units and old schema rejecting units |

## Gates and new finding

Candidate `python -m pytest -q` passed 373 tests. Ran `PYTHONPATH=src python evidence/review/reproduce.py` and sibling `fix2_variants.py`. The original script's simulated timing miss is intentional. A–G passed Draft 2020-12 with format checking and byte-identical repeat serialization. Verdicts unchanged across baseline and candidate. A/B/D/G RECONCILED, C MISMATCH_UNRESOLVED, E/F MATCH_DECLARED.

**P049-R-16 (P1) — input digest drift outside allowed report changes.** Read each preset's unmodified returns.csv and contract.json, ran io.run_audit, compared UTF-8 io.report_to_json bytes and parsed objects on 1b55d0e, 03a6c69 and candidate. BM-A report SHA-256 changed from
`ae1dddf067fc88df54e920d649597da95f85e69b20e9ab13a0096fe1357d1df5` to
`46302aee8b8f2be3ba985fb86547da2479be0a60eed0c0440aa2a8210de6be5c`.
The complete semantic BM-A diff was

```diff
- input_sha256 4e680de8247db9238f1b3c3ecbcbd2b9bbdf65a42baae580935c6d34af183454
+ input_sha256 32efc89eec6ad4ddc390a1c788e5604ed89b783f62c432b03e8e0858adc1c610
+ waterfall.units decimal_return
```

A/B/C/D/F/G changed input_sha256 already at 03a6c69. E retained its digest. R-09's models.py serializer omits absent reported cumulative fields previously emitted as null. build_report hashes this serialization, so identical input files acquire different identifiers across versions. Removing only waterfall.units from each candidate object exactly reproduced the corresponding 03a6c69 object. No other changes. Separate digest serialization from wire output to preserve identifiers or explicitly version the digest change and update the gate.
