# P049 FIX-R1-01 independent confirmation

FIX-R1-01: CONFIRMED CLOSED

Scope: GPT final-review R1 P1 — Decimal extreme-exponent unbounded memory
amplification (benchmark `price_return=1e-1000000` produced a ~1,000,002-char
`max_abs_error` and ~99 MB RSS before the fix). Confirmed on main `c1d3446`
(fix commit `37d27de`, merge `cb37077`). The confirmer did not build the fix
and modified no code. Probe scripts and raw output:
`~/workspace/p049-establishment/r1-fix-evidence/confirm01_probes.py`,
`confirm01_probes2.py`, `confirm01_probes3.py`, `confirm01_probe_output.txt`.
Astra design review: `confirm01_astra_request.json` /
`confirm01_astra_response.md` in the same directory.

## Probe results

| # | Probe | Result (exact) |
|---|---|---|
| 1 | GPT repro `repro_p1.py` on main | `verdict=INVALID`, `report_json_len=1797`, `peak_rss_kb=30820`, `elapsed_s=0.00` (builder after-evidence: 1718 chars / 31208 KB; difference is later R1 fixes merged since) |
| 1 | 16 CSV variants: `1e-100000`, `1e100000`, `-1e-100000`, `1e99999999999999999999` in price_return; `1e6`, `1e100000`, `-0.99999999999999999999e100000` in period_return; `±1e100000` in gross_dividend_yield, fee_drag, withholding_tax_rate, fx_rate_start, fx_rate_end | Every variant `INVALID`; report JSON 1793–1830 chars; the offending value string appears nowhere in the report (`value_leaked_in_report=False` for all). `period_return=1e6` with consistent `price_return=1e6` is accepted (`MATCH_DECLARED`, 1803 chars) — the `1e6` INVALID above is the reconstruction contradiction against `price_return=0.01`, not a bounds rejection |
| 1 | Contract `reported_cumulative_return` = `1e100000`, `1e-100000`, `-1e-100000` | `INVALID`, 1861 chars, no leak. `1e6` accepted (`MATCH_DECLARED`, 1936 chars). JSON-number (non-string) `1e100` rejected at the wire check (`INVALID`, 1864 chars) |
| 1 | Bypass hunt | `grep` over `src/`: the only `Decimal(...)` on raw input is inside `_parse_finite_decimal` (models.py:54), reached for inputs only via `_parse_decimal`. No pandas, no float parsing of inputs (`float()` appears only in `ui_components.py` chart rendering of computed values). CSV enters via `ReturnRow.model_validate`; contract via `validate_contract_wire` → `ContractFile.model_validate`. All numeric input fields are `StrictDecimal`/`PeriodicReturn` (ReturnRow ×7, `reported_cumulative_return` ×1) |
| 2 | Adjusted exponent | `1e100` ACCEPT (adj 100), `1e101` REJECT; `1e-100` ACCEPT, `1e-101` REJECT; `-1e100` ACCEPT, `-1e101` REJECT; `9.9e100` ACCEPT (adj 100), `1.0e100` ACCEPT |
| 2 | Coefficient digits | 80 digits ACCEPT, 81 REJECT (`1`+79 ones accept / +80 reject; `1.`+79 accept / +80 reject). Trailing zeros count: `1` followed by 79 zeros ACCEPT (80 digits), by 80 zeros REJECT (81 digits) although the value equals `1e80` — see decision (a) |
| 2 | Scale edges | `0.`+99 zeros+`1` ACCEPT (exp −100), +100 zeros REJECT (exp −101). Zero: `0e-1000` REJECT, `0E+1000` REJECT (scale bound applies to zero), `0e-100`/`0e100`/`0.0e-99` ACCEPT, `0.`+101 zeros REJECT |
| 2 | Programmatic inputs | `int 10**100` and `10**101` REJECT (81+/102 coefficient digits); `Decimal("1e100")` ACCEPT, `Decimal("1e101")` and `Decimal("1e-1000000")` REJECT. `1e100000000000000000000000000000` REJECT as invalid decimal (exponent beyond Decimal range, caught) |
| 3 | Exactness vs Fraction oracle | `exact_difference` Fraction-exact for all parse-bounded pairs: `1e50−1e-50` (100 digits), `1e100−1e-100` (200 digits), `−1e100−1e100 = −2E+100`, `123456789.123456789−1e-80` (89 digits), `9.999…e100−1e-100` (201 digits), `0.01−1e-100` (98 digits), span-201 pair `1e100+1e-100` vs `1e100` exact |
| 3 | Tolerance boundary (tol 1e-10, inclusive) | `1e-10` vs 0 → True; `1.0000000001e-10` → False; `0.9999999999e-10` → True. Wide span: `123456789.123456789` vs `…7889` (residual exactly 1e-10) → True; vs `…78889` (1.1e-10) → False. `(1e100+1e-10)` vs `1e100` → True; `(1e100+2e-10)` → False |
| 3 | Waterfall closure | `scripts/validate_presets.py`: BM-A…BM-G all PASS, `Summary: 7/7 passed` |
| 4 | `quantize_for_report` | `1e300`→`1E+300` (6 chars), `1e-300`→`1E-300`, `-1.5e-300`→9 chars, `1e1000000`→10, `1e-1000000`→10, `1e119`→120-char fixed point, `1e120`→`1E+120`. Every output round-trips: `Decimal(output) == value`. Residual of `1e300−1e-300` (300 digits) renders as `1E+300` (6 chars) and round-trips to the residual. Coefficient-driven: 300-digit coefficient → 306 chars, 400-digit → 406 chars, exact round-trip (decision (b)) |
| 5 | Memory / span growth | Separate processes: span 100 → residual 200 digits, render 205 chars, peak RSS 30692 KB; span 200 → 300 digits, render 6 chars, RSS 30604 KB; span 400 → 300 digits, 6 chars, RSS 30516 KB. RSS flat — no linear growth with span. Largest valid in-bounds audit (strategy `1e100`, benchmark `1e-100`, consistent): `MATCH_DECLARED`, report 2167 chars, normalized CSV 515 chars |
| 5 | Cumulative overflow | 12,000 rows × `1e100`: controlled `INVALID` ("Arithmetic failed in the 28-digit Decimal context"), report 1804 chars — no crash, no amplification. 9,000 rows: `MATCH_DECLARED`, cumulative adjusted 900000 renders `1E+900000`; normalized CSV 2,131,069 chars for 9,000 rows (linear in row count, ~237 chars/row) |
| 6 | ComputedDecimal smuggling | Input models reject out-of-bounds values in every form: `ReturnRow` period_return/fx as `Decimal("1e1000000")` or string → `ValidationError`; `SeriesContract.reported_cumulative_return=Decimal("1e1000000")` → rejected; assignment to `SeriesContract` field → rejected (`validate_assignment=True`). Result models (`NormalizedSeriesRow`) accept arbitrary finite Decimals by design. One code-level bypass: `ReturnRow` has no `validate_assignment`, so `rr.period_return = Decimal("1e1000000")` after construction is accepted. No `src/` path assigns to ReturnRow fields (grep: zero hits), and file input cannot reach it. Even smuggled, rendering stays bounded: a `NormalizedRow` with `1e1000000`, a 400-digit coefficient and `1e-1000000` renders a 443-char CSV line |
| 7 | Full suite | `.venv/bin/python -m pytest -q` → `2292 passed in 19.04s` |

## The 300-digit cap: flip found, reachability proof

The cap is not exact for arbitrary direct-API Decimals. Executed counterexample:
`a = 1 + 1e-10 + 1e-400` (401-digit coefficient), `b = 1`. The true residual
`1e-10 + 1e-400` exceeds the 1e-10 tolerance, but `exact_difference` caps at
300 digits and returns `1.000…E-10`, so `within_tolerance` returns True — the
exact answer is False. Astra supplied a sharper pair with one-digit
coefficients: `within_tolerance(1e-10, -1e-400)` also returns True (verified:
residual rounds to exactly `1E-10`). At a 300-digit coefficient (span ≈301)
the decision is still correct.

A tolerance flip requires the true residual to exceed 1e-10 by at most half a
300-digit ulp (≈5e-310), i.e. the exact difference must carry a digit at place
≤ −310, which requires an operand whose least place is ≤ −310. No
file-reachable comparison can produce that:

- Parse-bounded inputs: least place ≥ −100, adjusted ≤ 100 → span ≤ 202.
- Geometric cumulatives are `prod − 1` in the 28-digit context; adversarial
  probes (returns of `−1+1e-80` repeated, products down to 1e-400) all give
  least place −27 (cumulative collapses to `−1.000…0` or `0`), never ≤ −28
  for |cum| < 10, and least ≥ adjusted−27 above that.
- Arithmetic sums of bounded inputs: least place ≥ −100 (probed: 20,000×1e-100
  → least −100; cancellation case → least −97), adjusted ≤ 104.
- Reconstructed local returns: the smallest reachable is the net-total
  dividend `1e-100 × (1 − (1−1e-80)) = 1E-180` (probed, least −180); residual
  against period `1e-10` is exact over 170 digits and the decision is correct
  on both sides of the boundary.
- Active spreads are 28-digit subtractions of cumulatives; near-tolerance
  spreads imply near-equal cumulatives, so the span stays ≤ ~230.

Every reachable near-tolerance pair therefore has span ≤ ~230 < 300, where
`exact_difference` is exact; wider spans are decided by the dominant operand
with a margin no 300-digit rounding can cross. The flip is confined to
Decimals supplied directly in code (where `parse_decimal` passes finite
Decimals through by design) or to hand-constructed result models — a
documented API boundary, not a file-input path. The builder's wording
"dominant-operand residual beyond" is imprecise (the flip class is
trailing-digit span, not dominant-operand), but the underlying bound holds
for every operand the audit itself can produce.

## Astra judgment (gpt-6.2-astra, WorkBuddy)

Full text: `confirm01_astra_response.md`. Summary:

- (a) 80-digit limit counting trailing zeros: **acceptable, not a blocker** —
  a documented limit on the input representation; rejecting the 81-digit
  spelling of 1e80 while accepting `1e80` is consistent with the contract.
  A compatibility change for padded producers, not an arithmetic defect.
- (b) 120-char bound on fixed-point only, scientific output ~306 chars for
  300-digit residuals: **acceptable, not a blocker** — length is checked
  before constructing the fixed-point string; scientific output grows with
  coefficient digits, not exponent magnitude, so it is linear in digits
  already supplied, not R1 amplification. Neither 120 nor 306 should be
  advertised as a universal ceiling.
- (c) 300-digit cap: exact for two parse-bounded operands (budget ≤202).
  Astra held that "prec-28" alone does not prove decision-exactness (it
  bounds coefficient width, not exponent distance — its `1e-10` vs `-1e-400`
  pair shows why) and asked for a path-specific range argument or a
  round-away-from-zero tolerance predicate before an unconditional
  correctness PASS. The least-place proof above, with adversarial probes for
  each call site, supplies that path-specific argument; the predicate change
  remains available as hardening if GPT R2 presses the point.
- (d) Overall: **CLOSED / PASS for R1 P1** — "no blocker to closing the
  file-input memory finding"; the mutable-`ReturnRow` and result-model
  concerns are programmatic trust-boundary matters, not file bypasses.

## Residual risks (non-blocking)

1. Direct-API tolerance flip: `within_tolerance`/`exact_difference` with
   code-supplied Decimals whose difference carries digits below place −300
   can round a just-above-tolerance residual onto the tolerance. Unreachable
   from CSV/JSON input and from internal computation (proof above). If GPT R2
   requires the public predicate itself to be exact for arbitrary Decimals,
   the fix is a round-away-from-zero comparison in `within_tolerance`, not a
   larger cap.
2. `ReturnRow` lacks `validate_assignment=True`; post-construction assignment
   of an out-of-bounds Decimal is accepted. No internal path assigns, and
   rendering of smuggled values stays bounded (≤ coefficient digits + ~6),
   so this cannot reproduce the P1 amplification; adding
   `validate_assignment` would close it cheaply.
3. Result models accept unbounded finite Decimals by design
   (`ComputedDecimal`); `quantize_for_report` output for such values is
   linear in the supplied coefficient (400 digits → 406 chars). No
   amplification, but "≤120 chars" must not be claimed as a universal
   output bound.
4. Cumulative overflow (adjusted > 999999, e.g. 12,000 rows × 1e100) yields a
   controlled `INVALID` rather than a computed verdict. Bounded and
   pre-existing 28-digit-context behaviour; semantically debatable but
   outside the P1.
5. The 80-digit coefficient limit rejects some previously accepted spellings
   (e.g. `1` + 80 zeros). Documented in `docs/DATA_CONTRACT.md`; a producer
   compatibility note, not a correctness defect.

## Verdict

FIX-R1-01: CONFIRMED CLOSED — every numeric input path is bounded before
arithmetic, residuals are exact for all parse-bounded and internally
reachable operands, rendering is exponent-independent, memory is flat in
span, and the full suite passes (2292). Residual risks 1–5 are documented
boundaries and hardening candidates for R2, none of which reopen the
file-input memory amplification.
