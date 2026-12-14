# P049 BasisMatch FIX-R3-01 — Independent Confirmation

**Verdict: CONFIRMED CLOSED**

- Confirmer: independent subagent (did not reuse constructor tests; own probe script)
- Fix under review: commit `98f5f49` on branch `fix-r3-01` (worktree `wt-fix-r3-01`, base `ea896b6`)
- Blocker: GPT final review R3, P1-R3-01 (reproductions A–E)
- Date: 2026-12-14
- Environment: Python 3.12.3, pydantic 2.14.4, pytest 8.4.2 (`r3-clean-copy/.venv`), `TMPDIR=~/workspace/p049-establishment/r3-fix-evidence/tmp`
- Artifacts: [confirm_probe.py](sandbox://workspace/p049-establishment/r3-fix-evidence/confirm_probe.py), [confirm_probe_output.txt](sandbox://workspace/p049-establishment/r3-fix-evidence/confirm_probe_output.txt), [confirm_preset_dump.txt](sandbox://workspace/p049-establishment/r3-fix-evidence/confirm_preset_dump.txt), [confirm_validate_presets.txt](sandbox://workspace/p049-establishment/r3-fix-evidence/confirm_validate_presets.txt), [confirm_benchmark.txt](sandbox://workspace/p049-establishment/r3-fix-evidence/confirm_benchmark.txt)

## 1. Diff review (git show 98f5f49, read in full)

All four public entries now validate §5.4 structure after object revalidation and before any output arithmetic; every rejection observed is `ValueError` or a subclass (`InvalidInputError`, `UnknownMetadataError`).

- **`normalize_series`** (`audit.py`): `revalidate_series_args` → `validate_series_input_structure(series)` → target/base-currency checks → `normalized_series_rows`. Structure check precedes arithmetic.
- **`normalize_pair`** (`audit.py`): `revalidate_bundle` → `validate_bundle_structure(bundle)` → evidence checks → `pair_normalized`. Within `validate_bundle_structure`, per-series size/date checks run before the `fx_fixing` metadata check, so structural errors precede missing-evidence errors (probe X31/X32). Date-set equality is enforced downstream by `pair_normalized` (see Observation 2).
- **`pair_normalized`** (`decimal_math.py`): list-type check → double-empty rejection → length check → row-type check → JSON-round-trip revalidation (strips subclass/mutation lies) → `_validate_normalized_side` on both sides → pairwise date equality → pairing arithmetic. `_validate_normalized_side` uses base `date.toordinal` (subclass-proof), rejects duplicates and non-increasing dates, then recomputes cumulatives with `cumulative_series` (which rejects period returns ≤ −1) and compares each cumulative within the §6.6 tolerance `1e-10` (inclusive). The recomputation is validation arithmetic; no result rows are produced before all checks pass.
- **`build_waterfall`** (`attribution.py`): revalidates both inputs and target → `validate_series_input_structure(strategy, "strategy")` / `(benchmark, "benchmark")` → `check_exact_date_sets` → `_stages_for` arithmetic. Wrong-side and mixed identities are rejected before staging.
- **`validate_series_input_structure`** (`validation.py`): rejects empty, mixed `series_id` (explicit check, since `check_date_uniqueness_and_order` groups by series and cannot see a mix), wrong expected identity, then delegates to `_validate_series_rows` for the 20,000-row cap and date uniqueness/strict increase.
- The one modified pre-existing test (`test_pair_normalized_rejects_different_dates_at_equal_lengths`) now expects "Duplicate date" because that fixture repeats a benchmark date; the original date-mismatch path still fires for internally valid differing dates (probe C3x/X21), so coverage intent is preserved.

Public surface: `basismatch/__init__.py` exports only `__version__`; PROJECT_BOOK §7.2 lists `audit_bundle`, `normalize_series`, `pair_normalized`, `build_waterfall` — all covered, plus GPT-listed `normalize_pair`. Internal helpers (`normalized_series_rows`, `stage_returns`, `waterfall_from_stages`, `_stages_for`) are not §7.2 entries and remain unguarded (Observation 3). `check_exact_date_sets` itself validates size/dates via `_validate_series_rows`; its only src callers validate identity first.

## 2. Independent probe (80 cases, 0 FAIL)

Probe: `confirm_probe.py`, built from real BM-A preset data, independent Decimal compounding computed in-probe, valid-control numerics compared byte-for-byte against `preset-numbers-prefix.txt`. Full output in `confirm_probe_output.txt`. Summary by group:

| Group | Cases | Result |
|---|---|---|
| Valid controls (BM-A all four entries vs R3 prefix; single-row ×4; exactly 20,000 rows; tolerance 1e-11 and exactly 1e-10 pass; period −0.999999; high-precision production path; prec-50 hand-built cumulatives; benchmark-side normalize_series; mappings input) | C1–C12 (16) | all PASS; BM-A pair/waterfall lines byte-identical to R3 prefix |
| GPT A reversed dates (all 4 entries) | A1–A4 | all rejected, "strictly increasing" |
| GPT B duplicate dates (all 4 entries + audit_bundle INVALID controls, incl. reversed) | B1–B6 | all rejected / INVALID |
| GPT C differing date sets (waterfall, normalize_pair ×2 variants, pair_normalized) | C1x–C3x, C2y | all rejected ("date sets differ" / "date mismatch") |
| GPT D empty (normalize_series, empty bundle, pair [] [], waterfall ×3, one-sided bundle, one-sided pair) | D1–D6 | all rejected |
| GPT E mixed series_id (interleaved 6-row, grouped blocks, overall-increasing distinct dates) | E1–E3 | all rejected, "mixes" |
| Adversarial: one-side reversed; benchmark-only duplicate; tuple input; identity swap ×2; mixed inside waterfall input; same-count shifted date; 20,001 rows ×3 entries; cumulative sign flip / digit change / 1e-9 / 1.01e-10; period −1 / −1.5; cumulative −1 inconsistent; benchmark-only and last-row-only tamper; lengths differ; dates offset | X1–X21 | all rejected as expected; consistent period+cumulative change accepted (X19) |
| Date-subclass lies: `__eq__`/`__le__` lies with true duplicates; `toordinal` lie with true reversed; `isoformat` lie | X22–X26 | all rejected on true values (serialization ignores the isoformat override) |
| Post-construction mutation (`object.__setattr__` on date, series_id, SeriesInput.rows, cumulative) | X27–X30 | all rejected after JSON-round-trip revalidation |
| Error precedence: duplicate + missing fx_fixing; duplicate + missing fx rates; valid structure + missing fx_fixing | X31, X32, X34 | structure error first; fx_fixing error when structure valid |
| Mappings reversed; reversed + wrong base_currency; waterfall period ≤ −1 (model-level) | X35–X37 | all rejected |

Tolerance boundary behavior matches the constructor claim exactly: diff 1e-11 passes, diff exactly 1e-10 passes (inclusive `<=`), diff 1.01e-10 and 1e-9 rejected.

Wrong-type spot checks (addendum): `normalize_series(None, …)`, `pair_normalized(None, None)`, `build_waterfall({}, {}, {})` all raise `ValueError`-family errors.

## 3. Full runs (personally executed)

- Full suite: **6,270 passed in 135.00s** (load average 2.48–3.11 during run). R3 freeze was 6,242; +28 new tests = 6,270, consistent.
- New test file: **28 tests collected** (`--collect-only`), matching the claim.
- Presets: `scripts/validate_presets.py` → **BM-A..G 7/7 PASS**.
- Oracle: `pytest tests/oracle` → **247 passed**.
- Benchmark (`scripts/benchmark_runtime.py`, seed 49, 3 reps): 10k median **2.786717 s** (reps 2.826475 / 2.786717 / 2.624219), target ≤ 3 s **PASS**; 20k median 5.462217 s. Machine load was 2.56–3.17 (parallel work); constructor's 2.59 s was on a quieter run (their `benchmark.txt` holds two runs, medians 2.76 s and 2.59 s). Both pass; no regression concern.

## 4. Cumulative-consistency false-rejection risk

- Sole production producer of `NormalizedSeriesRow` in `src/` is `normalized_rows_from_stages` (`attribution.py:124`, `model_construct`), which computes cumulatives with the same `cumulative_series` in the same 28-digit context the checker recomputes with — production rows pass exactly, by construction.
- All entry paths feed it validated series: `normalize_series`/`normalize_pair` (post structure validation), `_audit_bundle` (post `validate_bundle_structure` + alignment), app/UI via `io.run_audit_data` → `audit_bundle`/`normalize_pair`, presets/examples via `load_preset` → same paths. No `NormalizedSeriesRow(` constructions exist in `examples/` or `scripts/`.
- Empirically: full suite green (tests construct `NormalizedSeriesRow` in 3 files, all consistent), preset dump byte-identical, high-precision production path passes (C9), prec-50 hand-built cumulatives pass at ordinary and ~1e12 magnitudes (C10 + addendum: max |prec50 − prec28| = 0.0 at cumulative ~1e12 for the tested returns).
- Residual theoretical risk is confined to hand-built rows whose cumulatives were computed at a different precision with |cumulative| ≳ 1e18, where absolute rounding differences could exceed 1e-10. No production, test, example, or UI path constructs rows that way. Acceptable; the check rejects only rows whose cumulatives contradict their period returns beyond the book's own §6.6 tolerance.

## 5. Constructor evidence authenticity

- `fail-before.txt`: independently reproduced. In a fresh worktree at base `ea896b6` with only the new test file copied in: **20 failed, 8 passed** — identical counts, and the sorted `FAILED` lists diff empty against the constructor's file. The 8 pre-fix passes are the valid-input controls and the audit_bundle control, as expected.
- Preset dumps: my own run of `dump_preset_numbers.py` diffs empty against `preset-numbers-prefix.txt`; constructor's `preset-numbers-postfix.txt` also diffs empty against prefix. BM-A..G numerics and waterfall outputs are unchanged.
- Claim-by-claim: helper behavior, per-entry wiring, 28 tests, 6,270 full suite, byte-identical presets — all verified. Benchmark claim 2.59 s is the second of two runs in their file; my loaded-machine rerun gives 2.79 s, still PASS.

## 6. Observations (not holes; no input returns rows it should reject)

1. **`pair_normalized` has no 20,000-row cap** (probe X12: 20,001 consistent rows accepted). §5.4 imposes no cap on normalized rows; the 20,000 cap is the input-series rule, enforced at every ReturnRow entry (`normalize_series`, `normalize_pair`, `build_waterfall`). GPT R3 did not require a cap here. No action needed.
2. **`normalize_pair` error precedence for date-set mismatch**: with differing date sets *and* missing normalization evidence, the missing-evidence error fires before the date-mismatch error (X33/C2x); with complete evidence the date mismatch fires (C2y). Rejection is guaranteed before any arithmetic in both cases, and the `validate_bundle_structure` error set (empty/duplicate/reversed/over-limit) does precede evidence errors (X31/X32). Date-set equality is enforced by `pair_normalized`, consistent with `audit_bundle` treating misalignment as `MISMATCH_UNRESOLVED` rather than structural `INVALID` (§5.4 allows either status). No GPT reproduction covers this precedence; §5.4's requirement (never silently intersect/drop dates) holds.
3. **Internal helpers remain unguarded**: `normalized_series_rows`, `stage_returns`, `waterfall_from_stages` can still be called directly with unvalidated inputs. They are not §7.2 public entries (per the confirmation task's surface definition) and every src caller validates first. Recommend the R4 brief state explicitly that §7.2 is the public contract surface, so GPT does not re-flag module-internal helpers.
4. Cosmetic: one-sided empty `pair_normalized` reports "same length" rather than "empty" (D6); still a `ValueError`.

## 7. Process note

One execution-risk notice text appeared after an early `exec` result; all commands exited 0 with normal output. Per the AGENTS.md 2026-11-20 lesson, work continued on the basis of actual command results. The fix worktree is clean (`git status` empty); the temporary pre-fix worktree was removed after use.

**Final: CONFIRMED CLOSED.** GPT reproductions A–E are rejected at all four public entries with ValueError-family errors before output arithmetic; valid-input numerics are byte-identical to the R3 freeze; full suite 6,270 green, presets 7/7, oracle 247, benchmark 10k median 2.79 s PASS under load.
