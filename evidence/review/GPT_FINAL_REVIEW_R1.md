# P049 BasisMatch — GPT Final Review R1 Record

- Date: 2026-12-13 (sent 20:48 GMT, reply received ~21:08 GMT; GPT-6.2 Extra High verified on screen; cloud browser factory-reviews profile; establishment conversation c/6b0c1e88-9b54-83eb-9dfc-d18f39186da4)
- Freeze reviewed: SOURCE.zip SHA-256 0ce7c28bee87fa531997395f7ba24f933eb4f233e72608cf090030f5b0d281c4 (1,138,196 B, 149 files, MANIFEST 149/149 — GPT independently verified identity from Drive)

## Verdict

FINAL_VERDICT: FAIL — P0=0, P1=1, P2=4, P3=4. Round 1 of max 5 in this conversation.

## Findings

- **P1-R1-01 (blocker): Decimal extreme exponent → unbounded memory amplification.** Input parsing accepts arbitrary finite scientific notation (e.g. `1e-1000000`) with no exponent/scale bound; `exact_difference()` sets `context.prec = max(context.prec, most_place - least_place + 2)`, so precision grows with exponent span. GPT reproduced with frozen `run_audit_data()`: ~13-char input → INVALID verdict but max_abs_error of 1,000,002 chars, peak RSS 99,220 KB, 1.17 s. Larger spans amplify further (not tested to OOM). Fix required: bounded Decimal input (exponent/precision/scale limits) or bounded tolerance comparison; `quantize_for_report()` must not expand extreme exponent differences into million-digit fixed strings; fail-before regression test; memory must not grow linearly with exponent span; sync DATA_CONTRACT.md, project book, schema.
- **P2-R1-01: ISO 4217 membership not checked.** Only `^[A-Z]{3}$`; `AAA` passes and yields MATCH_DECLARED. Fix: local static ISO 4217 table, or amend spec/schema to claim format-only validation.
- **P2-R1-02: Raw spread published under differing return definitions.** Same source currency is treated as sufficient; BM-A raw +0.4566pp vs normalized −0.1525pp shown without a non-comparability label (project book §7.3). Fix: label as source-basis diagnostic / non-comparable baseline.
- **P2-R1-03: URL query credentials leak into exported report.** Path-type query values masked, but sensitive parameter names (access_token etc.) retained verbatim. Fix: redact credential-named parameters (token, access_token, api_key, password, secret, signature, authorization, …), keep ordinary public parameters.
- **P2-R1-04: Clean-copy evidence not bound to final freeze.** Transcript says 148/148, freeze is 149/149, transcript lacks the tested SOURCE.zip SHA-256; release notes cite git HEAD without bundle/remote link. Fix: re-run clean-copy on the final freeze; one log recording SOURCE.zip SHA-256 + MANIFEST 149/149 + 2143 tests.
- **P3-R1-01..04 (non-blocking):** REVIEW_INDEX "complete repository" wording vs 57 indexed paths (49 non-empty, 8 empty) + R5 48-file count; `normalize_series()` returns NormalizedSeriesRow vs spec NormalizedRow (accept design, amend interface contract); fx_fixing diff shown when both sides are base currency (align diff matrix with verdict relevance rules); brief says five screenshots / BM-F pending (zip has six, README lists BM-F) and benchmark_quiet.txt actually recorded high load (state quiet-window result honestly).

## Design divergences adjudicated

- D-1 (benchmark miss → nonzero exit): accepted. D-2 (serialize only on user download click): accepted. D-3 (value-free warning templates): accepted. D-4 (empty optional label → null): accepted.
- D-5: mostly accepted (BM-E arithmetic cumulative as diagnostic; base_currency at contract root; severity low/medium/high; gross_dividend_yield any finite signed value; geometric waterfall endpoints; blank required metadata → UNKNOWN; per-series normalization then pairing; scheme-less path/userinfo/path-query redaction). Conditionally accepted: raw spread must be marked non-comparable diagnostic; ordinary URL parameters may stay but credential parameters must not.

## What passed independently

Freeze identity (SHA/size/149/MANIFEST 149/149/unzip -t), REVIEW_INDEX↔pack consistency 57/57, SPEC 1.0.0, PR/TR/NTR formulas, FX direction, fee drag, Decimal ordinary precision/tolerance, waterfall closure on ordinary samples, five verdict states, BM-A..G 7/7, oracle 247, runnable subset 2113/2113, full-suite log 2143 passed, 10k benchmark median 1.086471 s, no telemetry, MIT + 44 locked dependencies. WINDOWS_NOT_TESTED retained as known limitation, not a blocker. GPT noted its environment lacked Python 3.12/Streamlit, so the full 2143 run rests on the shipped log + screenshots.

## Required next actions (GPT's R2 list)

FIX-R1-01 bounded Decimal precision; FIX-R1-02 ISO 4217; FIX-R1-03 raw-spread semantics; FIX-R1-04 credential-parameter redaction; FIX-R1-05 freeze-evidence rebinding; FIX-R1-06 docs/evidence sync. Each fix: fresh model session, builder ≠ independent reviewer where possible, fail-before regression test, accept before merge. Regenerate SOURCE.zip/MANIFEST/REVIEW_INDEX/REVIEW_PACK; do not overwrite R1 evidence; provide git/source identity evidence. Submit R2 in the same conversation with the new freeze.
