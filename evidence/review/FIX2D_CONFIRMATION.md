# FIX-2d independent review

**R-04 is STILL OPEN for sign-off.** This review establishes neither a surviving local path nor closure.

Main HEAD 5a3308b has the same tree as implementation commit 9ff6db0. The review applies [project book §7.3](../../PROJECT_BOOK.md#73-审计报告) and the URL preservation requirement in [R-04](REVIEW_REPORT.md).

## Scope rulings

**Accept byte-for-byte preservation of valid HTTP and HTTPS URL tokens.** Both supplied examples qualify.

- `https://example.org/x,/home/SECRET/y`
- `https://example.org/home/guide/home/SECRET`

The comma and repeated directory names are ordinary URL path content. Editing either can change the resource identified by the URL. A marker within such a URL does not establish disclosure of a local path. This exception ends at the URL token boundary.

**Accept the exclusion of Unicode lookalikes.** U+2044 FRACTION SLASH and U+FF3C FULLWIDTH REVERSE SOLIDUS are ordinary filename characters under the stated POSIX and Windows path rules. Visual resemblance alone does not establish a directory boundary. Revisit this decision if an export stage converts those characters into actual separators.

## Verification

`.venv/bin/python -m pytest -q` passed all 715 tests in 37.44 seconds.

No independent BM-F marker checks were performed on report JSON or normalized CSV. The FIX-2d script was not created. The FIX-2b and FIX-2c standalone scripts and the 8367945 fail-before comparison were not run. The general suite result alone cannot confirm closure.
