# FIX-R1-06 Independent Confirmation

**Verdict: FIX-R1-06: CONFIRMED CLOSED**

- Fix: `574a575` (merge `c1d3446`), confirmed at main HEAD `c1d3446`
- GPT R1 findings (P3, non-blocking): P3-R1-01 REVIEW_INDEX "complete repository" wording vs indexed-path counts + R5 "48" figure; P3-R1-02 `normalize_series()` return-type naming vs spec; P3-R1-03 fx_fixing diff shown when both sides are base currency (align diff matrix with verdict relevance rules); P3-R1-04 brief says five screenshots / BM-F pending, and `benchmark_quiet.txt` actually recorded high load
- Confirmer: independent (did not build the fix); executed checks only, no code or docs modified
- Fail-before: `~/workspace/p049-establishment/r1-fix-evidence/fix06_fail_before.txt`
- Probe output: `~/workspace/p049-establishment/r1-fix-evidence/confirm06_probes.txt`
- Item-3 diff sent for judgment: `~/workspace/p049-establishment/r1-fix-evidence/confirm06_item3_diff.txt`
- Astra judgment: `~/workspace/p049-establishment/r1-fix-evidence/confirm06_astra_response.txt` (prompt: `confirm06_astra_prompt.txt`)

## Per-item verdicts

| Item | Finding | Verdict |
|---|---|---|
| 1 | P3-R1-01 REVIEW_INDEX wording / counts | PASS |
| 2 | P3-R1-02 interface naming alignment | PASS |
| 3 | P3-R1-03 fx_fixing verdict-relevance marking | PASS (Astra: MARKING ACCEPTED) |
| 4 | P3-R1-04 screenshots / benchmark honesty | PASS |
| 5 | Full suite | PASS — 2292 passed |

## Item 1 — REVIEW_INDEX (P3-R1-01)

Counted from `REVIEW_INDEX.md` itself (table rows parsed, not the header text):
**57 indexed paths, 49 non-empty, 8 empty with 0 lines** (`docs/.gitkeep`, `schemas/.gitkeep`, `scripts/.gitkeep`, `tests/e2e/.gitkeep`, `tests/integration/.gitkeep`, `tests/oracle/.gitkeep`, `tests/oracle/__init__.py`, `tests/unit/.gitkeep`).

Generator check (in-memory only; `main()` not run): imported `scripts/package_release.py` and called `review_documents(files)` on the R1 freeze file set reconstructed from freeze commit `0ae993d` (140 tracked paths by the module's own sidecar/pack exclusions). The generated `REVIEW_INDEX.md` header **matches the committed header exactly**, and the full generated index is byte-identical to the committed one; every committed row's SHA-256 and line count matches the freeze contents (0 mismatches). The header counts are computed by the generator (`indexed_paths`, `non_empty_paths`, `release_file_count`), not hard-coded.

Re-freeze note (expected, not a defect): running the same generator on the current post-fix tree yields 62 reviewable paths (54 non-empty, 8 empty) and a 155-file release set, because FIX-R1-01..04 added five reviewable files (`src/basismatch/currencies.py` plus four test files) after the R1 freeze. The committed index/manifest still describe the R1 freeze until the re-freeze regenerates them; the generator will then emit the new counts automatically.

- No "complete repository" claim remains in the live index or generator: `REVIEW_INDEX.md` now reads "Each hash covers the complete file… The index does not cover every repository file", and `package_release.py` emits the same wording. The only remaining occurrence is inside `REVIEW_PACK_01.md`, which embeds the R1-freeze copy of the old generator as historical pack content.
- `FINAL_REVIEW_BRIEF.md` states 49 of 57 twice: line 25 corrects the round-5 report's "48 indexed files" count to "49 non-empty of 57 indexed paths", and the packaging row (line 55) lists "57 paths (49 non-empty and 8 empty)" with "`MANIFEST.sha256` covers all 149 release files". (The historical R2–R5 reports retain their original "48" wording as provenance; the brief is the correcting record.)
- `MANIFEST.sha256` has **149 entries** (R1 freeze), and the entry set equals the freeze release set exactly (freeze tree of 152 files minus `SOURCE.zip`, `RELEASE_NOTES.md`, and the manifest itself); all 149 hashes verify against freeze contents. The re-freeze will change this count.

## Item 2 — Interface naming (P3-R1-02)

- `PROJECT_BOOK.md` §7.1 defines `NormalizedSeriesRow` (date, period_return, cumulative_return — single-series row) and `NormalizedRow` (both series' returns/cumulatives + active_spread — paired row); §7.2 declares `normalize_series(...) -> list[NormalizedSeriesRow]` and `pair_normalized(...) -> list[NormalizedRow]`.
- `IMPLEMENTATION_PLAN.md` §4.3 declares the same pair of signatures.
- Amendment notes present in both documents (header and §7.2/§4.3): "2026-12-13 — R1 P3 alignment; no behavioral change. `normalize_series` 返回单序列 `NormalizedSeriesRow`；`pair_normalized` 配对后生成 `NormalizedRow`。"
- `SPEC_VERSION` is still **1.0.0** in both documents.
- `src/basismatch/decimal_math.py` docstring is consistent: "Book §7.2 specifies list[NormalizedSeriesRow] for normalize_series because a single series can supply only its own values. The audit module uses pair_normalized to produce list[NormalizedRow] from the two series." This matches the code (`audit.normalize_series` returns `list[NormalizedSeriesRow]`; `models.py` defines both row types). No stale statement that `normalize_series` returns `NormalizedRow` remains in the book, plan, brief, or source docstrings.

## Item 3 — fx_fixing marking (P3-R1-03)

Fail-before (pre-fix): both-base-currency pair differing only in fx_fixing produced `('fx_fixing', 'medium', True, ['fx_rate_start', 'fx_rate_end'])` with `contracts_match: True` — presented as verdict-relevant although no FX conversion is needed.

Post-fix probes (confirmer-executed via `contract_diff.diff_contracts` / `contracts_match`; full output in `confirm06_probes.txt`):

| Case | differences | contracts_match |
|---|---|---|
| Both-base USD/USD (base USD), fx_fixing ECB_REFERENCE vs LSE_CLOSE | exactly one: `fx_fixing`, severity **low**, normalizable True, required_evidence **[]**, both values shown | True |
| Both-EUR (non-base), fx_fixing differs | `fx_fixing`, severity medium, required_evidence [fx_rate_start, fx_rate_end] | False |
| Differing currencies USD vs EUR, fx_fixing differs | `currency` high + `fx_fixing` medium with FX evidence | False |
| Both-base, fx_fixing equal | none | True |
| Both-base, fx_fixing + fee_basis differ | fee_basis medium/[fee_drag] unchanged; fx_fixing low/[] | False |

All probe assertions passed. The demotion is scoped exactly to `strategy.currency == benchmark.currency == target.base_currency` and touches only the fx_fixing row.

Verdict outcomes unchanged: `audit.py` branches on `contracts_match`, `normalizable`, and missing normalization evidence (`required_evidence_for_normalization` never requires FX fields when currency equals base currency); it does not branch on difference severity, and `contracts_match` already ignored fx_fixing in the both-base case before the fix. Executed: `tests/unit/test_contract_diff.py` **17 passed**; R-04 matrix `pytest tests/integration/test_io.py -k r04` **1175 passed** (392 deselected); `scripts/validate_presets.py` **7/7** (BM-A..G PASS).

### Astra judgment (WorkBuddy gpt-6.2-astra)

Sent the item-3 diff (`git show 574a575 -- src/basismatch/contract_diff.py tests/unit/test_contract_diff.py`) plus fail-before and post-fix probe results. Verdict: **ASTRA: MARKING ACCEPTED**.

1. Low/no-evidence is consistent with `contracts_match=True` in the both-base case and removes the misleading FX-evidence request; severity does not determine the verdict.
2. Nothing is hidden: the report still shows both declared fixings; omitting the row would discard that distinction and remove it from the redaction path.
3. Residual ambiguity (non-blocking): a consumer could read "low" as "small verdict impact" rather than "no verdict impact"; an "informational — no verdict impact" label would be clearer than omitting the row. The brief's D-5 entry documents the marking and its rationale, which mitigates this.
4. The chained-equality condition covers exactly the both-base case for any base currency; shared non-base and differing currencies retain FX requirements, and the mixed fee_basis probe confirms unrelated differences are not demoted.

## Item 4 — Screenshots / benchmark (P3-R1-04)

- `evidence/screenshots/` contains **6 PNGs**, all valid PNG files, including `06_match_declared_BM-F.png` (166,465 bytes).
- `FINAL_REVIEW_BRIEF.md` (line 56): "Six images are available, including the BM-F declaration-only match capture." `README.md` lists six screenshot links, including BM-F; the old "five images / BM-F pending" wording is gone.
- `evidence/performance/benchmark_quiet.txt` is **absent**; `benchmark_high_load_2026-12-13.txt` is present and opens with the correction header: "This run was recorded under high system load (loadavg 6.88/5.18/3.87 at the start). It is not a quiet-window result. The log was relabeled on 2026-12-13 per GPT R1 P3." The original log body (including its old "quiet-window benchmark run" heading) is retained below the correction for provenance and is explicitly disclaimed by it.
- S4 median stated with load context: brief, README, and `docs/KNOWN_LIMITATIONS.md` all give the 10,000-row median **1.086471 s** with the S4 load averages (1.50/2.36/2.99 at start, 1.68/2.36/2.98 after) and state the quiet-window rerun is **unconfirmed** (brief adds the 2026-12-13 21:13 UTC attempt loadavg 6.62).
- Remaining "quiet" occurrences (tracked files, excluding freeze packs): only negations and the unconfirmed-rerun statements above, plus the disclaimed retained heading inside the relabeled log. No live text implies a quiet-window result was achieved. (`SOURCE.zip` still contains the R1-freeze `benchmark_quiet.txt`; it is a freeze artifact and will be replaced at re-freeze.)

## Item 5 — Full suite

`.venv/bin/python -m pytest -q`: **2292 passed** in 19.69s, exit 0.

## Overall

**FIX-R1-06: CONFIRMED CLOSED**

All four P3 items are fixed as claimed, with executed evidence. Two forward notes for the re-freeze (not closure blockers): (1) the release artifacts (review packs, index, manifest, SOURCE.zip) still describe the R1 freeze (57/49/8, 149 files) until re-freeze regenerates them — the generator now computes the counts and produces 62/54/8, 155 files on the current tree; (2) Astra's non-blocking observation that "low" could be misread as small-but-nonzero verdict impact, mitigated by the brief's D-5 documentation.

Working-tree note: `RELEASE_NOTES.md` had a pre-existing uncommitted change (packaging HEAD line) before this confirmation began; it was not touched by the confirmer.
