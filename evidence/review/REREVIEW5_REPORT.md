# Astra · Round 5 review

Reviewed main `8f72e17d6863bbc6e62797eda4568c32e9dccf55` on p049-rereview5 against frozen SPEC 1.0.0. The probe verified the SHA-256 and packed body of each of the 48 indexed files across packs 01–08. Manual inspection focused on the cited requirements and corresponding implementation and tests.

**Observed counts meet the numerical gate. Independent sign-off remains incomplete.** Anchored P0 0, P1 0, P2 0. New divergence candidates 0. Classes 4–6 rely partly on existing regressions. No independent adversarial security assessment was performed.

## Anchored findings

| ID | Severity | Frozen section and violated requirement | Runnable reproduction |
|---|---|---|---|
| None observed | — | — | — |

## Divergence candidates

| ID | Stricter expectation | Evidence |
|---|---|---|
| None new | — | — |

Existing D-1 through D-5 in ../00_control/FINDING_ANCHORS.md are excluded.

## Addendum coverage

| Class | Checked and method | Result |
|---|---|---|
| 1 Wire format | Book §5.3, Plan §4.2/T009. Existing schema and I/O tests for duplicate members, aliases and decimal text. | Passed |
| 2 Required fields | Book §5.3 and Plan §4.2. Removed each member in turn from BM-E, including target.compounding, and compared parser acceptance to schema. | Passed |
| 3 Schema agreement | Recursed through contract properties and references, testing omissions, empty and blank strings, nulls and enum values. Validated seven produced reports against the output schema under Book §7.3. | Contract 47 accepted and 108 rejected in agreement. Report is output only. No reverse report parser tested. |
| 4 Diagnostics | Book §13 and Plan §6.5. Existing parser, bundle, audit, warning, exception chain, logging and UI tests. | Regressions passed. Independent coverage of every handler and warning path remains unverified. |
| 5 Verdict | Plan §4.4 and Book §6.6. Preset verdicts, existing intake and priority regressions, independent BM-B reconstruction boundary. | Equal to 1e-10 reconciled, 1e-10 + 1e-30 invalid. No independent adversarial intake sweep. |
| 6 Redaction | Book §§7.3, 13. Existing test_io URL component, userinfo, query, fragment and composite text regressions. | Passed within existing cases. No independent bypass testing. |

## Core evidence

- Book §§6.1–6.6 and 10.2. Independent products at 80 digits and exact Decimal comparisons to fixture anchors passed. BM-A spread changed from 0.004566048375 to -0.001525039625. BM-E arithmetic sum was 0.019. BM-G used price plus 0.003 × 0.75 minus fees, with the strategy FX product reduced to 110/108.
- For A, B, D and G, checked each published step against the running sum and the final published spread within 1e-10. G suppresses cross-currency raw comparison, so the probe independently derived its attribution baseline from local returns. C, E and F had no steps. C remained unresolved with missing FX.
- Book §§7.3 and 8.1. Checked report structure, app target summary, evidence, chart labels, fixed order note and declaration disclaimer in app.py and ui_components.py alongside UI tests. MATCH_DECLARED explicitly disclaims upstream verification.
- Plan §6.5. Existing BM-G socket-block, telemetry and logging tests passed. Oracle reference_impl.py imports only decimal and math. Standalone oracle results overlap the full suite.
- Book §11.3 and Plan §6.5. Python 3.12.3, Linux, four reported CPUs, seed 49. Timer covers audit_bundle, normalize_pair and build_report on prebuilt bundles. It excludes generation, file intake, export encoding and UI. The script checks verdict, row count, step order and normalized spread after timing.

| Rows per series | Seconds over three runs | Median seconds | Peak RSS increase |
|---|---|---|---|
| 10,000 | 1.101625, 1.287950, 0.971401 | 1.101625, passes ≤3 | 34.58 MiB |
| 20,000 | 2.443985, 2.238045, 2.216599 | 2.238045, informational | 66.48 MiB |

## Reproduce locally from repository root

All commands exited zero. Full suite 2,143 passed, oracle 247 passed, presets 7/7.

```bash
export PYTHONPATH=src
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/oracle -q
.venv/bin/python scripts/validate_presets.py
.venv/bin/python scripts/benchmark_runtime.py
.venv/bin/python evidence/review/rereview5_probes.py
```
