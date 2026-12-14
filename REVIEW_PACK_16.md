# Review Pack 16

## `tests/integration/test_fix_r1_04l_url.py`
```
"""FIX-R1-04l: post-reference cue extents and deferral-site coverage.

Regression matrix converted from the 04k re-confirmer corpora
(confirm04k_probes.json + confirm04k_supplement.json, 203 records),
plus 04l adversarial matrices for Family U (no-operator cue with a
``://`` reference as first operand and a spaced tail outside the
reference) and executed coverage tests for every deferral site in
r1-fix-evidence/fix04l_audits.md. Every audit claim whose scope
includes operator and no-operator forms cites tests spanning both
forms and operand positions before, between, and after reference
tokens.

All fake values are neutral (no credential substring). CRED
assertions run against reader views of the exported JSON
(percent-decode, HTML-unescape, tag-strip, invisible-strip, NFKC),
matching the confirmer method. RESIDUAL records pin documented
residuals B/D, structural closers, and the
unindented-newline boundary exactly as documented in
docs/KNOWN_LIMITATIONS.md.
"""

import html
import json
import re
import unicodedata
import urllib.parse
from pathlib import Path

import pytest

from basismatch.io import build_report, load_bundle, report_to_json, run_audit, run_audit_data

REPO = Path(__file__).resolve().parents[2]
NV = "Zx9Qw8Er7Ty6Ui5"
NV2 = "Qw8Er7Ty6Ui5Zx9"
SV = "x9y8z7w6"
FAKES = (NV, NV2, SV)
MARKER = "[redacted-path]"
URL = "https://x.test/"

_preset = REPO / "examples" / "BM-F"
RETURNS = (_preset / "returns.csv").read_text(encoding="utf-8")
CONTRACT_TEXT = (_preset / "contract.json").read_text(encoding="utf-8")


def _reader_views(rendered: str) -> list[str]:
    views = [rendered]
    cur = rendered
    for _ in range(8):
        nxt = urllib.parse.unquote(cur)
        if nxt == cur:
            break
        views.append(nxt)
        cur = nxt
    unescaped = html.unescape(rendered)
    views.append(unescaped)
    tagstripped = re.sub(r"<[^>]*>", "", unescaped)
    views.append(tagstripped)

    def strip_invisible(text: str) -> str:
        return "".join(
            c for c in text
            if unicodedata.category(c) not in ("Cf", "Mn", "Me", "Cc", "Cn", "Co")
            and c not in "\u2800\ufffc\u00ad\u180e\ufe0f"
        )

    views.append(strip_invisible(unescaped))
    views.append(unicodedata.normalize("NFKC", strip_invisible(tagstripped)))
    views.append(unicodedata.normalize("NFKC", strip_invisible(re.sub(r"<[^>]*>", "", html.unescape(cur)))))
    return views


def _leaked(rendered: str) -> bool:
    return any(fake in view for view in _reader_views(rendered) for fake in FAKES)


def _render(shape: str, field: str = "label") -> tuple[str, str]:
    contract = json.loads(CONTRACT_TEXT)
    if field == "benchmark":
        contract["series"]["benchmark"]["label"] = shape
        _, report, _ = run_audit_data(RETURNS, json.dumps(contract))
        return report["contracts"]["benchmark"]["label"], report_to_json(report)
    contract["series"]["strategy"][field] = shape
    _, report, _ = run_audit_data(RETURNS, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


def _render_placement(shape: str, field: str) -> str:
    if field == "methodology+label+source":
        contract = json.loads(CONTRACT_TEXT)
        contract["series"]["strategy"].update(
            label=shape, source_name=shape, methodology_url=shape
        )
        _, report, _ = run_audit(RETURNS, json.dumps(contract))
        return report_to_json(report)
    if field == "warnings":
        result, _, _ = run_audit(RETURNS, CONTRACT_TEXT)
        result.warnings = [shape]
        report = build_report(load_bundle(RETURNS, CONTRACT_TEXT), result, None)
        return report_to_json(report)
    if field == "failure-echo":
        contract = json.loads(CONTRACT_TEXT)
        contract["series"]["strategy"]["label"] = shape
        contract["series"]["strategy"]["currency"] = "ZZZ"
        _, report, _ = run_audit_data(RETURNS, json.dumps(contract))
        return report_to_json(report)
    raise AssertionError(field)


def _assert_masks(shape: str, field: str = "label") -> str:
    exported, rendered = _render(shape, field)
    assert not _leaked(rendered), shape
    return exported


def _assert_exported(shape: str, expected: str, field: str = "label") -> None:
    exported, rendered = _render(shape, field)
    assert exported == expected, shape
    if expected != shape and not any(fake in expected for fake in FAKES):
        assert not _leaked(rendered), shape


# DOCCHECK expectations after 04l: "mask" (no fake survives),
# "preserve" (byte-identical), or an exact exported string.
DOCCHECK_EXPECTED = {
    "a-op-closer-mid": "mask",
    "a-semi-closer": "mask",
    "a-scheme-mismatch": "mask",
    "b-guillemet": "mask",
    "b-quote-newline": "mask",
    "c-path-bare": "mask",
    "c-path-structured": "mask",
    "c-path-dotfile2": "mask",
    # Family U fixed: the tail masks, the reference token stays
    # exactly as the URL layer leaves it.
    "c-url-first": "password https://x.test/ [redacted-path]",
    # FIX-R2-02 masks the credential-shaped segment within the reference.
    "c-url-path-opaque": "password correct https://x.test/[redacted-path]",
    "e-scheme-closer-cue": "mask",
    "e-cue-closer-scheme": "mask",
    "f-started-unknown": "mask",
    "f-started-unknown2": "mask",
    "f-semi-pair": "mask",
    "f-comma-pair": "mask",
    "f-op-report": "mask",
    "f-op-scheme-report": "mask",
    "f-marker-report": "mask",
    "f-record-report": "mask",
    "f-record-quoted": "mask",
    # Bare opaque tokens without a cue or assignment structure are
    # preserved by design.
    "f-angle-bare": "preserve",
    "f-angle-plain": "mask",
    "f-angle-attached": "mask",
    "f-angle-reach": "mask",
    "h-scheme-quoted-plain": "mask",
    "h-token-quoted-plain": "mask",
    "h-quoted-sentence": "preserve",
    "h-empty-only": "preserve",
    "u-url-www": "mask",
    "u-url-relative": "mask",
    "u-bare": "preserve",
    "u-bare-first": "preserve",
    "u-bare-angle": "preserve",
    "u-bare-paren": "preserve",
    "u-bare-quoted": "preserve",
    "u-path-token-reset": "mask",
    "u-path-pw-help": "mask",
    "u-path-home-pw": "mask",
}

# KEEP records whose exported form masks path-like prose wholesale
# (pre-existing path redaction; confirmer CHECK, judged
# over-redaction in the privacy-safe direction).
KEEP_EXPECTED = {
    "c-path-prose": "see [redacted-path]",
    "u-path-plain": "see [redacted-path]",
}

# RESIDUAL records that mask through the path layer despite the
# bare-path residual wording for URL path segments.
RESIDUAL_EXPECTED = {
    "h-resid-barepath": "see [redacted-path]",
}

RECORDS = [
    ('a-paren-qual', 'CRED', 'label', 'password (correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-mismatch', 'CRED', 'label', 'password [correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-mismatch2', 'CRED', 'label', 'password (correct] Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-first', 'CRED', 'label', 'password ) Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-mid', 'CRED', 'label', 'password correct } Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-bracket', 'CRED', 'label', 'password correct] Zx9Qw8Er7Ty6Ui5'),
    ('a-nested-qual', 'CRED', 'label', 'password ((correct)) Zx9Qw8Er7Ty6Ui5'),
    ('a-opaque-inside', 'CRED', 'label', 'password (correct Zx9Qw8Er7Ty6Ui5) report'),
    ('a-opaque-nested', 'CRED', 'label', 'password (correct (Zx9Qw8Er7Ty6Ui5))'),
    ('a-closer-opaque-closer', 'CRED', 'label', 'password correct) (Zx9Qw8Er7Ty6Ui5'),
    ('a-double-closer', 'CRED', 'label', 'password ) ( Zx9Qw8Er7Ty6Ui5'),
    ('a-bracket-qual', 'CRED', 'label', 'password [correct] Zx9Qw8Er7Ty6Ui5'),
    ('a-brace-qual', 'CRED', 'label', 'password {correct} Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-in-quote', 'CRED', 'label', 'password "a)b" Zx9Qw8Er7Ty6Ui5'),
    ('a-opener-in-quote', 'CRED', 'label', 'password "a(b" Zx9Qw8Er7Ty6Ui5'),
    ('a-op-closer', 'CRED', 'label', 'password: (correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-op-closer-mid', 'DOCCHECK', 'label', 'password: correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-semi-closer', 'DOCCHECK', 'label', 'password; correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-scheme-paren', 'CRED', 'label', 'Basic (correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-scheme-mismatch', 'DOCCHECK', 'label', 'Basic [correct) Zx9Qw8Er7Ty6Ui5'),
    ('a-scheme-closer', 'RESIDUAL', 'label', 'Basic correct) Zx9Qw8Er7Ty6Ui5'),
    ('b-empty-dq', 'CRED', 'label', 'password "" Zx9Qw8Er7Ty6Ui5'),
    ('b-empty-sq', 'CRED', 'label', "password '' Zx9Qw8Er7Ty6Ui5"),
    ('b-plain-dq', 'CRED', 'label', 'password "correct" Zx9Qw8Er7Ty6Ui5'),
    ('b-plain-sq', 'CRED', 'label', "password 'correct' Zx9Qw8Er7Ty6Ui5"),
    ('b-plain-multi', 'CRED', 'label', 'password "a b c" Zx9Qw8Er7Ty6Ui5'),
    ('b-opaque-inside', 'CRED', 'label', 'password "correct Zx9Qw8Er7Ty6Ui5"'),
    ('b-curly', 'CRED', 'label', 'password “correct” Zx9Qw8Er7Ty6Ui5'),
    ('b-curly-sq', 'CRED', 'label', 'password ‘correct’ Zx9Qw8Er7Ty6Ui5'),
    ('b-backtick', 'CRED', 'label', 'password `correct` Zx9Qw8Er7Ty6Ui5'),
    ('b-backtick-opaque', 'CRED', 'label', 'password `Zx9Qw8Er7Ty6Ui5`'),
    ('b-guillemet', 'DOCCHECK', 'label', 'password «correct» Zx9Qw8Er7Ty6Ui5'),
    ('b-unterm', 'CRED', 'label', 'password "correct Zx9Qw8Er7Ty6Ui5'),
    ('b-unterm-sq', 'CRED', 'label', "password 'correct Zx9Qw8Er7Ty6Ui5"),
    ('b-unterm-attached', 'CRED', 'label', 'token="abc Zx9Qw8Er7Ty6Ui5'),
    ('b-escaped', 'CRED', 'label', 'password "corr\\"ect" Zx9Qw8Er7Ty6Ui5'),
    ('b-escaped-close', 'CRED', 'label', 'password "correct\\" Zx9Qw8Er7Ty6Ui5'),
    ('b-quote-newline', 'DOCCHECK', 'label', 'password "correct\nZx9Qw8Er7Ty6Ui5"'),
    ('b-quote-indent', 'CRED', 'label', 'password "correct\n  Zx9Qw8Er7Ty6Ui5"'),
    ('b-attached-empty', 'CRED', 'label', 'token="" Zx9Qw8Er7Ty6Ui5'),
    ('b-attached-empty-sq', 'CRED', 'label', "token='' Zx9Qw8Er7Ty6Ui5"),
    ('b-op-empty', 'CRED', 'label', 'password: "" Zx9Qw8Er7Ty6Ui5'),
    ('b-op-plain', 'CRED', 'label', 'password: "correct" Zx9Qw8Er7Ty6Ui5'),
    ('b-op-attached', 'CRED', 'label', 'password:"correct" Zx9Qw8Er7Ty6Ui5'),
    ('b-nested-sq-in-dq', 'CRED', 'label', 'password "\'correct\'" Zx9Qw8Er7Ty6Ui5'),
    ('b-nested-dq-in-sq', 'CRED', 'label', 'password \'"correct"\' Zx9Qw8Er7Ty6Ui5'),
    ('b-glued-empty', 'CRED', 'label', 'password ""correct"" Zx9Qw8Er7Ty6Ui5'),
    ('b-attached-tail', 'CRED', 'label', 'password "correct"Zx9Qw8Er7Ty6Ui5'),
    ('b-glued-open', 'CRED', 'label', 'password correct"Zx9Qw8Er7Ty6Ui5"'),
    ('b-quote-closer', 'CRED', 'label', 'password "correct") Zx9Qw8Er7Ty6Ui5'),
    ('b-paren-quote', 'CRED', 'label', 'password ("correct") Zx9Qw8Er7Ty6Ui5'),
    ('b-quote-spaced-closer', 'CRED', 'label', 'password "correct" ) Zx9Qw8Er7Ty6Ui5'),
    ('b-semi-quote', 'CRED', 'label', 'password; "correct" Zx9Qw8Er7Ty6Ui5'),
    ('b-comma-quote', 'CRED', 'label', 'password, "correct" Zx9Qw8Er7Ty6Ui5'),
    ('b-scheme-plain-q', 'CRED', 'label', 'Basic "correct" Zx9Qw8Er7Ty6Ui5'),
    ('b-scheme-empty-q', 'CRED', 'label', 'Basic "" Zx9Qw8Er7Ty6Ui5'),
    ('b-dot-quoted', 'CRED', 'label', 'password "a.b" Zx9Qw8Er7Ty6Ui5'),
    ('b-dot-quoted-mid', 'CRED', 'label', 'password correct "a.b" Zx9Qw8Er7Ty6Ui5'),
    ('b-apos-quote', 'CRED', 'label', 'password don\'t "correct" Zx9Qw8Er7Ty6Ui5'),
    ('c-path-assign', 'CRED', 'label', 'see /x/password/foo=Zx9Qw8Er7Ty6Ui5 end'),
    ('c-path-cue-assign', 'CRED', 'label', 'see /x/token=Zx9Qw8Er7Ty6Ui5 end'),
    ('c-path-bare', 'DOCCHECK', 'label', 'see /x/password/Zx9Qw8Er7Ty6Ui5 end'),
    ('c-path-structured', 'DOCCHECK', 'label', 'see /x/password/Correct/Zx9Qw8Er7Ty6Ui5 end'),
    ('c-path-dotfile', 'CRED', 'label', 'password report.pdf Zx9Qw8Er7Ty6Ui5'),
    ('c-path-dotfile2', 'DOCCHECK', 'label', 'see /x/password/report.pdf Zx9Qw8Er7Ty6Ui5'),
    ('c-path-prose', 'KEEP', 'label', 'see /x/password/reset end'),
    ('c-url-after', 'CRED', 'label', 'password Zx9Qw8Er7Ty6Ui5 https://x.test/'),
    ('c-url-plain-after', 'CRED', 'label', 'password correct Zx9Qw8Er7Ty6Ui5 https://x.test/'),
    ('c-url-first', 'DOCCHECK', 'label', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('c-url-path-opaque', 'DOCCHECK', 'label', 'password correct https://x.test/Zx9Qw8Er7Ty6Ui5'),
    ('d-zw-cue', 'CRED', 'label', 'pass\u200bword correct Zx9Qw8Er7Ty6Ui5'),
    ('d-zw-gap', 'CRED', 'label', 'password\u200bcorrect Zx9Qw8Er7Ty6Ui5'),
    ('d-zw-glued-opaque', 'CRED', 'label', 'password correct\u200bZx9Qw8Er7Ty6Ui5'),
    ('d-zw-dense-cue', 'CRED', 'label', 'p\u200ba\u200bs\u200bs\u200bw\u200bo\u200br\u200bd correct Zx9Qw8Er7Ty6Ui5'),
    ('d-zw-dense-word', 'CRED', 'label', 'password c\u200bo\u200br\u200br\u200be\u200bc\u200bt Zx9Qw8Er7Ty6Ui5'),
    ('d-markup-cue', 'CRED', 'label', 'pass<b>word</b> correct Zx9Qw8Er7Ty6Ui5'),
    ('d-markup-word', 'CRED', 'label', 'password <b>correct</b> Zx9Qw8Er7Ty6Ui5'),
    ('d-markup-cue2', 'CRED', 'label', '<b>password</b> correct Zx9Qw8Er7Ty6Ui5'),
    ('d-markup-opaque', 'CRED', 'label', 'password correct <b>Zx9Qw8Er7Ty6Ui5</b>'),
    ('d-entity-space', 'CRED', 'label', 'password correct&#32;Zx9Qw8Er7Ty6Ui5'),
    ('d-encoded-quotes', 'CRED', 'label', 'password correct %22Zx9Qw8Er7Ty6Ui5%22'),
    ('d-glued-attached', 'CRED', 'label', 'token\u200b=\u200b"abc" Zx9Qw8Er7Ty6Ui5'),
    ('d-zw-quote', 'CRED', 'label', 'password\u200b"correct" Zx9Qw8Er7Ty6Ui5'),
    ('d-markup-dense', 'CRED', 'label', 'password <i>correct</i> <b>Zx9Qw8Er7Ty6Ui5</b> report'),
    ('e-scheme-then-cue', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 password correct Qw8Er7Ty6Ui5Zx9'),
    ('e-cue-then-scheme', 'CRED', 'label', 'password correct Zx9Qw8Er7Ty6Ui5 Basic correct Qw8Er7Ty6Ui5Zx9'),
    ('e-assign-then-cue', 'CRED', 'label', 'token=abc password correct Zx9Qw8Er7Ty6Ui5'),
    ('e-scheme-closer-cue', 'DOCCHECK', 'label', 'Basic correct) Zx9Qw8Er7Ty6Ui5 password correct) Qw8Er7Ty6Ui5Zx9'),
    ('e-cue-closer-scheme', 'DOCCHECK', 'label', 'password correct) Zx9Qw8Er7Ty6Ui5 Basic correct) Qw8Er7Ty6Ui5Zx9'),
    ('e-record-then-cue', 'CRED', 'label', 'Authorization: Basic correct Zx9Qw8Er7Ty6Ui5 password correct Qw8Er7Ty6Ui5Zx9'),
    ('e-quoted-shared', 'CRED', 'label', 'password "correct" Zx9Qw8Er7Ty6Ui5 Basic "correct" Qw8Er7Ty6Ui5Zx9'),
    ('e-marker-shared', 'CRED', 'label', 'Basic [redacted-path] Zx9Qw8Er7Ty6Ui5 password correct Qw8Er7Ty6Ui5Zx9'),
    ('e-triple-mode', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 token=abc password correct Qw8Er7Ty6Ui5Zx9'),
    ('f-started-unknown', 'DOCCHECK', 'label', 'Basic: foo=Zx9Qw8Er7Ty6Ui5 report'),
    ('f-started-unknown2', 'DOCCHECK', 'label', 'Basic: foo=abc Zx9Qw8Er7Ty6Ui5 report'),
    ('f-semi-pair', 'DOCCHECK', 'label', 'token;Zx9Qw8Er7Ty6Ui5 report'),
    ('f-comma-pair', 'DOCCHECK', 'label', 'token,Zx9Qw8Er7Ty6Ui5 report'),
    ('f-op-report', 'DOCCHECK', 'label', 'password: Zx9Qw8Er7Ty6Ui5 report'),
    ('f-op-scheme-report', 'DOCCHECK', 'label', 'Basic: correct Zx9Qw8Er7Ty6Ui5 report'),
    ('f-noop-report', 'DOCMASK', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 report'),
    ('f-marker-report', 'DOCCHECK', 'label', 'token [redacted-path] Zx9Qw8Er7Ty6Ui5 report'),
    ('f-record-report', 'DOCCHECK', 'label', 'Authorization: Digest username=x, response=Zx9Qw8Er7Ty6Ui5 report'),
    ('f-record-quoted', 'DOCCHECK', 'label', 'Authorization: Digest username="x", response="Zx9Qw8Er7Ty6Ui5" report'),
    ('f-angle-bare', 'DOCCHECK', 'label', '<Zx9Qw8Er7Ty6Ui5> report'),
    ('f-angle-plain', 'DOCCHECK', 'label', 'token <abc> report more prose'),
    ('f-angle-opaque', 'CRED', 'label', 'token <Zx9Qw8Er7Ty6Ui5> report'),
    ('f-angle-attached', 'DOCCHECK', 'label', 'token=<abc> report'),
    ('f-angle-cue', 'CRED', 'label', 'password <correct> Zx9Qw8Er7Ty6Ui5'),
    ('f-angle-tail', 'CRED', 'label', 'token <abc> Zx9Qw8Er7Ty6Ui5 report'),
    ('f-angle-scheme', 'CRED', 'label', 'Basic <correct> Zx9Qw8Er7Ty6Ui5'),
    ('f-angle-reach', 'DOCCHECK', 'label', 'token <abc> one two three four five six'),
    ('g-marker-mid-cue', 'CRED', 'label', 'password correct [redacted-path] Zx9Qw8Er7Ty6Ui5'),
    ('g-marker-mid-scheme', 'CRED', 'label', 'Basic correct [redacted-path] Zx9Qw8Er7Ty6Ui5'),
    ('g-marker-quote', 'CRED', 'label', 'password [redacted-path] "correct" Zx9Qw8Er7Ty6Ui5'),
    ('g-assign-last-quote', 'CRED', 'label', 'password correct foo="Zx9Qw8Er7Ty6Ui5"'),
    ('g-assign-last-quote-scheme', 'CRED', 'label', 'Basic correct foo="Zx9Qw8Er7Ty6Ui5"'),
    ('g-assign-last-sq', 'CRED', 'label', "password correct foo='Zx9Qw8Er7Ty6Ui5'"),
    ('g-qual-quoted', 'CRED', 'label', 'Basic ("a") correct Zx9Qw8Er7Ty6Ui5'),
    ('g-qual-opaque', 'CRED', 'label', 'Basic (Zx9Qw8Er7Ty6Ui5) correct Qw8Er7Ty6Ui5Zx9'),
    ('g-qual-opaque2', 'CRED', 'label', 'Basic (a) (Zx9Qw8Er7Ty6Ui5) correct Qw8Er7Ty6Ui5Zx9'),
    ('g-unknownhead', 'CRED', 'label', 'Basic: foo=abc Zx9Qw8Er7Ty6Ui5'),
    ('g-unknownhead-token', 'CRED', 'label', 'Token: foo=abc Zx9Qw8Er7Ty6Ui5'),
    ('g-publichead-assigned', 'CRED', 'label', 'Basic: page=2 Zx9Qw8Er7Ty6Ui5'),
    ('g-delim-double-colon', 'CRED', 'label', 'Basic:: Zx9Qw8Er7Ty6Ui5'),
    ('g-delim-assign', 'CRED', 'label', 'Basic := Zx9Qw8Er7Ty6Ui5'),
    ('g-delim-arrow', 'CRED', 'label', 'Basic => Zx9Qw8Er7Ty6Ui5'),
    ('g-delim-dasharrow', 'CRED', 'label', 'Basic -> Zx9Qw8Er7Ty6Ui5'),
    ('g-gate-year', 'CRED', 'label', 'year=2024 correct Zx9Qw8Er7Ty6Ui5'),
    ('g-gate-sort', 'CRED', 'label', 'sort=asc correct Zx9Qw8Er7Ty6Ui5'),
    ('g-qual-newline', 'CRED', 'label', 'Basic (correct\nZx9Qw8Er7Ty6Ui5'),
    ('g-qual-newline-cue', 'CRED', 'label', 'password (correct\nZx9Qw8Er7Ty6Ui5'),
    ('g-record-basic-quote', 'CRED', 'label', 'Authorization: Basic "correct" Zx9Qw8Er7Ty6Ui5'),
    ('h-token-valid', 'KEEP', 'label', 'my token is valid'),
    ('h-pw-correct', 'KEEP', 'label', 'the password is correct'),
    ('h-basic-plan', 'KEEP', 'label', 'the basic plan is active'),
    ('h-quoted-prose', 'KEEP', 'label', 'she said "hello" today'),
    ('h-pw-quoted-plain', 'KEEP', 'label', 'the password is "correct" today'),
    ('h-pw-passphrase', 'KEEP', 'label', 'password "correct horse"'),
    ('h-scheme-quoted-plain', 'DOCCHECK', 'label', 'Basic "correct horse" battery'),
    ('h-token-quoted-plain', 'DOCCHECK', 'label', 'token "valid" report'),
    ('h-quoted-sentence', 'DOCCHECK', 'label', 'she said "the password is correct" today'),
    ('h-empty-only', 'DOCCHECK', 'label', 'password "" report'),
    ('h-resid-b', 'RESIDUAL', 'label', 'token = correct #x Zx9Qw8Er7Ty6Ui5'),
    ('h-resid-c', 'CRED', 'label', 'lang=Zx9Qw8Er7Ty6Ui5'),  # FIX-R2-02: public scalar gate
    ('h-resid-d', 'RESIDUAL', 'label', 'token=abc Zx9Qw8Er7Ty6Ui5'),
    ('h-resid-newline', 'RESIDUAL', 'label', 'password correct\nZx9Qw8Er7Ty6Ui5'),
    ('h-resid-barepath', 'RESIDUAL', 'label', 'see /x/token/Zx9Qw8Er7Ty6Ui5 end'),
    ('x-a1:fields', 'CRED', 'methodology+label+source', 'password [correct) Zx9Qw8Er7Ty6Ui5'),
    ('x-a1:warnings', 'CRED', 'warnings', 'password [correct) Zx9Qw8Er7Ty6Ui5'),
    ('x-a1:failure', 'CRED', 'failure-echo', 'password [correct) Zx9Qw8Er7Ty6Ui5'),
    ('x-b1:fields', 'CRED', 'methodology+label+source', 'password "correct" Zx9Qw8Er7Ty6Ui5'),
    ('x-b1:warnings', 'CRED', 'warnings', 'password "correct" Zx9Qw8Er7Ty6Ui5'),
    ('x-b1:failure', 'CRED', 'failure-echo', 'password "correct" Zx9Qw8Er7Ty6Ui5'),
    ('x-b2:fields', 'CRED', 'methodology+label+source', 'token="" Zx9Qw8Er7Ty6Ui5'),
    ('x-b2:warnings', 'CRED', 'warnings', 'token="" Zx9Qw8Er7Ty6Ui5'),
    ('x-b2:failure', 'CRED', 'failure-echo', 'token="" Zx9Qw8Er7Ty6Ui5'),
    ('x-d1:fields', 'CRED', 'methodology+label+source', 'pass\u200bword correct Zx9Qw8Er7Ty6Ui5'),
    ('x-d1:warnings', 'CRED', 'warnings', 'pass\u200bword correct Zx9Qw8Er7Ty6Ui5'),
    ('x-d1:failure', 'CRED', 'failure-echo', 'pass\u200bword correct Zx9Qw8Er7Ty6Ui5'),
    ('x-e1:fields', 'CRED', 'methodology+label+source', 'Basic correct Zx9Qw8Er7Ty6Ui5 password correct Qw8Er7Ty6Ui5Zx9'),
    ('x-e1:warnings', 'CRED', 'warnings', 'Basic correct Zx9Qw8Er7Ty6Ui5 password correct Qw8Er7Ty6Ui5Zx9'),
    ('x-e1:failure', 'CRED', 'failure-echo', 'Basic correct Zx9Qw8Er7Ty6Ui5 password correct Qw8Er7Ty6Ui5Zx9'),
    ('x-g1:fields', 'CRED', 'methodology+label+source', 'password correct foo="Zx9Qw8Er7Ty6Ui5"'),
    ('x-g1:warnings', 'CRED', 'warnings', 'password correct foo="Zx9Qw8Er7Ty6Ui5"'),
    ('x-g1:failure', 'CRED', 'failure-echo', 'password correct foo="Zx9Qw8Er7Ty6Ui5"'),
    ('x-a1-benchmark', 'CRED', 'benchmark', 'password [correct) Zx9Qw8Er7Ty6Ui5'),
    ('x-b1-fx', 'CRED', 'fx_fixing', 'password "correct" Zx9Qw8Er7Ty6Ui5'),
    ('x-b2-cal', 'CRED', 'calendar_id', 'token="" Zx9Qw8Er7Ty6Ui5'),
    ('x-d1-source', 'CRED', 'source_name', 'pass\u200bword correct Zx9Qw8Er7Ty6Ui5'),
    ('x-g1-url', 'CRED', 'methodology_url', 'password correct foo="Zx9Qw8Er7Ty6Ui5"'),
    ('u-url-nv', 'CRED', 'label', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-plain-nv', 'CRED', 'label', 'password https://x.test/ correct Zx9Qw8Er7Ty6Ui5'),
    ('u-url-nv-report', 'CRED', 'label', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5 report'),
    ('u-url-token', 'CRED', 'label', 'token https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-secret', 'CRED', 'label', 'secret https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-scheme', 'CRED', 'label', 'Basic https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-ftp', 'CRED', 'label', 'password ftp://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-path', 'CRED', 'label', 'password https://x.test/path Zx9Qw8Er7Ty6Ui5'),
    ('u-url-query', 'CRED', 'label', 'password https://x.test/?a=1 Zx9Qw8Er7Ty6Ui5'),
    ('u-url-two', 'CRED', 'label', 'password https://x.test/ Qw8Er7Ty6Ui5Zx9 Zx9Qw8Er7Ty6Ui5'),
    ('u-url-quoted', 'CRED', 'label', 'password https://x.test/ "Zx9Qw8Er7Ty6Ui5"'),
    ('u-url-cap', 'CRED', 'label', 'password https://x.test/ Correct Zx9Qw8Er7Ty6Ui5'),
    ('u-url-op-control', 'CRED', 'label', 'password: https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-param', 'CRED', 'label', 'password https://x.test/?token=Zx9Qw8Er7Ty6Ui5'),
    ('u-url-nv-first', 'CRED', 'label', 'password Zx9Qw8Er7Ty6Ui5 https://x.test/'),
    ('u-url-mid-plain', 'CRED', 'label', 'password correct https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('u-url-www', 'DOCCHECK', 'label', 'password www.x.test Zx9Qw8Er7Ty6Ui5'),
    ('u-url-relative', 'DOCCHECK', 'label', 'password /x/y Zx9Qw8Er7Ty6Ui5'),
    ('u-bare', 'DOCCHECK', 'label', 'hello Zx9Qw8Er7Ty6Ui5 world'),
    ('u-bare-first', 'DOCCHECK', 'label', 'Zx9Qw8Er7Ty6Ui5 report'),
    ('u-bare-angle', 'DOCCHECK', 'label', '<Zx9Qw8Er7Ty6Ui5> report'),
    ('u-bare-paren', 'DOCCHECK', 'label', '(Zx9Qw8Er7Ty6Ui5) report'),
    ('u-bare-quoted', 'DOCCHECK', 'label', '"Zx9Qw8Er7Ty6Ui5" report'),
    ('u-path-token-reset', 'DOCCHECK', 'label', 'see /x/token/reset end'),
    ('u-path-pw-help', 'DOCCHECK', 'label', 'see /x/password/help end'),
    ('u-path-home-pw', 'DOCCHECK', 'label', 'see /home/password file'),
    ('u-path-plain', 'KEEP', 'label', 'see /x/report/file end'),
    ('u-path-pw-nv', 'CRED', 'label', 'see /home/password Zx9Qw8Er7Ty6Ui5'),
    ('x-u1:fields', 'CRED', 'methodology+label+source', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('x-u1:warnings', 'CRED', 'warnings', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('x-u1:failure', 'CRED', 'failure-echo', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('x-u1-benchmark', 'CRED', 'benchmark', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('x-u1-fx', 'CRED', 'fx_fixing', 'password https://x.test/ Zx9Qw8Er7Ty6Ui5'),
]


@pytest.mark.parametrize(
    "pid,category,field,shape", RECORDS, ids=[r[0] for r in RECORDS]
)
def test_confirm04k_record(pid, category, field, shape):
    if field in ("methodology+label+source", "warnings", "failure-echo"):
        assert not _leaked(_render_placement(shape, field)), pid
        return
    exported, rendered = _render(shape, field)
    if category in ("CRED", "DOCMASK"):
        assert not _leaked(rendered), pid
    elif category == "KEEP":
        assert exported == KEEP_EXPECTED.get(pid, shape), pid
    elif category == "RESIDUAL":
        if pid in RESIDUAL_EXPECTED:
            assert exported == RESIDUAL_EXPECTED[pid], pid
        else:
            assert _leaked(rendered), pid
    elif category == "DOCCHECK":
        expected = DOCCHECK_EXPECTED[pid]
        if expected == "mask":
            assert not _leaked(rendered), pid
        elif expected == "preserve":
            assert exported == shape, pid
        else:
            assert exported == expected, pid
    else:  # pragma: no cover
        raise AssertionError(category)


# --- Operand-kind matrix -------------------------------------------------
# Structured kinds set the structured end; qualifier kinds
# (plain-content quoted/wrapped operands and empty quotes) keep
# the operand pending without setting it. The Family U matrices
# below place every kind after a reference token, between two
# reference tokens, and before a reference token, in operator and
# no-operator cue forms.
STRUCTURED_KINDS = {
    "numeric": "2024",
    "mixed-case": "Correct",
    "dot-bearing": "a.b",
    "opaque": SV,
    "quoted-double-opaque": f'"{NV}"',
    "quoted-single-opaque": f"'{NV}'",
    "paren-opaque": f"({NV})",
    "bracket-opaque": f"[{NV}]",
    "brace-opaque": "{" + NV + "}",
    "angle-opaque": f"<{NV}>",
    "assignment-credential": f"response={NV}",
    "assignment-unknown": f"foo={NV}",
}
QUALIFIER_KINDS = {
    "plain": "correct",
    "quoted-double-plain": '"horse"',
    "quoted-single-plain": "'horse'",
    "quoted-multiword": '"correct horse"',
    "quoted-empty-double": '""',
    "quoted-empty-single": "''",
    "paren-plain": "(horse)",
    "bracket-plain": "[horse]",
    "brace-plain": "{horse}",
    "angle-plain": "<horse>",
}
ALL_KINDS = {**STRUCTURED_KINDS, **QUALIFIER_KINDS}
PUBLIC_KIND = "page=2"
MARKER_KIND = MARKER


# --- Family U: cue + reference + tail (must mask the tail) ---------------
@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_url_kind_after_reference_masks_tail(kind, operand):
    _assert_masks(f"password {URL} {operand} {NV}")
    _assert_masks(f"secret {URL} {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_url_structured_kind_after_reference_masks(kind, operand):
    exported = _assert_masks(f"password {URL} {operand}")
    if not kind.startswith("assignment"):
        # Assignment-shaped tails merge with the reference token
        # into one span and mask whole (pre-existing token
        # merging); other structured tails mask alone and the
        # reference stays.
        assert URL in exported, kind


@pytest.mark.parametrize("kind,operand", sorted(QUALIFIER_KINDS.items()))
def test_url_qualifier_kind_after_reference_preserved(kind, operand):
    _assert_exported(
        f"password {URL} {operand}", f"password {URL} {operand}",
    )


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_url_structured_kind_trailing_prose_survives(kind, operand):
    exported = _assert_masks(f"password {URL} {operand} report")
    assert exported.endswith("report"), kind
    if not kind.startswith("assignment"):
        assert URL in exported, kind


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_url_kind_between_references_masks_tail(kind, operand):
    _assert_masks(f"password {URL} {operand} https://b.test/ {NV}")
    _assert_masks(f"password https://a.test/ {operand} {URL} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_url_kind_before_reference_masks_tail(kind, operand):
    _assert_masks(f"password {operand} {URL} {NV}")
    _assert_masks(f"password correct {operand} {URL} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_url_structured_before_reference_masks(kind, operand):
    _assert_masks(f"password {operand} {URL}")
    _assert_masks(f"password {operand} {URL} report")


@pytest.mark.parametrize("kind,operand", sorted(QUALIFIER_KINDS.items()))
def test_url_qualifier_before_reference_preserved(kind, operand):
    _assert_exported(
        f"password {operand} {URL} correct",
        f"password {operand} {URL} correct",
    )


def test_url_public_and_marker_kinds():
    _assert_masks(f"password {URL} {PUBLIC_KIND} {NV}")
    _assert_masks(f"password {URL} {NV} {PUBLIC_KIND}")
    _assert_masks(f"password {URL} {MARKER_KIND} {NV}")
    _assert_masks(f"password {URL} correct {MARKER_KIND} {NV}")
    _assert_exported(f"password {URL} {MARKER_KIND}", f"password {URL} {MARKER_KIND}")
    # A marker with only a plain tail produces no mask, so prose
    # after a masked operand survives the repeat scan.
    _assert_exported(
        f"password {URL} {MARKER_KIND} report",
        f"password {URL} {MARKER_KIND} report",
    )
    _assert_exported(
        f"password {URL} correct {MARKER_KIND} report",
        f"password {URL} {MARKER_KIND} report",
    )
    # A marker followed by a structured operand extends to the
    # piece boundary.
    _assert_exported(
        f"password {URL} {MARKER_KIND} {NV} report",
        f"password {URL} {MARKER_KIND}",
    )


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_url_spacing_matrix(kind, operand):
    _assert_masks(f"password\t{URL} {operand} {NV}")
    _assert_masks(f"password {URL}\t{operand} {NV}")
    _assert_masks(f"password {URL} {operand}\n  {NV}")
    _assert_masks(f"password {URL}\n  {operand} {NV}")


def test_url_family_u_shapes():
    for shape in (
        f"password {URL} {NV}",
        f"password {URL} correct {NV}",
        f"password {URL} {NV} report",
        f"secret {URL} {NV}",
        f"password ftp://x.test/ {NV}",
        f"password {URL}path {NV}",
        f"password {URL}?a=1 {NV}",
        f"password {URL} {NV2} {NV}",
        f'password {URL} "{NV}"',
        f"password {URL} Correct {NV}",
        f"password correct {URL} {NV}",
    ):
        _assert_masks(shape)


def test_url_exact_exported_forms():
    _assert_exported(f"password {URL} {NV}", f"password {URL} {MARKER}")
    _assert_exported(
        f"password {URL} {NV} report", f"password {URL} {MARKER} report",
    )
    _assert_exported(
        f"password {URL} correct {NV} report",
        f"password {URL} {MARKER} report",
    )
    _assert_exported(
        f"password correct {URL} {NV}", f"password correct {URL} {MARKER}",
    )
    _assert_exported(
        f"password https://a.test/ {NV} https://b.test/ {NV2} report",
        f"password https://a.test/ {MARKER} https://b.test/ {MARKER} report",
    )
    _assert_exported(
        f"password {URL} {NV} {PUBLIC_KIND}",
        f"password {URL} {MARKER} {PUBLIC_KIND}",
    )


def test_url_preservation():
    _assert_exported(f"password {URL}", f"password {URL}")
    _assert_exported(f"password {URL} correct", f"password {URL} correct")
    _assert_exported(
        f"password {URL} correct report", f"password {URL} correct report",
    )
    _assert_exported(
        f"password {URL} (correct) report",
        f"password {URL} (correct) report",
    )
    _assert_exported(
        f'password {URL} "correct horse" report',
        f'password {URL} "correct horse" report',
    )
    _assert_exported(f"see {URL} for details", f"see {URL} for details")
    _assert_exported(
        "see https://x.test/?page=2",
        "see https://x.test/?page=2",
    )
    # The public gate judges the full extent after a URL
    # parameter, so prose after the token masks with it
    # (pre-existing gate behavior).
    _assert_exported(
        "see https://x.test/?page=2 for details",
        "see https://x.test/?[redacted-path]",
    )
    # Pre-existing token merging: a cue word directly before a
    # reference carrying assignment structure merges into one
    # span and masks whole (characterization, unchanged in 04l).
    _assert_exported("password https://x.test/?page=2", MARKER)


def test_url_operator_forms():
    # Operator cue values are started values and sweep the tail.
    for shape in (
        f"password: {URL} {NV}",
        f"password:{URL} {NV}",
        f"password= {URL} {NV}",
        f"password = {URL} {NV}",
        f"token= {URL} {NV}",
        f"token={URL} {NV}",
        f"password: correct {URL} {NV}",
        f"password; {URL} {NV}",
        f"password; {URL} correct",
    ):
        _assert_masks(shape)
    # A comma separator starts the pair: the post-reference tail
    # masks through the piece boundary, the reference stays.
    _assert_exported(
        f"password, {URL} {NV} report", f"password, {URL} {MARKER}",
    )
    _assert_exported(f"password, {URL} correct", f"password, {URL} {MARKER}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_url_operator_kind_matrix(kind, operand):
    _assert_masks(f"password: {URL} {operand} {NV}")
    _assert_masks(f"password: {operand} {URL} {NV}")


def test_url_scheme_variants():
    for reference in (
        "https://x.test/",
        "http://x.test/",
        "ftp://x.test/",
        "ws://x.test/",
        "wss://x.test/",
        "file:///etc/passwd",
        "x-custom://x.test/",
        "a://x.test/",
        "HTTPS://X.TEST/",
        "//x.test/",
    ):
        _assert_masks(f"password {reference} {NV}")
        _assert_masks(f"password {reference} correct {NV}")


def test_url_wrappers():
    for shape in (
        f"password ({URL}) {NV}",
        f'password "{URL}" {NV}',
        f"password <{URL}> {NV}",
        f"password ({URL} {NV})",
        f'password "{URL} {NV}"',
        f"password ({URL}){NV}",
        f"password [x]({URL}) {NV}",
        f"password {URL}. {NV}",
        f"password {URL}, {NV}",
        f"password {URL}; {NV}",
        f"password {URL} ) {NV}",
        f"password {URL} ({NV})",
    ):
        _assert_masks(shape)
    _assert_exported(
        f"password ({URL}) {NV}", f"password ({URL}) {MARKER}",
    )
    _assert_exported(
        f'password "{URL}" {NV}', f'password "{URL}" {MARKER}',
    )


def test_url_parameter_composition():
    # Both layers compose: parameters mask in the URL layer and
    # the spaced tail masks in the cue extent.
    _assert_exported(
        f"password {URL}?token={NV} {NV2} report",
        f"password {URL}?{MARKER} {MARKER} report",
    )
    _assert_masks(f"password {URL}?token={NV}&page=2 {NV2}")
    _assert_masks(f"password {URL}#token={NV} {NV2}")
    _assert_masks(f"password {URL};token={NV} {NV2}")
    _assert_masks(f"password https://user:{NV}@x.test/ {NV2}")
    _assert_masks(f"password {URL}?next=https://y.test/?token={NV} {NV2}")
    _assert_masks(f"password {URL}?page=2 {NV}")
    # FIX-R2-02 masks the credential-shaped path segment. The cue masks the tail.
    _assert_exported(
        f"password {URL}{NV} {NV2}", f"password {URL}{MARKER} {MARKER}",
    )


def test_url_placements():
    shape = f"password {URL} {NV}"
    for field in ("methodology+label+source", "warnings", "failure-echo"):
        assert not _leaked(_render_placement(shape, field)), field
    for field in ("benchmark", "fx_fixing", "calendar_id", "source_name", "methodology_url"):
        _assert_masks(shape, field)


# --- Deferral audit matrix ------------------------------------------------
# One test function per deferral site in fix04l_audits.md. Each
# site is exercised in operator and no-operator forms with
# operands before, between, and after the deferred reference.

def test_deferral_cue_url_skip():
    # Site: cue no-operator branch ``://`` skip. The URL layer
    # covers the reference token only; the cue scan retains the
    # post-reference operands.
    _assert_exported(f"password {URL} {NV}", f"password {URL} {MARKER}")
    _assert_masks(f"password correct {URL} {NV}")
    _assert_masks(f"password {NV} {URL}")
    _assert_masks(f"password: {URL} {NV}")
    _assert_masks(f"password {URL} {NV} {URL} {NV2}")
    _assert_exported(f"password {URL} correct", f"password {URL} correct")


def test_deferral_cue_as_scheme():
    # Site: cue token carrying the scheme operator itself.
    _assert_masks(f"password://x.test/ {NV}")
    _assert_masks(f"password://x.test/ correct {NV}")
    _assert_masks(f"password token://x.test/ {NV}")


def test_deferral_path_context_cue():
    # Site: reference-path gap deferral to the URL/path layers.
    _assert_masks(f"https://x.test/password/reset {NV}")
    _assert_masks(f"see https://x.test/password/reset {NV}")
    _assert_masks(f"www.x.test/password/reset {NV}")
    _assert_masks(f"see /x/password/reset {NV}")
    _assert_masks(f"see /x/password/reset {URL} {NV}")
    _assert_masks(f"https://x.test/password/reset correct {NV}")
    # Assignment-shaped path segment: the attached scalar is
    # residual D; a spaced value masks.
    _assert_exported(
        f"see /x/password=abc {NV}", f"see {MARKER} {NV}",
    )
    _assert_masks(f"see /x/password= {NV}")


def test_deferral_cue_inside_reference():
    # Site: cue masks inside a web token deferred to the URL
    # layer; spaced operands after the token are covered by the
    # cue/assignment extents crossing the token boundary.
    _assert_masks(f"https://x.test/?password= {NV}")
    _assert_masks(f"https://x.test/?password correct {NV}")
    _assert_masks(f"https://x.test/?page=2 {NV}")
    _assert_masks(f"https://x.test/#password {NV}")
    # Attached scalar inside the query is residual D.
    _assert_exported(
        f"https://x.test/?password={NV} {NV2}",
        f"https://x.test/?{MARKER} {NV2}",
    )


def test_deferral_assignment_public_gate():
    # Site: public assignment gate and proven-empty deferral. A
    # reference operand never proves the value empty or ended;
    # the gate judges the post-reference tail. A recognized head
    # inside the reference token does not end the extent either:
    # the reference operand is the whole token.
    _assert_masks(f"page= {URL} {NV}")
    _assert_masks(f"page= {URL} correct {NV}")
    _assert_masks(f"page=2 {URL} {NV}")
    _assert_masks(f"page= correct {URL} {NV}")
    _assert_masks(f"token= {URL} {NV}")
    _assert_masks(f"Basic: page=2 {URL} {NV}")
    _assert_masks(f"Basic: foo=abc {URL} {NV}")
    _assert_exported(f"page= {URL} {NV} report", MARKER)
    _assert_masks(f"page={URL}?sig=abc {NV}")
    _assert_masks(f"page= {URL}?sig=abc {NV}")
    _assert_masks(f"token = https://example.test/cb?sig=abc {NV}")
    _assert_masks(f"Basic {URL}?sig=abc {NV}")
    _assert_masks(f"Basic: {URL}?sig=abc {NV}")
    _assert_masks(f"password {URL}?sig=abc {NV}")


def test_deferral_scheme_recognized_head():
    # Site: assigned scheme word with a recognized following
    # assignment, gated by the assignment scan on its full
    # extent including post-reference operands.
    _assert_masks(f"Basic: token={NV} {URL} {NV2}")
    _assert_masks(f"Basic: page=2 {URL} {NV}")
    _assert_masks(f"Basic: token={NV} correct {URL} {NV2}")


def test_deferral_scheme_unknown_head():
    # Site: assigned scheme word with an unknown assignment head
    # opening a reference value.
    _assert_masks(f"Basic: {URL} {NV}")
    _assert_masks(f"Basic: foo=abc {URL} {NV}")
    _assert_masks(f"Basic: correct {URL} {NV}")


def test_deferral_scheme_marker_and_qualifier():
    # Sites: scheme marker-clean skip and qualifier loop with
    # reference operands inside and after qualifier groups.
    _assert_masks(f"Basic {MARKER} {URL} {NV}")
    _assert_masks(f"Basic ({URL}) {NV}")
    _assert_masks(f"Basic (correct {URL} {NV})")
    _assert_masks(f"Basic (correct) {URL} {NV}")
    _assert_masks(f"Basic {URL} {NV}")
    _assert_masks(f"Bearer {URL} {NV}")


def test_deferral_scheme_slash_attached():
    # Site: slash-attached scheme word continuing a bare path;
    # the path layer covers the token and spaced tails mask
    # through the path-context cue extent.
    _assert_masks(f"Basic/{URL} {NV}")
    _assert_masks(f"Basic:/{URL} {NV}")
    _assert_masks(f"x/Basic {NV}")
    _assert_masks(f"see /x/Basic/reset {NV}")


def test_deferral_recognized_head_boundary():
    # Site: following recognized assignment heads bound cue and
    # scheme extents and are gated on their own full extent.
    _assert_exported(
        f"password {URL} {NV} {PUBLIC_KIND}",
        f"password {URL} {MARKER} {PUBLIC_KIND}",
    )
    _assert_masks(f"password {URL} {PUBLIC_KIND} {NV}")
    _assert_masks(f"Basic correct {PUBLIC_KIND} {URL} {NV}")
    _assert_masks(f"password correct {PUBLIC_KIND} {URL} {NV}")


def test_deferral_glued_views():
    # Site: glued-view cue extents bounded by the original-text
    # extent; post-reference operands mask in glued shapes too.
    _assert_masks(f"pass\u200bword {URL} {NV}")
    _assert_masks(f"password {URL} correct\u200b{NV}")
    _assert_masks(f"password <b>{URL}</b> {NV}")
    _assert_masks(f"password {URL} correct&#32;{NV}")
    _assert_masks(f"password {URL} %5Ax9Qw8Er7Ty6Ui5")
    _assert_masks(f"password https%3A//x.test/ {NV}")
    _assert_masks(f"password {URL} \u200b{NV}")
    # FIX-R2-02 checks the bare path segment after removing format characters.
    _assert_exported(f"password {URL}\u200b{NV}", f"password {URL}{MARKER}")


def test_review_scheme_as_reference():
    # Second-opinion review shapes: a scheme word used as the
    # reference scheme, and reference schemes with '+' that the
    # decoded plain view splits. The reference operand is not
    # an attached scalar, and a glued extent whose original
    # value opens with a reference operand owns the tail.
    for scheme in ("Basic", "Bearer", "Digest", "Negotiate", "NTLM"):
        _assert_masks(f"{scheme}://x.test/ {NV}")
    for scheme in ("Basic", "Bearer", "Digest", "Token", "ApiKey"):
        _assert_masks(f"{scheme}:git+ssh://x.test/ {NV}")
        _assert_masks(f"{scheme}=git+ssh://x.test/ {NV}")
    _assert_masks(f"token=//x.test/ {NV}")
    _assert_masks(f"password=//x.test/ {NV}")
    # Attached scalars keep residual D, with or without a
    # following reference token.
    _assert_exported(f"Basic:abc {NV}", f"{MARKER} {NV}")
    _assert_exported(
        f"Basic:abc {URL} {NV}", f"{MARKER} {URL} {NV}",
    )
    _assert_exported(f"token=abc {URL} {NV}", f"{MARKER} {URL} {NV}")


def test_deferral_scheme_delimiter_retry():
    # Site: delimiter-first scheme retry deferring a recognized
    # head to the assignment scan, whose extent (with the
    # residual-D attached-scalar boundary) governs the tail.
    _assert_masks(f"Basic:= page=2 {URL} {NV}")
    _assert_masks(f"Basic --- {URL} {NV}")
    _assert_masks(f"Basic:= token= {NV} {URL} {NV2}")
    # Attached scalar after the deferred head is residual D: the
    # spaced tail after the reference survives.
    _assert_exported(
        f"Basic:= token={NV} {URL} {NV2}",
        f"{MARKER} {MARKER} {URL} {NV2}",
    )


def test_deferral_assignment_peer_and_marker():
    # Sites: assignment scan jump-over peer operators and the
    # marker-clean gate skip, with reference operands in the
    # governed extents.
    _assert_masks(f"token={NV} page=2 {NV2}")
    _assert_masks(f"page=2 token={NV} {NV2}")
    _assert_masks(f"token={MARKER} {URL} {NV}")
    _assert_masks(f"token= {MARKER} {URL} {NV}")
    _assert_masks(f"Basic: {MARKER} {URL} {NV}")
    _assert_masks(f"token: {MARKER} {URL} {NV}")


def test_deferral_opaque_name_fallthrough():
    # Site: opaque cue-name fallthrough deferring to the path
    # and assignment layers. A substring-free plain-text
    # assignment name stays a documented residual; a later
    # structured operand in the cue segment masks.
    _assert_exported("foo=Password123456", "foo=Password123456")
    _assert_masks(f"foo=Password123456 {NV}")
    _assert_masks(f"foo: Password123456 {NV}")
    _assert_exported(
        "see /x/Password123456 end", "see [redacted-path] end",
    )
    _assert_masks(f"Password123456 {NV}")


def test_deferral_attached_wrapped_url_tail():
    # Site: attached wrapped operand extension (Family Q) with a
    # reference operand in the tail.
    _assert_masks(f'token="abc" {URL} {NV}')
    _assert_masks(f"token=(abc) {URL} {NV}")
    _assert_masks(f"token=<abc> {URL} {NV}")


def test_deferral_backstop_web_token():
    # Site: assignment/scheme masks inside a single web token
    # deferred to the URL layer in the before-paths pass; the
    # final pass covers spaced tails after the token.
    _assert_masks(f"see https://x.test/?token={NV} end")
    _assert_masks(f"https://x.test/?page=2 {NV}")
    _assert_masks(f"https://x.test/?password= {NV}")
    _assert_masks(f"password https://x.test/?token={NV} {NV2}", "methodology_url")
    _assert_masks(f"password {URL} {NV}", "methodology_url")


# --- Residuals pinned ------------------------------------------------------

def test_documented_residuals_pinned():
    # B: comment word + tail after the reference survives.
    _assert_exported(
        f"password {URL} #x {NV}", f"password {URL} #x {NV}",
    )
    # FIX-R2-02 masks a path segment joined across a soft newline.
    _assert_exported(f"password {URL}\n{NV}", f"password {URL}{MARKER}")
    # An unindented newline still ends a cue segment after separate prose.
    _assert_exported(
        f"password {URL} correct\n{NV}", f"password {URL} correct\n{NV}",
    )
    # Indented continuation folds and masks.
    _assert_masks(f"password {URL}\n  {NV}")
    # D: attached scalar in the query; the spaced tail survives.
    _assert_exported(
        f"https://x.test/?password={NV} {NV2}",
        f"https://x.test/?{MARKER} {NV2}",
    )
    # D in a path segment and after a deferred scheme head.
    _assert_exported(
        f"https://x.test/token=correct {NV}", f"{MARKER} {NV}",
    )
    _assert_masks(f"https://x.test/token= {NV}")
    # FIX-R2-02 masks credential-shaped segments with or without a spaced tail.
    _assert_exported(f"password {URL}{NV}", f"password {URL}{MARKER}")
    _assert_exported(
        f"password {URL}{NV} {NV2}", f"password {URL}{MARKER} {MARKER}",
    )
    # FIX-R2-02 masks a credential-shaped lang value in text as well as URLs.
    _assert_exported(f"lang={NV}", MARKER)
    _assert_masks(f"password {URL}?lang={NV} {NV2}")


def test_extent_machinery_unit():
    from basismatch.io import _extend_value_extent, _is_reference_head, _is_reference_operand

    assert _is_reference_head("https://x.test/", 0)
    assert not _is_reference_head("token=abc", 0)
    assert _is_reference_operand("https://x.test/")
    assert _is_reference_operand("(https://x.test/)")
    assert not _is_reference_operand("(correct https://x.test/)")
    text = f"{URL} correct {NV} report"
    end = _extend_value_extent(
        text, 0, record=False, public_mode=False, web_operand=False,
        pending=False, stop_at_ordinary=True, cross_closers=True,
        reference_qualifiers=True,
    )
    assert text[:end] == f"{URL} correct {NV}"
    end = _extend_value_extent(
        text, 0, record=False, public_mode=False, web_operand=False,
        pending=False, stop_at_ordinary=True, cross_closers=True,
    )
    assert text[:end] == f"{URL} correct {NV}"
    limited = _extend_value_extent(
        text, 0, record=False, public_mode=False, web_operand=False,
        pending=False, stop_at_ordinary=True, cross_closers=True,
        reference_qualifiers=True, limit=len(URL),
    )
    assert limited == 0
```


## `tests/integration/test_fix_r1_04m_perf.py`
```
"""FIX-R1-04m perf regression: many-reference single-cue segments.

The round-12 confirmer found a pre-existing quadratic in the
redaction export path: a single cue segment holding many URL
references that does not end exactly at a masking opaque scaled
x4 per doubling (n=1000 took ~67s). The fix memoizes the leftward
name walk and the extent machinery, so the shape must stay linear.

Bounds carry wide headroom over measured linear times (~2.5s at
n=2000 on the build VM, min of three runs) so the tests stay
stable on slow runners while still failing on any quadratic
regression (n=2000 would take minutes).
"""
import json
import time
from pathlib import Path

from basismatch.io import report_to_json, run_audit_data

NV = "Zx9Qw8Er7Ty6Ui5"
PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
RETURNS = (PRESET / "returns.csv").read_text(encoding="utf-8")
CONTRACT_TEXT = (PRESET / "contract.json").read_text(encoding="utf-8")


def _export_seconds(shape: str) -> tuple[float, str]:
    contract = json.loads(CONTRACT_TEXT)
    contract["series"]["strategy"]["label"] = shape
    best = float("inf")
    exported = ""
    for _ in range(3):
        start = time.perf_counter()
        _, report, _ = run_audit_data(RETURNS, json.dumps(contract))
        best = min(best, time.perf_counter() - start)
        exported = report_to_json(report)
    return best, exported


def test_many_reference_segment_linear():
    seconds, exported = _export_seconds(
        "password " + "https://a.test/ correct " * 2000 + NV + " report"
    )
    assert NV not in exported
    assert seconds < 8.0


def test_many_reference_segment_scaling():
    small, _ = _export_seconds(
        "password " + "https://a.test/ correct " * 500 + NV + " report"
    )
    large, exported = _export_seconds(
        "password " + "https://a.test/ correct " * 2000 + NV + " report"
    )
    assert NV not in exported
    # Linear scaling is x4 for a 4x input; quadratic would be x16.
    assert large < max(6.0 * small, small + 4.0)


def test_many_reference_segment_no_cue_linear():
    seconds, _ = _export_seconds(
        "https://a.test/ correct " * 2000 + NV + " report"
    )
    assert seconds < 8.0


def test_reference_dense_segment_linear():
    seconds, exported = _export_seconds(
        "password " + "https://x.test/ correct " * 3000 + NV
    )
    assert NV not in exported
    assert seconds < 8.0
```
