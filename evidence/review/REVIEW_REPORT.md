# P049-T013 independent review

**FAIL — release blocked. P0 count 5, P1 count 7, P2 count 3, P3 count 0.** All 15 findings are open. Create separate FIX tasks and require independent confirmation of P0/P1 closure under plan T013. No production changes.

Reviewed 2026-12-13 UTC by OpenAI GPT-6 (Codex). Candidate `c19ba967ffbc985b447b2c10cdacaaf9e524b32e` was both main and p049-t013 HEAD at dispatch. Read **46/46** indexed files directly and verified all SHA-256 values. Read frozen book 1.0.0 in full and plan §§4, 6, 9, 10.2 plus relevant task cards. For PROJECT_BOOK.md and IMPLEMENTATION_PLAN.md, `git log 3ec6caa..HEAD --` with both paths returned no commits and `git diff --exit-code 3ec6caa HEAD --` with both paths returned 0 with no output.

## Findings

Run `PYTHONPATH=src .venv/bin/python evidence/review/reproduce.py` from repository root. The script prints candidate behavior, validates serialized reports and checks repeatability. It exits successfully when the observations complete. B denotes PROJECT_BOOK.md and P denotes IMPLEMENTATION_PLAN.md. Bare production filenames are under src/basismatch/.

| ID | Severity | File and line | Spec | Defect and impact | Reproduction and observed evidence | Recommended fix |
|---|---|---|---|---|---|---|
| P049-R-01 | P0 | attribution.py:73, audit.py:234 | B §§6.4–6.5, 11.3, P §9 | Arithmetic source reporting changes the waterfall baseline while the public raw spread remains geometric. Effects fail the required closure. | Set BM-E target fees to gross. Raw 0.0063184, first spread 0.005947, absolute residual 0.0003714 exceeds 1e-10. | Anchor attribution to the published raw spread, separate arithmetic diagnostics and assert closure against both published endpoints. |
| P049-R-02 | P0 | audit.py:245–263, 75–84 | B §2.3, P §4.4.7 | The match branch skips a checkable contradiction when the other series lacks any price. | BM-E first strategy return 0.016, first benchmark price blank. MATCH_DECLARED with normalized CSV despite reported error 0.001. | Check each reconstructible row independently before any comparable verdict. Reject contradictions even with partial evidence elsewhere. |
| P049-R-03 | P0 | contract_diff.py:77, audit.py:290–322 | B §§2.3, 6.2, P §§4.4.5–6, 9 | Missing source fee evidence is swallowed when net fees stay net during FX conversion. The audit certifies component reconciliation without rebuilding both sources. | Blank all strategy fee drags in BM-G. RECONCILED, component_reconciled, null maximum error and normalized CSV. | Require successful source checks on both sides before RECONCILED. List missing fee_drag and withhold normalization on unresolved mismatches. |
| P049-R-04 | P0 | io.py:39–42, 176–184 | B §§7.3, 13, P T009 | A colon before a POSIX path defeats redaction in exported metadata. | BM-F strategy source_name set to `source:/home/synthetic/data.csv` survives intact. | Recognize embedded local paths including punctuation and spaces. Preserve legitimate web URLs with explicit URL handling and test all free-text fields. |
| P049-R-05 | P0 | models.py:76–81, io.py:105–109, 297, app.py:74–75 | B §§2.3, 12.1, P §§4.4.2, 6.2 | Omitted key series declarations never reach UNKNOWN. The import raises and prevents an audit. | Remove BM-F strategy currency, return_basis or fee_basis individually. Each raises Field required. Missing non-base fixing does reach UNKNOWN. | Distinguish absent metadata from malformed structure at intake. Support incomplete declarations in UNKNOWN reports with corresponding schema tests. Preserve INVALID priority. |
| P049-R-06 | P1 | validation.py:59–67 | B §6.4 | An amount matching only the opposite cumulative method passes silently. | Keep BM-E benchmark 0.019 and declare geometric. True product minus one is 0.0186286. Warnings and differences both empty. | Compare against the selected method and explain an opposite-method match in both directions. |
| P049-R-07 | P1 | io.py:148–165, 204, 246 | B §§2.3, 7.3 | Export recomputes unavailable raw results and hardcodes zero duplicates. Consumers can see a spread rejected by the audit. | Two BM-E contradictions yield INVALID with null audit spread and report -0.0133982. Both BM-F currencies EUR without fixing yield UNKNOWN with report 0.001998954. Append a duplicate via direct bundle API and build report. Count 0, spread 0.010079017488. | Respect audit availability, suppress incomparable cumulatives and count duplicate series/date pairs before set conversion. |
| P049-R-08 | P1 | dividends.py:93, 107–113 | B §7.3, §8.1 | The reported maximum is the first failing error per series. | BM-E first two strategy returns 0.016 and -0.03. Report shows 0.001 despite a later 0.02 error. | Track earliest contradiction and maximum independently across all checkable rows and both series. |
| P049-R-09 | P1 | models.py:34–45, 84, 268, schemas/basismatch.contract.v1.schema.json:1 | B §5, P T009 | JSON intake accepts values outside the published decimal-string contract. | Set BM-F reported_cumulative_return to integer 1, explicit null or string `1_2`. All pass intake and fail the contract validator. Float 0.25 is rejected correctly. | Validate the wire format before Decimal conversion. Keep internal numeric types separate and ensure canonical round trips conform. |
| P049-R-10 | P1 | models.py:235, 260–261, io.py:94–96 | B §13, P §6.5 | Direct CSV parser exceptions expose input values. The wrapper sanitizes the message and no runtime logging leak was observed. | Replace BM-F 0.008 with 91.234%. The marker appears in parse_returns_csv's exception and is absent from load_bundle's message. | Sanitize at the parser boundary, suppress raw chained errors and test direct and wrapped diagnostics for cells and headers. |
| P049-R-11 | P1 | tests/oracle/test_oracle.py:118–125, tests/oracle/reference_impl.py:68–80 | B §11.3, P §§6.1, 6.3 | The oracle tests closure against its own source convention and permits an absent result waterfall by testing the helper alone. This misses R-01. | Run oracle tests and the closure probe. All 242 cases pass despite the public endpoint failure. | Independently compute geometric raw spread for comparable units, check both result and report endpoints and require steps when attribution applies. Keep a separate mixed-currency control. |
| P049-R-12 | P1 | ui_components.py:87–94 | B §7.2, P §4.3 | The chart helper implements a period-return formula in caller Decimal context. The normal app supplies periods explicitly. | Pass cumulative values 0.1 and 0.21 without periods to build_curve_data. The UI infers 0.1 twice. | Require core-provided periods or show unavailable. Keep rebasing and pp formatting in presentation. |
| P049-R-13 | P2 | scripts/benchmark_runtime.py:108–116 | B §11.3, P §§6.5, 10.2 | Automation relying on process status misses a failed time target. Actual candidate timing passed. | Script substitutes a 4 s median. main prints TARGET_MISSED and returns None, so normal program termination succeeds. | Return nonzero on a missed target and retain measured timings and any documented baseline exception. |
| P049-R-14 | P2 | app.py:109–116, 222–228, io.py:305–307 | B §§4.3, 8.1, P §6.5 | Audit eagerly serializes both exports in memory and reparses CSV. No automatic file write or download observed. | AppTest runs BM-A without clicking download. Both serializer call counts equal 1. | Retain typed rows for charts and defer export serialization until explicit action. |
| P049-R-15 | P2 | README.md:1–4, pyproject.toml:23–27 | B §14, P §§9, 10.2, T014 | Skeleton README cannot guide a clean launch or explain limitations. Release packaging evidence remains pending. | Read README and list tracked screenshots and archives. No clean BM-F screenshot, SOURCE.zip or release manifest in this checkout. T001_ENV.md:46 honestly records WINDOWS_NOT_TESTED. | At T014 document lock install, local package or src path setup, loopback launch, templates, presets, assumptions, evidence limits and Windows status. Complete clean screenshot and verify final package hashes. |

## Area decisions

| Area | Decision | Evidence |
|---|---|---|
| Formulas | FAIL | R-01. PR uses price, TR adds d, NTR adds d(1-w), fee subtracts beginning-NAV drag, FX multiplies by end/start with no inversion, geometric uses the growth product. Fixed dividend, withholding, fee, FX, compounding order. BM-A exact raw 0.004566048375 and normalized -0.001525039625. Local precision 28, inclusive 1e-10. Grep across every src/basismatch/*.py found float calls only in Plotly display at ui_components.py:127,173. |
| Verdicts | FAIL | R-02, R-03, R-05. Structural errors precede fixing and date checks. Unequal sets and valuation mismatches block normalization without fill or intersection. BM-F declaration_only and UI scope warning are accurate. No verified-truth claim found in code, UI, reports or README. BM-C/G suppress cross-currency raw_spread. |
| Inputs | FAIL | R-05, R-09. Schema, alignment and I/O tests reject percent, nonfinite values, returns at or below -1, negative drag, nonpositive quotes, tax outside [0,1], duplicate or reversed dates, unknown CSV columns and extra JSON fields. Both tax endpoints accepted. 20,000 rows per side pass and 20,001 fail. Probe accepted exactly 5 MiB and rejected one extra byte. Structural parse errors can raise before a report exists. |
| Privacy | FAIL | R-04, R-10. Runtime import/call grep and AST checks found no network client, external assets or logging calls. BM-G socket-block test and log capture passed. Config binds 127.0.0.1 and disables gatherUsageStats. No live browser traffic capture. R-14 distinguishes serialization from disk writes. |
| Report | FAIL | R-04, R-07, R-08. Draft 2020-12 with format checks and repeated UTF-8 JSON byte equality passed for A–G and synthetic INVALID and UNKNOWN. Direct duplicate report also validated. Schema permits incorrect evidence. B §7.3 requires waterfall units, absent in io.py:262–275 and the closed report schema. Include explicit decimal-return units in the R-07 schema fix. |
| Tests | FAIL | R-11, R-13. Independent reference imports no production functions. Hand samples and boundary tests check formulas, inclusive 1e-10 and outside values. Looser 1e-6 checks concern rounded book or display values only. INVALID and UNKNOWN have unit coverage, but omitted metadata, partial contradictions and unavailable report values escape. validate_presets checks verdicts, spreads and dates, omitting difference sets and effects. Add explicit per-preset assertions and UNKNOWN export validation with R-11. |
| UI | FAIL | R-12, R-14. AppTest confirms stale status and disabled stale exports, text DIFFERS, no BM-C curves, normalized-only BM-G curves and fixed order-dependence caption. |
| Docs | FAIL | R-15. MIT present and 44 locked dependencies represented in notices. Linux only, WINDOWS_NOT_TESTED. Release archive, DOCX parity and external publication evidence cannot be certified from this checkout. |

## Execution evidence

Linux x86_64, 4 reported CPUs, repository .venv Python 3.12.3. All commands local. No live systems or external data used.

| Command | Exit | Result |
|---|---:|---|
| python -m pip check | 0 | No broken requirements |
| python -m compileall -q src | 0 | Clean |
| python -m pytest -q | 0 | 297 passed in 7.16 s including Streamlit AppTest |
| python scripts/validate_presets.py | 0 | 7/7 passed. A/B/D/G RECONCILED, C MISMATCH_UNRESOLVED, E/F MATCH_DECLARED |
| python scripts/benchmark_runtime.py | 0 | Seed 49, three runs excluding generation. 10k per side 1.041355, 1.111033, 1.167084 s, median 1.111033 s within 3 s, peak RSS increase 33.05 MiB. 20k median 3.554297 s, increase 68.43 MiB, informational |
| python -m pytest -qs tests/oracle | 0 | 3 passed, subset of suite. Seed 20261213, 242 cases, maximum error 1.8E-26, internal closure 1E-27 |
| PYTHONPATH=src python evidence/review/reproduce.py | 0 | All probes completed. The simulated timing miss is separate from the real benchmark. |

## File checklist

Each checked path was read and matched its index digest. A check records coverage only. Findings above govern acceptance.

- [x] `.streamlit/config.toml`
- [x] `LICENSE`
- [x] `README.md`
- [x] `THIRD_PARTY_NOTICES.md`
- [x] `pyproject.toml`
- [x] `requirements.lock`
- [x] `schemas/basismatch.contract.v1.schema.json`
- [x] `schemas/basismatch.report.v1.schema.json`
- [x] `scripts/benchmark_runtime.py`
- [x] `scripts/validate_presets.py`
- [x] `src/basismatch/__init__.py`
- [x] `src/basismatch/alignment.py`
- [x] `src/basismatch/app.py`
- [x] `src/basismatch/attribution.py`
- [x] `src/basismatch/audit.py`
- [x] `src/basismatch/compounding.py`
- [x] `src/basismatch/contract_diff.py`
- [x] `src/basismatch/decimal_math.py`
- [x] `src/basismatch/dividends.py`
- [x] `src/basismatch/fees.py`
- [x] `src/basismatch/fx.py`
- [x] `src/basismatch/io.py`
- [x] `src/basismatch/models.py`
- [x] `src/basismatch/presets.py`
- [x] `src/basismatch/ui_components.py`
- [x] `src/basismatch/validation.py`
- [x] `tests/e2e/test_app_flow.py`
- [x] `tests/e2e/test_charts.py`
- [x] `tests/integration/test_e2e_flow.py`
- [x] `tests/integration/test_io.py`
- [x] `tests/integration/test_privacy.py`
- [x] `tests/oracle/__init__.py`
- [x] `tests/oracle/reference_impl.py`
- [x] `tests/oracle/test_oracle.py`
- [x] `tests/unit/test_alignment.py`
- [x] `tests/unit/test_attribution.py`
- [x] `tests/unit/test_audit_reconciled.py`
- [x] `tests/unit/test_audit_verdicts.py`
- [x] `tests/unit/test_compounding.py`
- [x] `tests/unit/test_contract_diff.py`
- [x] `tests/unit/test_decimal_math.py`
- [x] `tests/unit/test_dividends.py`
- [x] `tests/unit/test_fees.py`
- [x] `tests/unit/test_fx.py`
- [x] `tests/unit/test_presets.py`
- [x] `tests/unit/test_schema.py`
