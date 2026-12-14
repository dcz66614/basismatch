# FIX-6 independent confirmation · Astra

**HOLD** on main `9e2fb14d5988e37fcdbac7dc5cb6e95058527d89`. Local synthetic fixtures only. I ran independent Python probes with the repository venv against the candidate and separate git archives of each fix's first parent, loading each tree's own src, scripts, schemas and examples.

## RR4-01 · PASS for the reported token defect

On BM-B I set both reported cumulative returns to the string `0.01` and changed one field at a time. Each of 11 paths received an unchanged control, LF, CR, CRLF, U+2028 or U+2029 appended individually, and a space-tab replacement. Draft 2020-12 validation and parse_contract_json agreed in both directions across all 77 inputs.

| Mutation | Schema and parser | run_audit |
|---|---|---|
| Five suffixes on base_currency, both currencies and both reported_cumulative_return fields | 25 rejected | 25 INVALID |
| Same suffixes on both calendar_id, valuation_cutoff and source_name fields | 30 accepted | 20 MISMATCH_UNRESOLVED, 10 RECONCILED |
| Unchanged | 11 accepted | 11 RECONCILED |
| Blank replacement | 11 rejected | 9 UNKNOWN for missing key metadata, 2 INVALID for decimals |

**The broader all-fields INVALID expectation fails for free text.** The six metadata paths use an unanchored `\S` presence test. A suffix leaves a nonblank character. This matches intake and the existing nonblank rule. Requiring rejection there would change the contract. UNKNOWN above is the intake classification for missing metadata, never a successful parse.

Both schemas start currency and decimal tokens with `^` and end with `(?![\s\S])`. The report hash does too. No other patterns occur beyond the contract presence tests. On the populated BM-B report I appended each suffix independently to all 28 token instances including the hash, target and side currencies, reported values, cumulative results, max error and 15 waterfall numbers. All 140 failed output validation. Reports are output only. Before 3771d74, tree 1a4b14c accepted all five LF contract mutations at schema level despite INVALID intake and accepted 28 LF report mutations.

## RR4-02 · FAIL for closure, PASS for reconstruction

I changed the first BM-B row on one side at a time. I added the listed delta to strategy 0.014 or benchmark 0.0128 using 120-digit Decimal arithmetic and serialized 90 fractional places. In that row I supplied price 0.01 + 1E-65 and gross yield 0.004 + 1E-68 at 80 fractional places. The 28-digit formula correctly yields the original return.

| Delta | Both sides independently | within_tolerance |
|---|---|---|
| 9.9E-11 | RECONCILED | true |
| 1E-10 | RECONCILED | true |
| 1E-10 + 1E-38 | INVALID | false |
| 1.01E-10 | INVALID | false |
| 1E-10 + 1E-85 | INVALID | false |

Every reported maximum error equaled the exact delta. On 3771d74, parent of f55a32f, both just-over cases on both sides rounded into RECONCILED and the helper returned true.

- `decimal_math.py` separates 28-digit formulas from residual subtraction. Equal and zero shortcuts preserve magnitude. Inexact subtraction at 60 digits retries with aligned operand width plus carry. The helper compares inclusively. `dividends.py` uses the same residual directly for maximum error and earliest error above tolerance.
- `audit.py` compares cumulative pairs for raw first divergence and checks normalized active spread against computed spread and zero through the helper. These inputs are formula outputs at 28 digits. `validation.py` compares supplied cumulatives against geometric and arithmetic formulas through the helper. `scripts/benchmark_runtime.py` uses it for the final spread.
- `attribution.py` constructs the telescope. Closure checking lives in `scripts/validate_presets.py`, outside the audit verdict path. Endpoint and continuity checks use spreads_match and the helper. Step subtraction, effect accumulation and published endpoint subtraction occur first at fixed precision 60, without an inexact retry. The final comparison cannot recover discarded digits.

### Reproduction of closure regression

Run with PYTHONPATH=src from the repository root.

```python
from decimal import getcontext
getcontext().prec = 120
from scripts.validate_presets import validate_waterfall

order = ["dividend_basis", "withholding", "fee", "fx", "compounding"]
steps = [
    dict(step=name, spread_before="0" if i == 0 else "1",
         spread_after="1", effect=value)
    for i, (name, value) in enumerate(zip(order, ["1", "1e-10", "1e-70", "0", "0"]))
]
print(validate_waterfall("test", steps, order, "0", "1"))
```

Each individual effect is within tolerance of its step change. The exact sum exceeds the published change by 1E-10 + 1E-70. The candidate returns an empty failure list. Parent 3771d74 flags the sum under the same 120-digit caller context. At default precision both miss it. The regression is specific to high-precision callers. Replacing 1E-70 with 1E-38 flags the sum on both. I also reproduced this with just the first three steps. This is a synthetic inconsistent waterfall accepted by the checker. I observed no incorrect BM verdict. Use exact aligned arithmetic through closure and add a regression before sign-off.

## RR4-03 · PASS

On each BM-B side separately, empty string, space, tab and NBSP all exported as None. Both `Alpha` and the same text padded with one space on each side survived verbatim. All 12 verdicts remained RECONCILED. Parent f55a32f of d736bb6 echoed all eight blanks.

## Regression checks

The venv Python ran `-m pytest -q` (2,140 passed), `-m pytest tests/oracle -q` (247 passed separately) and `scripts/validate_presets.py` with PYTHONPATH=src (7/7 passed). I compared all six cumulative report fields per preset as strings against 1a4b14c. All digits and nulls matched. BM-G normalized strategy 0.044714788719815793402777778 and spread 0.015729127102311887152777778 remained exact. A, B, D and G stayed RECONCILED, C stayed MISMATCH_UNRESOLVED, E and F stayed MATCH_DECLARED.

## FIX-6b · Astra · RR4-02 closure residual only

**CONFIRMED CLOSED** on main `e6e6df6141627a4e53c38c00ca186ced97533612` (same tree as `00284a2`). This supersedes the closure failure above. Book §§6.5 and 11.3 require the absolute difference between the effect sum and normalized minus raw spread to be at most `1e-10`.

I reran the five-step reproduction above with the venv Python and each revision's own source, scripts and fixtures. The parent was a separate archive of `6268670c849e165f1f5e6d05f35f61497f1bc485`. Caller precisions 28 and 120 gave identical results. Each row starts at zero, moves to the published end on step one and stays there. The last two effects are zero.

| First three effects | Published raw → normalized | Parent | Candidate |
|---|---|---|---|
| 1, 1e-10, 1e-70 | 0 → 1 | missed | sum flagged |
| 1, 1e-10, 1e-100 | 0 → 1 | missed | sum flagged |
| -1, -1e-10, -1e-100 | 0 → -1 | missed | sum flagged |
| 1, 1e-10, 0 | 1e-100 → 1 | missed | sum flagged |
| 1, 1e-10, 0 | 0 → 1 | pass | pass |
| 1, 9.9e-11, 0 | 0 → 1 | pass | pass |

Each flag was a single effect-sum failure. Row four isolates endpoint subtraction. The published start differs from the first step's start by only `1e-100`. Subtracting it from 1 makes the closure residual `1e-10 + 1e-100` even though the effect sum itself fits in 60 digits.

I repeated the BM-B reconstruction table above at precision 120 with 80 fractional places for both components and 90 for the supplied return. Both revisions passed all ten checks. Each side gave two RECONCILED and three INVALID results, with matching helper decisions and exact reported maximum errors.

I searched tracked files under `src/` and `scripts/` for precision contexts, sums, increments, tolerance literals and comparison helpers. No fixed-precision accumulation remains in the closure check. Step differences, signed accumulation and published endpoint subtraction use exact_difference, which retries inexact 60-digit subtraction at aligned width plus carry. Reconstruction uses the same residual arithmetic. Book §6.6 formula calculations still use 28 digits, including arithmetic and geometric returns compared in validation, cumulative series in audit and spread checks in audit and benchmark_runtime.

Candidate regression evidence under §11.3 was 2,143 passed with `.venv/bin/python -m pytest -q` and BM-A through BM-G 7/7 passed with `PYTHONPATH=src .venv/bin/python scripts/validate_presets.py`.
