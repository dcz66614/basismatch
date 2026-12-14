# FIX-R1-02 Independent Confirmation (GPT R1 P2: ISO 4217 membership not checked)

- Confirmer: independent subagent (did not build the fix). No code modified.
- Repo HEAD: `c1d3446`; fix commit `053e31d` (merge `ff218eb`).
- Date: 2026-12-13.
- Probe script + raw output: `~/workspace/p049-establishment/r1-fix-evidence/confirm02_probe.py`, `confirm02_probes.txt`.
- Astra review (WorkBuddy `gpt-6.2-astra`): `~/workspace/p049-establishment/r1-fix-evidence/confirm02_astra.txt`.

## Verdict

**FIX-R1-02: NOT CLOSED**

The enforcement mechanism is sound and every assigned behavioural probe passes.
The fix is not closed because the allowlist *contents* do not match the fix's
own documented claim — "180 current ISO 4217 alphabetic codes from Table A.1",
"amendments through 2025", "Historic and withdrawn codes from Table A.3 …
are excluded" (`src/basismatch/currencies.py` docstring). Three codes are
wrong against the SIX maintenance-agency lists, verified against the
amendment documents (not just Astra's assertion):

| Code | Fix behaviour (executed) | Actual ISO 4217 status | Source |
|---|---|---|---|
| `ANG` | in set → `MATCH_DECLARED` | Moved to List Three (historic) effective 2025-03-31; replaced by `XCG` | SIX Amendment 176 |
| `BGN` | in set → `MATCH_DECLARED` | Moved to List Three effective 2026-01-01 (Bulgaria euro adoption); amendment published 2025-09-22, i.e. before this Dec-2026 commit | SIX Amendment 180 |
| `XAD` | not in set → `INVALID` | Current List One code (Arab Accounting Dinar, numeric 396, Arab Monetary Fund), added by Amendment 179 (2025) | SIX Amendment 179; SIX-based List One references as of 2026-01-01 |

So an all-`ANG` or all-`BGN` bundle — denominations ISO no longer lists as
current — still yields `MATCH_DECLARED`, and a legitimate `XAD` contract is
rejected. The original `AAA` false match is fixed; the broader "current
Table A.1 membership" claim the fix makes is not yet true. A GPT R2 reviewer
checking the set against the real ISO list can re-raise this P2.

### Remediation (small, mechanical)

1. Remove `ANG` and `BGN`; add `XAD` (net count 180 → 179) in
   `currencies.py`, both schema enums, and the docstring/docs count claims.
2. Pin a dated SIX List One artifact (e.g. List One published 2026-09-17)
   in the repo and add a test asserting **exact set equality against that
   independent reference**, not only equality among the three in-repo copies
   (runtime set + two schemas), which is all the current tests prove.
3. Keep the existing `AAA` regressions.

## Probe results (62 checks: 61 pass, 1 explained below)

| # | Probe | Result |
|---|---|---|
| 1a | `AAA` series currency, end-to-end via `run_audit_data` | `INVALID` ✅ |
| 1b | `ZZZ` base_currency only | `INVALID` ✅ |
| 1c | Single-series `AAA` (benchmark only, with FX fixing) | `INVALID` ✅ |
| 1d | Lowercase `usd` everywhere | `INVALID` ✅ |
| 1e | `USD EUR JPY GBP CHF CNY XAU XXX SLE ZWG` on matching bundle | all `MATCH_DECLARED` ✅ (10/10) |
| 2 | Historic `SLL HRK ZWL TRL` end-to-end + model level | all `INVALID` / rejected ✅ |
| 2 | Near-miss `US`, `USDD`, `U1D`, `" USD"`, `"USD "` | all `INVALID` ✅ |
| 3 | Contract schema rejects `AAA`, accepts `USD` (jsonschema) | ✅ |
| 3 | Both schemas' `$defs.currency.enum == sorted(ISO_4217_CODES)` | ✅ both |
| 3 | Enum count == 180; contains `SLE VED ZWG XCG XAU XXX`; excludes `SLL HRK` | ✅ (count is internally consistent; see verdict re external accuracy) |
| 4 | Assign `currency="AAA"` on valid `SeriesContract` / `AuditTarget` / `ContractFile` / nested series | `ValidationError` ✅; assign `"EUR"` OK ✅ |
| 5 | `AAA` failure report validates vs report schema; strategy currency and target base_currency are `null`; report JSON contains no `"AAA"` | ✅ |
| 6 | Full suite `.venv/bin/python -m pytest -q` | **2292 passed** ✅ |
| extra | `ANG` / `BGN` end-to-end | `MATCH_DECLARED` ❌ (historic codes accepted — see verdict) |
| extra | `XAD` end-to-end | `INVALID` ❌ (current code rejected — see verdict) |
| extra | Bypass attempts: `USD\n`, `USD\r`, full-width `ＵＳＤ`, `USＤ`, `US\0D`, `UsD`, `BTC`, `XBT`, 30+ historic euro-era codes (`DEM FRF ITL …`) | all `INVALID` ✅ |
| extra | Non-string model inputs `123`, `None`, `["USD"]`, `840` | rejected ✅ (`b"USD"` coerced to `"USD"` by Pydantic on the direct Python API; JSON intake cannot carry bytes — non-issue) |
| extra | Empty-string currency | `UNKNOWN` (missing-metadata path), not a false match ✅ |

The one "fail" in the 62-check run: `str(ValidationError)` includes
Pydantic's default `input_value='AAA'` rendering. The custom validator
message itself is value-free ("Currency code is not a current ISO 4217
code"), and — the boundary that matters — the failure **report** nulls the
invalid currency and contains no echoed `AAA` (probe 5). If CLI/log output
must also be value-free, sanitize raw exceptions at that boundary; this does
not undermine the membership fix.

## Astra independent review (summary)

Astra (`gpt-6.2-astra`, full text in `confirm02_astra.txt`) reached the same
verdict: **NOT CLOSED** against the documented "current Table A.1"
requirement, while confirming the original all-`AAA` false match is fixed.
Points adopted here after independent verification against SIX amendments
176/179/180: the `XAD` omission and `ANG`/`BGN` retention above; internal
schema/runtime agreement proves consistency, not agreement with the SIX list.

Scope judgment (Astra, concurred): including fund codes, precious metals and
units of account is reasonable for a return-contract auditor — they can be
genuine denominations; excluding historic A.3 is defensible for a
current-contract auditor if documented (historical-return support would need
a dated code list). `XXX` ("no currency") and `XTS` (testing) belong in an
ISO-membership table, with a membership-vs-suitability caveat: an all-`XXX`
production contract does not establish a common monetary denomination merely
because declarations agree — worth a documentation note, not a blocker.

Non-blocking implementation notes from Astra: assignment probes do not cover
whole-`SeriesMap` replacement or trusted Pydantic paths (`model_construct`,
`model_copy(update=...)`) — relevant only if the auditor consumes
caller-supplied model instances, not a JSON-intake bypass; `AfterValidator`
alone does not advertise the enum via `model_json_schema()` if that is ever
published separately (the shipped schemas do carry it).

## Bottom line

Mechanism: confirmed sound (pattern gate + exact membership, assignment
validation incl. nested, schema/runtime parity, value-free report, 2292
tests green). List contents: three codes wrong vs the SIX lists the fix
claims to implement. Apply the 3-code correction + dated-reference equality
test, and this closes.

## Re-confirmation (FIX-R1-02b)

- Re-confirmer: independent subagent (did not build the remediation). No code modified.
- Repo HEAD: `3defb8f` (merge); remediation commit `cc2496f`.
- Date: 2026-12-13.
- Evidence: `~/workspace/p049-establishment/r1-fix-evidence/confirm02b_probe.py`,
  `confirm02b_probes.txt` (88/88), `confirm02b/` (SIX XML downloads +
  `confirm02b_results.json`), `confirm02b_diff.txt`,
  `confirm02b_astra.txt` (WorkBuddy `gpt-6.2-astra`),
  `confirm02b_astra_prompt.txt`.

### Verdict

**FIX-R1-02: CONFIRMED CLOSED**

The remediation corrects all three discrepancies from the first
confirmation and one more: `ANG`, `BGN` removed, `XAD` added — and `CUC`
also removed. The first confirmation's remediation note estimated a
179-code result (180 − 2 + 1); that estimate was itself wrong because it
missed `CUC`. Independent primary-source verification below confirms
`CUC` is a List Three historic code (withdrawn 2021-06), so the correct
SIX List One count through Amendment 180 is **178**, and the remediation's
178-code set matches SIX List One exactly. The dated-reference equality
test requested in the first confirmation is also in place
(`tests/fixtures/iso4217_list_one_2026-01-01.txt`, asserted equal to the
runtime set and both schema enums).

### Primary-source evidence (re-confirmer's own fetch, 2026-12-13)

Fetched directly from the SIX maintenance agency (browser fetch crawled
2026-12-13 21:29 UTC; raw XML downloaded for machine parsing):

- List One: `https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml`,
  `Pblshd="2026-09-17"` — 277 `CcyNtry` entries, **178 distinct**
  alphabetic codes.
- List Three: same host `lists/list-three.xml`, `Pblshd="2026-01-01"` —
  169 entries, 137 distinct codes.

Programmatic comparison (XML parsed, `Ccy` elements extracted):

| Check | Result |
|---|---|
| `ISO_4217_CODES` vs SIX List One distinct set | **exact equality** (`extra=[]`, `missing=[]`), 178 = 178 |
| Fixture set vs SIX List One set | exact equality |
| `XAD` | List One: `ARAB MONETARY FUND / Arab Accounting Dinar / XAD / 396`; absent from List Three |
| `ANG` | List Three: Curaçao 2025-03, Sint Maarten 2025-03 (plus legacy Netherlands Antilles 2010-10); absent from List One |
| `BGN` | List Three: Bulgaria, Bulgarian Lev, 975, **2026-01**; List One Bulgaria entry is `EUR` 978; absent from List One |
| `CUC` | List Three: Cuba, Peso Convertible, 931, **2021-06**; absent from List One (Cuba's List One code is `CUP`) |
| Any allowlist code that is List-Three-only historic | none (overlap with ListThree∖ListOne = ∅) |

The List One publication date (2026-09-17) postdates Amendment 180's
2026-01-01 effective date, and the distinct-code set is still the same
178 — no intervening amendment changed membership as of the fetch.

### Probe results (88 checks: 88 pass; full suite 2297 passed)

| # | Probe | Result |
|---|---|---|
| 1 | SIX List One/List Three primary-source set equality + ANG/BGN/CUC/XAD placement & withdrawal dates | ✅ (table above) |
| 2 | `ANG BGN CUC AAA ZZZ` end-to-end (`run_audit_data`, all positions) | all `INVALID`, report currency nulled ✅ |
| 2 | `XAD USD EUR SLE ZWG XCG VED` on matching bundles | all `MATCH_DECLARED` ✅ (7/7) |
| 2 | Lowercase `usd`; `ANG` base-only; `CUC` benchmark-only | `INVALID` ✅ |
| 3 | Fixture set == `ISO_4217_CODES` == both schema enums (programmatic, ordered); count 178; fixture sorted, no duplicates | ✅ |
| 3 | Fixture header records SIX URLs, Amendments 176/179/180, withdrawal dates 2025-03/2026-01/2021-06, XAD numeric 396, 2026-01-01 basis | ✅ |
| 3 | Contract schema rejects `ANG BGN CUC AAA`, accepts `XAD USD` (jsonschema) | ✅ |
| 4 | Assignment `AAA/ANG/BGN/CUC/usd` on `SeriesContract`, `AuditTarget`, nested series | `ValidationError` ✅ |
| 4 | Assignment `XAD` on the same targets; model construction with `XAD` | OK ✅ |
| 5 | Full suite `.venv/bin/python -m pytest -q` | **2297 passed** ✅ |

### Astra final check (summary)

Astra (`gpt-6.2-astra`, full text in `confirm02b_astra.txt`) was sent the
remediation diff (`git show cc2496f`) plus the primary-source comparison
above and asked for any remaining List One discrepancy. It found none:
**VERDICT: CONFIRMED CLOSED** — the 178-code set matches all distinct
SIX List One codes with no extras or omissions; `CUC`'s removal is
correct (keeping it would give a wrong 179); Amendments 176–180 are all
reflected (`XCG` in / `ANG` historic; `XAD` 396 in; `BGN` historic /
Bulgaria `EUR`); fund codes, the four metals, and
`XDR XBA–XBD XSU XUA XTS XXX` are correctly retained.

### Bottom line

List contents now match the SIX List One the fix claims to implement,
verified against the maintenance agency's own XML rather than in-repo
copies alone; the enforcement mechanism confirmed sound in the first
confirmation is unchanged and still green (2297 tests). FIX-R1-02 is
closed. The 2026-01-01-pinned fixture will need a refresh if a future
ISO amendment changes List One membership — the equality test will fail
loudly when that happens, which is the intended tripwire.
