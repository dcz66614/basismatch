# P049 BasisMatch · Astra · Round 3

**Hold for two P1 findings. P0 0 · P1 2 · P2 0.** Candidate main and initial review branch HEAD were both `29496a5354c83c3f98395110b65d6a1e82baae9e`. Counts cover the checks below. No independent adversarial vulnerability discovery was performed. This is a local functional review with existing privacy regression coverage, not a security clearance.

I used the frozen book and plan, the six classes in ../00_control/GATE_ADDENDUM.md and the indexed candidate. The probe reads all eight packs and checks all 48 indexed files against their SHA-256 and packed contents. I inspected implementation and tests by topic. Prior closures are historical and excluded from these counts.

## Reproduce

Run at the repository root with the supplied environment, including jsonschema. The probe prints the discrepancies and pins selected current observations, so a successful exit does not clear the gate.

```sh
export PYTHONPATH=src
.venv/bin/python evidence/review/rereview3_probes.py
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/oracle -q
.venv/bin/python scripts/validate_presets.py
.venv/bin/python scripts/benchmark_runtime.py
```

## RR3-01 · P1 · Contract schema accepts metadata the parser rejects

Run the probe and inspect the contract gaps list. In BM-A change only strategy.methodology_url from null to the empty string. Draft 2020-12 accepts it. parse_contract_json rejects it and run_audit returns INVALID. The same occurs for either side's fx_fixing and methodology_url with empty or single-space text, and calendar_id, source_name and valuation_cutoff with a single space. These are 14 cases across the two sides. The optional label passes.

The contract schema's series_contract allows nullable strings on the two optional fields and requires only length one on the other three. models.py lines 65 and 82–96 require a non-whitespace character throughout. This blocks otherwise usable inputs, including a blank optional URL. Align the published constraints with the parser under the frozen declaration rules. Preserve the missing-metadata distinction and test both sides of the schema comparison.

## RR3-02 · P1 · Audit warnings contain values

Run the probe and inspect the 0.011500000101, missing fixing and UI lines. Change BM-A's first strategy period_return from 0.0115 to 0.011500000101. INVALID is correct. The warning repeats 2025-01-03 and 1.01E-10 in the audit result, build_report, run_audit report and Streamlit evidence view. Changing only the strategy currency to EUR with null fixing instead yields UNKNOWN and repeats EUR in the warning.

dividends.py ReconstructionError interpolates the date and error, audit.py copies the exception text, and validation.py validate_bundle_structure interpolates the currency. The warning renderer and report sanitizer retain these values. Gate class 4 requires field locations and issue types only. Keep date and magnitude in the structured evidence fields required by book §7.3. Use a fixed warning naming the relevant field or check. Impact observed was bounded to diagnostic text within local results. No external transmission or raw-row logging was observed.

## Addendum coverage

| Class | Method and result |
|---|---|
| 1 Wire format | Checked duplicate members at root, target, series and both side objects, literal schema alias, extra fields, decimal text before conversion, enum and currency case, CSV whitespace, JSON surrounding whitespace, BOM and invalid UTF-8 represented by surrogateescape. Inspected strict CSV headers, dates and cell counts. Expected rejections and JSON whitespace acceptance passed. |
| 2 Completeness | Removed each required object and declaration separately, including all three target properties, both sides' six fields and each of the three CSV columns. No omission produced a comparable verdict. Label, methodology URL and reported cumulative fields are optional under plan §4.2. Non-base currency without fixing produced UNKNOWN. |
| 3 Schema alignment | Generated individual mutations from both schemas including enum choices, constants, null, empty, whitespace, Unicode and length edges. Contract had 121 valid and 215 invalid trials, 14 schema-only acceptances and zero parser-only acceptances. See RR3-01. Report had 219 valid and 485 invalid mutation trials. The report is output-only with no intake verdict to compare. Validated actual outputs for all contract mutations and seven presets against the report schema with format checks. No output violations. The mutation counts include repeated values and are not exhaustive. |
| 4 Diagnostics | Walked both cause and context recursively for parser and load_bundle failures with synthetic markers. No marker observed. Checked run_audit, build_report and Streamlit upload and audit handlers using a reconstruction contradiction. RR3-02 fails the warning requirement. UI and report returned normally and had no propagated exception chain in that case. |
| 5 Verdict priority | Checked sorted JSON keys, swapping intact series blocks, duplicate members, duplicate row plus absent metadata, missing versus malformed currency, and reconstruction deltas 9.9e-11, 1e-10 and 1.01e-10. First two reconciled, last was INVALID. Duplicate row took priority over UNKNOWN. Per-series dates must remain strictly increasing. Existing suite covers partial evidence and conflicting rows. No incorrect verdict observed in these checks. |
| 6 Redaction | Ran the supplied W1–W4 and URL regressions in tests/integration/test_io.py, including later authorities, query and fragment paths, composites, nested URLs, report contracts, differences, warnings, required_evidence and normalized CSV. Streamlit metadata and evidence tests in tests/e2e/test_app_flow.py passed. Reviewed report and UI sanitization calls. This result is limited to the existing redaction matrix. Value-free warnings are assessed separately above. |

## Core and execution evidence

- Full suite passed 1,851 tests in 18.62 s. Separate oracle run passed 247 in 2.16 s. The oracle reference imports Decimal, localcontext and math.prod independently of production arithmetic. Preset validator passed 7/7.
- Reviewed book §6 against dividend inclusion, net withholding, beginning-NAV fee subtraction, end/start FX applied to growth, geometric accumulation and diagnostic arithmetic sums. Reviewed plan §4.4 priority, exact alignment and required evidence. No inferred basis from labels or implicit missing components observed.
- BM-A through G returned RECONCILED, RECONCILED, MISMATCH_UNRESOLVED, RECONCILED, MATCH_DECLARED, MATCH_DECLARED and RECONCILED respectively. BM-A raw 0.004566048375 and normalized -0.001525039625 give exactly +0.45660484 and -0.15250396 pp at §10.3 precision. First divergence was 2025-01-03. The report stores decimal returns and the probe converts to pp for comparison.
- For A, B, D and G checked five-stage waterfall closure within 1e-10 and agreement with published normalized endpoints. A, B and D also matched published raw endpoints. G has different currencies and publishes null raw spread. Closure there uses the first step's source baseline, so a separate raw-endpoint check is unavailable.
- Checked §7.3 report fields and §8.1 UI scope language. MATCH_DECLARED explicitly disclaims upstream verification. Privacy suite includes BM-G with sockets blocked, source import checks, telemetry configuration and logging checks. No live network, trading or market data used.
- Python 3.12.3, Linux, four reported CPUs, seed 49. Three 10,000-row-per-series timings were 1.423566, 1.592142 and 1.494709 s. Median 1.494709 s passes 3 s. Informational 20,000-row median 2.427238 s. Timer covers audit_bundle, normalize_pair and build_report on a prepared bundle. It excludes generation, wire parsing, final export serialization and UI. The script checks reconciliation, row count and waterfall after timing. RSS figures are high-water increases.
