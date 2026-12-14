# P049 BasisMatch — GPT Final Review R3 record

- Verdict: **FINAL_VERDICT: FAIL** (round 3 of max 5)
- Counts: P0=0, P1=1, P2=1, P3=0
- Retrieved: 2026-12-14 ~13:41 GMT (browser task ran 13:23–13:41 GMT, GPT reply 14m52s)
- Conversation: c/6b0c1e88-9b54-83eb-9dfc-d18f39186da4, GPT-6.2 Extra High verified on screen
- Release reviewed: SOURCE.zip SHA-256 554f3d1321962edb1935a701997bc0671fc68e94184540eeea8d34db4fc5d3a1 (1,758,207 B, 203 files)

## GPT verified independently
- SOURCE.zip SHA matched; MANIFEST 203/203; Review Index 75; non-empty review files 67/67 exact; 8 expected empty files; 22 review packs read.
- Four formal spec files: Drive vs R3 zip byte-identical (P2-R2-01 resolved).
- Clean-copy record bound to SHA: Python 3.12.3, 6,242 passed, oracle 247, BM-A..G 7/7, pip check clean.
- Independent reruns: Decimal/URL/schema 814/814; Unit+Oracle 646/646; I/O+Privacy 1,907/1,907.
- Benchmark 10k median 2.638325 s PASS. Six UI screenshots read and visually checked.
- GPT's own broader integration attempt timed out at ~57% (180 s, container lacks Streamlit) — not counted as pass; full-suite basis is the SHA-bound clean-copy log.

## R2 findings: all CLOSED
P1-R2-01 original Decimal reproduction CLOSED; P2-R2-01 CLOSED; P2-R2-02 original reproductions CLOSED; P3-R2-01/02/03 CLOSED. R1 findings remain CLOSED. D-1..D-4 accepted; D-5 conditionally accepted (both R1 conditions met; residual envelope accepted as bounded local research tool, not a general secret scanner).

## Blocker — P1-R3-01 (new)
Four core helper interfaces do not fully execute §5.4 date/sequence structural validation:
- `normalize_series` (audit.py:124–135): revalidates models then normalizes; missing date uniqueness, strict increase, single series_id.
- `normalize_pair` (audit.py:138–155): does not call validate_bundle_structure.
- `pair_normalized` (decimal_math.py:214–250): checks row types, finiteness, paired-date equality; not uniqueness/increase.
- `build_waterfall` (attribution.py:46–59): does not check equal date sets or non-empty sequences.
Correct tools exist (validation.py:86–103, models.py:515–528 ordinal checks) but are not called by all public entry points.

GPT reproductions:
- A reversed dates: normalize_series returns reversed output silently; pair_normalized returns reversed pairing.
- B duplicate dates: audit_bundle INVALID (correct); normalize_series/pair_normalized/normalize_pair accept.
- C differing date sets: build_waterfall returns five-step waterfall instead of rejecting.
- D empty sequences: normalize_series([]) → []; normalize_pair → []; build_waterfall → five zero-effect steps; audit_bundle INVALID.
- E mixed series_id: normalize_series accepts six mixed rows as one series.

Required fix (P049-FIX-R3-01):
- normalize_series: reject empty, over row limit, duplicate/reversed dates, mixed series_id.
- pair_normalized: both sides unique, strictly increasing, item-wise equal dates.
- normalize_pair: full bundle structure validation before normalizing.
- build_waterfall: both non-empty, valid strictly increasing dates, identical date sets, correct strategy/benchmark identity.
- Fail-before regression tests for all new failure paths (reversed, duplicate, empty, differing date sets, mixed series_id).
- BM-A..G numeric and waterfall results unchanged.
- Each of the four public entries needs its own clear input contract; fixing only audit_bundle is insufficient.

## Non-blocking — P2-R3-01
URL redaction disclosed residuals remain (short token q=abc123, state= value, cross-path split credential retained). GPT: not a failure of the R2 fix, no further shape enumeration required, must not be marketed as a general Secret Scanner; acceptable given local-only, no telemetry, user-triggered export, residuals documented in KNOWN_LIMITATIONS.md.

## Required next actions (GPT)
1. Dispatch P049-FIX-R3-01. 2. Fix the four interfaces. 3. Add fail-before tests. 4. Re-freeze SOURCE.zip/MANIFEST/REVIEW_INDEX/review packs. 5. Full clean-copy test, submit R4 in the same conversation.

## Notes
- GPT closing instruction: do not invest more in redaction heuristics, do not rebuild the Decimal core; concentrate on P1-R3-01; do not fix only normalize_pair while omitting pair_normalized and build_waterfall. Lesson: object re-validation ≠ business structure validation.
- Windows NOT_TESTED; no independent third-party security audit.
- GitHub public upload remains gated on PASS + Sam present to approve. R4 is round 4 of 5.
