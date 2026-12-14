# P049 FIX-R2-03 confirmation — Drive formal spec sync

FIX-R2-03: CONFIRMED CLOSED

Scope: GPT final-review R2 P2-R2-01 — the Drive formal specification files
(`PROJECT_BOOK.md`/`.docx`, `IMPLEMENTATION_PLAN.md`/`.docx`) were still the
2026-11-29 versions while the R2 archive carried revised Markdown and no
DOCX, leaving two divergent "formal" specifications.

## What was done

1. Pulled all four Drive files first and diffed against the repository R2
   Markdown. The differences were exactly the R1 revisions (PROJECT_BOOK:
   §6.6 Decimal input bounds, §7.1 `NormalizedSeriesRow` split, §7.2
   `pair_normalized`, §7.3/§8.1 source-basis diagnostic labelling;
   IMPLEMENTATION_PLAN: §4.3 interface alignment) — no Drive-only unmerged
   content. The old DOCX files' extracted text matched the old Markdown
   heading-for-heading (60/59 headings, no revision terms), so nothing was
   hidden in the DOCX layer.
2. Generated DOCX twins from the revised Markdown (python-docx; heading
   structure verified item-for-item, 60/60 and 56/56; §6.6/§7.2 key text
   present).
3. Updated the four Drive files in place (`files update`; IDs unchanged:
   PROJECT_BOOK.md `1iHgUGvH8ELGsdW_V82Ed4aIAt5XC_WnV`, PROJECT_BOOK.docx
   `16y_nL5byIJz_9ieNxTNLvKCqrOsb7Yh3`, IMPLEMENTATION_PLAN.md
   `1GIvuXNWMBU91EIwzgzMnAR4l_QFGDhg9`, IMPLEMENTATION_PLAN.docx
   `1S02kKuUFiBYa_AXtH2qfk78X4Hl9pCI8`). Each file carries a sync note
   marking the 2026-11-29 version superseded; the old versions remain in
   Drive revision history (2 revisions each, verified). Post-update
   download-back was byte-identical for all four (coordinator independently
   re-downloaded PROJECT_BOOK.md: 35,507 B, MD5
   `dbebeb7d02646c2887fff9739b9585e2`).
4. For R3 the sync note was absorbed into the repository Markdown and the
   DOCX twins committed beside them (commit `6f8d3db`), so the archive, the
   repository and Drive carry byte-identical specification files; the R3
   Drive archive re-syncs the four formal files to the frozen bytes.

Evidence: `~/workspace/p049-establishment/r2-fix-evidence/spec_sync_evidence.md`
(pre/post sizes and MD5s, diffs, read-back and revision checks) and
`r2-fix-evidence/spec-sync/` (converter, downloads, read-backs).
