# FIX-3 confirmation by Astra

Candidate main `5e2e0f0d76ec4ffd66e2c159b0f137672076e0f1`. Local synthetic inputs only. I used the repository virtual environment and separate git archives with each tree's own src first on PYTHONPATH. The full candidate run (`python -m pytest -q`) passed all 1,809 tests.

## R-11 · 0f696e2 · CONFIRMED CLOSED

I authored this change. I independently reran the suite and challenged its assertions. All 247 oracle tests passed. In tests/oracle/test_oracle.py lines 144–188, both result and report must publish geometric raw spread for comparable units and null raw spread for mixed currencies. Required waterfalls must contain the ordered steps, start at the independent geometric spread, end at the published normalized spread and sum to the endpoint change within 1e-10. Import grep of reference_impl.py found only decimal and math. The AST independence test passed.

Counting _cases() by arithmetic_sum declaration gave 184 of 244 cases with at least one arithmetic source (107 one, 77 both). Of these, 100 were same-currency and 84 mixed. The 106 mixed controls overall include the two EUR/USD tax boundaries. Cases 242 and 243 supply explicit arithmetic totals over three periods.

- Native d0833e8 passed its three tests. Overlaying candidate tests/oracle/*.py there gave exit 1, 165 failed and 82 passed. All 164 failing test_published_endpoints cases, including 242 and 243, failed the first-step comparison to source_spread at line 157. The seeded oracle also failed.
- Direct parent c4daf79 already contains the production fix and passed all 247 overlaid tests. On that same production tree I wrapped the test module's audit_bundle to return a model copy with an empty waterfall. The parent's seeded oracle accepted all 242 cases using the helper fallback. The new case 242 failed the required step assertion at line 154.

## R-12 · 0ba6664 · CONFIRMED CLOSED

I passed build_curve_data no normalized rows, two dates and Decimal cumulatives [0.1, 0.21] for both raw series, omitting periods. Parent 0f696e2 inferred [0.1, 0.1] twice. HEAD returned None for both period_return fields. Searching ui_components.py for additions to 1 and division found only rebasing at line 102 and slash characters in display strings. There is no cumulative division.

## R-13 · 95492a9 · CONFIRMED CLOSED

In separate Python processes I replaced benchmark(n) with a constant median and invoked main(). Parent 0ba6664 printed TARGET_MISSED at 4 seconds but exited 0. HEAD printed TARGET_MISSED and exited 1. Both printed PASS and exited 0 at 1 second. This checks exit behavior independently of VM speed.

## R-14 · 31288b3 · CONFIRMED CLOSED

AppTest selected BM-A and clicked Run audit with wrapping mocks on io.report_to_json and io.normalized_to_csv_text. Parent 95492a9 called each once immediately and app.py:111 used csv.DictReader over normalized_csv. HEAD rendered two Plotly charts with three NormalizedRow objects, zero calls each and no prepared_exports. Prepare export files called each once and produced parseable RECONCILED JSON and a four-line CSV. Selecting BM-B removed prepared_exports, marked the result stale and left counts at one each without exceptions. HEAD app.py passes run_audit_data rows to the curve builder. Grep found no CSV reader, StringIO or read_csv.

## validate_presets · d8e1900 · CONFIRMED CLOSED

Both parent 31288b3 and HEAD passed 7/7 unmodified. In separate temporary copies I changed only BM-F expected_evidence_level from declaration_only to wrong. The parent still passed 7/7 with exit 0. HEAD flagged both audit and report for BM-F, passed 6/7 and exited 1.

Direct audit_bundle runs on c4daf79 and HEAD agreed for all presets. BM-A, B, D and G were RECONCILED, BM-C was MISMATCH_UNRESOLVED and BM-E and F were MATCH_DECLARED.
