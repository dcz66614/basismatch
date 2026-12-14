# P049 T013 · Astra · Final re-review round 2

**FAIL · P0 = 2 · P1 = 4 · P2 = 0.** Candidate `main` at `404ef72929d0d243098f7b3dc5881cf552c12daa`. Frozen SPEC 1.0.0. All six findings remain open. T013 requires closure and independent confirmation before acceptance. No implementation changes.

## Reproduction and findings

From the repository root run `.venv/bin/python evidence/review/rereview2_probes.py`. Each RR2 line corresponds to a row below. Exit 0 confirms the candidate observations, including the defects. The assertions deliberately pin current behavior. Use the expected outcomes below for fix acceptance. All examples use synthetic BM-F and reserved .invalid strings without fetching URLs.

| Severity | ID and location | Runnable case in findings() and observed impact | Required outcome |
|---|---|---|---|
| P0 | RR2-01 · io.py 237–291 · Book §§7.3, 13 | Set strategy source_name to a web URL with `?file=/home/SYNTHETIC/ledger.csv`, or two comma-separated web references with dummy userinfo on the second. Both survive JSON export verbatim. The first parsed authority determines preservation of the whole whitespace token. | Mask local file values and every embedded authority's userinfo. Redact ambiguous composite tokens conservatively. Exercise success and failure echoes and differences. |
| P0 | RR2-02 · models.py 291–295 · Plan §4.4 | Repeat strategy currency as EUR then USD. The result is MATCH_DECLARED with the same digest as clean USD. Reverse the order and get UNKNOWN. Last-value selection discards a conflicting key declaration before validation. | Reject duplicate object members at decode time as structural INVALID with a value-free diagnostic. Neither order can justify a match. |
| P1 | RR2-03 · models.py 128–132, 298–323 · Plan §§4.2, T009 | Rename top-level schema to schema_version. The frozen contract validator rejects it yet intake emits MATCH_DECLARED. Internal field-name population bypasses the wire alias. | Require the literal schema member on the wire and reject the extra name as INVALID. |
| P1 | RR2-04 · models.py 104–109 and contract schema target.required · Plan §4.2 | Delete target.compounding. Both schema and intake accept it and report MATCH_DECLARED with geometric supplied. | Require the declaration on the wire. Geometric is the sole allowed computation, so impact is limited to completeness and provenance. I applied the plan's explicit minimum fields over the generated schema default. |
| P1 | RR2-05 · models.py 80–84 and contract schema series_contract.label · Plan T009 | Set optional strategy label to an empty string. Draft 2020-12 accepts the contract. Intake returns INVALID for a display-only field. | Align optional label validation with the published string-or-null schema. An empty display label should leave the clean verdict unchanged. |
| P1 | RR2-06 · models.py 287–288, 323 · Book §13, Plan §6.5 | Pass a synthetic malformed base currency to parse_contract_json. The direct exception includes the supplied marker in input_value. The audit wrapper suppresses it. No runtime log emission observed. | Return only known field locations and issue types from the direct parser too. Suppress the original exception chain and test both public entry points. |

RR2-01 groups two cases under one URL preservation decision. RR2-06 is bounded to direct diagnostics. RR2-03 through 05 concern contract acceptance with no observed change to computed returns. These are fresh observations on this SHA. Earlier confirmation results are historical.

## Execution evidence

Python 3.12.3, local virtual environment, repository root, PYTHONPATH=src. All checks below completed successfully. Subsets overlap the full suite.

| Command | Result |
|---|---|
| python -m pytest -q | 1,809 passed in 17.26 s |
| python scripts/validate_presets.py | BM-A through BM-G, 7/7 |
| python -m pytest tests/oracle -q | 247 passed in 1.52 s |
| python scripts/benchmark_runtime.py | Exit 0, seed 49, three repetitions per size. 10k per series median 1.020106 s against 3 s. 20k median 2.349471 s informational. Input generation excluded. |
| python -m pytest -q tests/unit/test_benchmark_runtime.py tests/integration/test_privacy.py tests/e2e | 31 passed in 7.30 s. Includes simulated 4 s exit 1 and 3 s exit 0, socket blocking, log capture and UI tests. |
| python evidence/review/rereview2_probes.py | Exit 0. Seven packs, 48 indexed hashes and file bodies checked. Controls passed and six observations reproduced with socket construction blocked during audits. |

## Scope conclusions

- Book §6. Price excludes dividends, gross adds yield and net adds yield times one minus withholding. Fees subtract beginning-NAV drag before FX conversion by end/start. Geometric products determine endpoints. Arithmetic sums are diagnostic. The reference implementation imports Decimal and math independently. Oracle tests compare published result and report endpoints and require applicable steps. Mixed currencies retain a source attribution baseline while published raw spread is null.
- BM-A exact strategy, raw benchmark and normalized benchmark cumulatives were 0.024060048375, 0.019494 and 0.025585088. Spreads 0.004566048375 and −0.001525039625 reproduce +0.45660484 and −0.15250396 percentage points at eight places. First divergence was 2025-01-03.
- Independent controls checked report schema, byte-identical JSON repeats, key-order digest stability, decimal_return units, endpoint equality and effect closure within 1e-10. BM-G missing tax, fee, FX or unequal dates withheld normalization. Missing currency produced UNKNOWN, explicit null and simultaneous bad FX plus missing currency produced INVALID. Noncomparable controls had null cumulatives.
- Book §8.1. The match caption disclaims upstream verification. Stale state disables export and preparation is explicit. Charts use core cumulative and spread functions with display rebasing. Loopback binding and disabled usage statistics are configured. No external service used. Socket and logging checks cover exercised local code paths. UI evidence comes from automated tests and source inspection, without a separate manual browser session.
- The benchmark times audit, normalization and report construction. The larger run is informational and the smaller median controls status. The measured result applies to this environment.

## File checklist

The following pack inventory records file-level coverage. The probe verifies each indexed source hash and packed body. Example inputs and stored expectations were also exercised by the preset validator.

### REVIEW_PACK_01.md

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

### REVIEW_PACK_02.md

- [x] `src/basismatch/contract_diff.py`
- [x] `src/basismatch/decimal_math.py`
- [x] `src/basismatch/dividends.py`
- [x] `src/basismatch/fees.py`
- [x] `src/basismatch/fx.py`
- [x] `src/basismatch/io.py`

### REVIEW_PACK_03.md

- [x] `src/basismatch/models.py`
- [x] `src/basismatch/presets.py`
- [x] `src/basismatch/ui_components.py`
- [x] `src/basismatch/validation.py`
- [x] `tests/e2e/test_app_flow.py`
- [x] `tests/e2e/test_charts.py`

### REVIEW_PACK_04.md

- [x] `tests/integration/test_e2e_flow.py`
- [x] `tests/integration/test_io.py`
- [x] `tests/integration/test_privacy.py`
- [x] `tests/oracle/__init__.py`
- [x] `tests/oracle/reference_impl.py`

### REVIEW_PACK_05.md

- [x] `tests/oracle/test_oracle.py`
- [x] `tests/unit/test_alignment.py`
- [x] `tests/unit/test_attribution.py`
- [x] `tests/unit/test_audit_reconciled.py`
- [x] `tests/unit/test_audit_verdicts.py`
- [x] `tests/unit/test_benchmark_runtime.py`
- [x] `tests/unit/test_compounding.py`
- [x] `tests/unit/test_contract_diff.py`

### REVIEW_PACK_06.md

- [x] `tests/unit/test_decimal_math.py`
- [x] `tests/unit/test_dividends.py`
- [x] `tests/unit/test_fees.py`
- [x] `tests/unit/test_fx.py`
- [x] `tests/unit/test_presets.py`
- [x] `tests/unit/test_schema.py`

### REVIEW_PACK_07.md

- [x] `tests/unit/test_validate_presets.py`
