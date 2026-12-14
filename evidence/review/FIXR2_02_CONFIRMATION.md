# P049 FIX-R2-02 independent confirmation

FIX-R2-02: CONFIRMED CLOSED (after three remediation rounds, FIX-R2-02b/c/d)

Scope: GPT final-review R2 P2-R2-02 (URL path tokens and allowlisted `q=`
values could still carry credential-like strings into exports — a disclosed
residual of the closed R1 named-parameter finding), P3-R2-01 (report schema
did not constrain `raw_spread_comparable` ↔ `raw_spread_basis`), and
P3-R2-03 (contract schema did not execute the §6.6 Decimal bounds).
Confirmed on branch `fix-r2-02` (commits `c25421a`, `1a8238a`, `0a73238`,
`33ae2c4`), merged to main `00614fa`. Confirmers did not build the fix and
modified no code. Probe scripts and raw output:
`~/workspace/p049-establishment/r2-fix-evidence/` (`fix_r2_02*_confirm*`,
`fix_r2_02*_probe*`, full-suite logs).

## P3-R2-01 — report schema cross-field constraint

`cumulative` in `schemas/basismatch.report.v1.schema.json` now carries two
`allOf` if/then constraints: `raw_spread_comparable=true` ⇒
`raw_spread_basis="comparable"`, `false` ⇒ `"source_basis_diagnostic"`.
Confirmed: both contradictory combinations are rejected, both legal
combinations accepted, `check_schema` passes, generated reports stay legal.

## P3-R2-03 — contract schema Decimal bounds

`decimal_string` in `schemas/basismatch.contract.v1.schema.json` keeps the
format pattern and adds `allOf` patterns enforcing the expressible part of
§6.6: coefficient ≤80 digits (counted from the first non-zero digit) and
explicit exponent ≥ −100. The joint scale/adjusted-exponent bound is not
regular-expressible (exponent and leading-zero count couple, e.g. the
runtime-legal `0.001e103`); the schema description and DATA_CONTRACT state
that the runtime parser executes the joint bound and out-of-range input is
`INVALID`. Confirmed by a 31-case pattern↔Decimal property check (0
mismatches) plus pinned behaviour: `1e101` and `1.0e-100` pass the schema
and are rejected by the runtime; 81-digit coefficients and `1e-101` are
rejected by both; `0.001e103` is accepted by both. The report schema's
`decimal_string` is deliberately not tightened (computed values may exceed
input bounds).

## P2-R2-02 — credential-shape redaction

GPT's two reproductions now export masked:
`https://example.test/reset/FAKE_TOKEN_VALUE_123` →
`.../reset/[redacted-path]`, `.../method?q=FAKE_TOKEN_VALUE_123` →
`...?q=[redacted-path]`; `q=paris` and `/v1/users/2025-01-03` are preserved
verbatim. The fix adds a single-pass, constant-space credential-shape
predicate at the export boundary (path segments incl. `;` matrix parts,
public-parameter values, fragments, opaque-scheme paths fail-closed, bare
flags and pair names, scheme-less relative paths), with identifier
parameters (`state`, `hash`, `client_id`, `code_challenge`, …) exempt from
the shape check but still subject to every other gate — the confirmer judged
the exemption pre-existing allowlist semantics, not a new leak, and it is
disclosed in Known limitations.

Confirmation needed three remediation rounds; each round's leaks were closed
structurally, never by shape enumeration alone:

- Round 1 (`c25421a`): NOT CLOSED. Six leak classes beyond the disclosed
  residuals: single-case letter+digit tokens of 16–31 chars (incl. the
  AWS-key-ID shape `AKIAIOSFODNN7EXAMPLE` and base32 shapes), random
  lowercase+digit 20–31 non-hex, path segments with 4×+ percent-encoding
  (contradicting the contract's fail-closed promise), one out-of-set
  character (`~`, `!`) disabling the shape check, >4 dot separators, and
  pure-digit 20-digit / full-width path forms.
- Round 2 (`1a8238a`, 02b): NOT CLOSED (narrow). Fragmented single-case
  letter stacks (license-key shape) leaked whenever any short segment
  carried a vowel: `QZA-KMW-JVB-NDF-GTY`, `QZAK-MEJV-BNDF-GTYA` — the
  stack's word-bearing test needed only one ≥3-letter vowel segment.
- Round 3 (`0a73238`, 02c): NOT CLOSED (narrow). Two bearing-rule holes:
  digit-bearing was too broad (any ≤4-digit segment bore, so license groups
  `AB12-CD34-EF56-GH78` and serials `1234-5678-ABCD-EFGH` were kept), and
  the dotted bearing-share check only ran when every piece was a short pure
  letter (`QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html` and
  `QZA.KMW.JVB.NDF.2024.GTYA` leaked while hyphen twins masked).
- Round 4 (`33ae2c4`, 02d): **CONFIRMED CLOSED**. Digit-bearing narrowed to
  true years (1900–2099) and word+year / identifier shapes (`rfc9110`,
  `sha256`, `x86` bear; `AB12`, `QZ99`, `1234`, `5678` do not); the dotted
  bearing-share check generalized to all dotted stacks; acronym-stack tech
  coverage tightened to ≥1/2. Bearing now requires a genuinely wordlike
  segment (tech piece, year shape, or a ≥5-letter wordlike run) and bearing
  weight ≥1/3 of the stack. The consonant-cluster bound tightened 10→6
  (`strengths`/`rhythm` still wordlike; cluster-8 vowel tokens mask).

Final confirmation: both round-3 holes closed in path and `q=` positions;
year edges (1899/2100/20245 do not bear, 1900/2099 do), bearing share exactly
1/3 kept / below masked, acronym tech coverage exactly 1/2 kept / below
masked; benign retention 19/22 with all over-masks display-only (verdict,
cumulative and reconciliation identical under masked URLs); prior rounds'
classes re-checked without regression; Known limitations / DATA_CONTRACT
match behaviour item-for-item (10/10); full suite personally re-run: 6,133
passed on the branch; performance linear (1,000→2,000 references
1.42 s→2.88 s); no pin flipped from mask to keep.

## Residuals (disclosed, for the reviewer to weigh)

Redaction remains a shape heuristic, not a general secret scanner. Disclosed
residuals in `docs/KNOWN_LIMITATIONS.md` include: short tokens and
below-threshold shapes (e.g. lowercase <20 chars, incl. the 19-char
four-group serial `ab12-cd34-ef56-gh78`), word-shaped tokens (vowel-carrying
letter runs with consonant clusters <6), bearing-share-satisfying stacks
(two-word / two-year / identifier-shape envelopes, named in the contract),
exempt identifier-parameter values, title-case stacks below the mixed-case
threshold, and the R1 residuals (non-NFKC homoglyphs, credentials split
across fields). Over-masking is display-only: it never changes a verdict.
