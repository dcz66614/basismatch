# Review Pack 15

## `tests/integration/test_fix_r1_04k_cue.py`
```
"""FIX-R1-04k: unified cue/scheme extent rule and quoted operands.

Regression matrix converted from the 04j re-confirmer corpora
(confirm04j_probes.json, 165 records), plus 04k adversarial matrices
for the three 04j blocker families (E cue structured-first tails,
F cue plain-then-quoted operands, Q attached quoted wrapped
operands) and operand-kind matrix tests for every audit site in
r1-fix-evidence/fix04k_audits.md. Every audit claim that mentions
operand kinds cites a matrix test in this file covering the full
operand-kind matrix: plain, numeric, mixed-case, dot-bearing,
opaque, quoted-single, quoted-double, wrapped
paren/bracket/brace/angle, assignment-shaped, and marker operands.

All fake values are neutral (no credential substring). CRED
assertions run against reader views of the exported JSON
(percent-decode, HTML-unescape, tag-strip, invisible-strip, NFKC),
matching the confirmer method. RESIDUAL records pin documented
residuals B/C/D, structural closers, and the unindented-newline
boundary exactly as documented in docs/KNOWN_LIMITATIONS.md.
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


# DOCCHECK expectations after 04k: "mask" (no fake survives),
# "preserve" (byte-identical), or an exact exported string.
DOCCHECK_EXPECTED = {
    # Lowercase-only long token is ordinary under the documented
    # digit/mixed-case/dot definition (observation, not a blocker).
    "b-lower-token": "preserve",
    # Operator-cue masks sweep trailing ordinary prose; the data
    # contract permits ordinary words sharing a masked extent to
    # redact (permitted over-redaction).
    "c-op-tail": "[redacted-path]",
    "c-scheme-op-tail": "[redacted-path]",
    # Slash-attached scheme word continues a bare path (documented).
    "f-slash-attached": "preserve",
    "g-bare-path": "mask",
}

RECORDS = [
    ('a-apos', 'CRED', 'label', "Basic don't Zx9Qw8Er7Ty6Ui5"),
    ('a-apos2', 'CRED', 'label', "Basic o'clock Zx9Qw8Er7Ty6Ui5"),
    ('a-hyph', 'CRED', 'label', 'Basic well-known Zx9Qw8Er7Ty6Ui5'),
    ('a-trailcomma', 'CRED', 'label', 'Basic correct, Zx9Qw8Er7Ty6Ui5'),
    ('a-trailcolon', 'CRED', 'label', 'Basic correct: Zx9Qw8Er7Ty6Ui5'),
    ('a-trailsemi', 'CRED', 'label', 'Basic correct; Zx9Qw8Er7Ty6Ui5'),
    ('a-single', 'CRED', 'label', 'Basic a Zx9Qw8Er7Ty6Ui5'),
    ('a-single2', 'CRED', 'label', 'Basic a b Zx9Qw8Er7Ty6Ui5'),
    ('a-singleU', 'CRED', 'label', 'Basic Z Zx9Qw8Er7Ty6Ui5'),
    ('a-cyr', 'CRED', 'label', 'Basic привет Zx9Qw8Er7Ty6Ui5'),
    ('a-cyrU', 'CRED', 'label', 'Basic ПРИВЕТ Zx9Qw8Er7Ty6Ui5'),
    ('a-cyrM', 'CRED', 'label', 'Basic Привет Zx9Qw8Er7Ty6Ui5'),
    ('a-greek', 'CRED', 'label', 'Basic αλφα Zx9Qw8Er7Ty6Ui5'),
    ('a-greekU', 'CRED', 'label', 'Basic ΑΛΦΑ Zx9Qw8Er7Ty6Ui5'),
    ('a-cjk', 'CRED', 'label', 'Basic 你好 Zx9Qw8Er7Ty6Ui5'),
    ('a-accent', 'CRED', 'label', 'Basic naïve Zx9Qw8Er7Ty6Ui5'),
    ('a-camel', 'CRED', 'label', 'Basic CorrectHorse Zx9Qw8Er7Ty6Ui5'),
    ('a-under', 'CRED', 'label', 'Basic correct_horse Zx9Qw8Er7Ty6Ui5'),
    ('a-dotend', 'CRED', 'label', 'Basic correct. Zx9Qw8Er7Ty6Ui5'),
    ('a-dotlead', 'CRED', 'label', 'Basic .correct Zx9Qw8Er7Ty6Ui5'),
    ('a-dotbare', 'CRED', 'label', 'Basic . Zx9Qw8Er7Ty6Ui5'),
    ('a-longrun', 'CRED', 'label', 'Basic one two three four five six seven eight nine ten eleven twelve Zx9Qw8Er7Ty6Ui5'),
    ('a-frag1', 'CRED', 'label', 'Basic tok Zx9Qw8Er7Ty6Ui5'),
    ('a-frag2', 'CRED', 'label', 'Basic secret Zx9Qw8Er7Ty6Ui5'),
    ('a-frag3', 'CRED', 'label', 'Basic credential Zx9Qw8Er7Ty6Ui5'),
    ('a-emoji', 'CRED', 'label', 'Basic 🔑 Zx9Qw8Er7Ty6Ui5'),
    ('a-emdashglue', 'CRED', 'label', 'Basic correct—Zx9Qw8Er7Ty6Ui5'),
    ('a-num-after', 'CRED', 'label', 'Basic 2024 correct Zx9Qw8Er7Ty6Ui5'),
    ('a-two-opaque', 'CRED', 'label', 'Basic correct Qw8Er7Ty6Ui5Zx9 Zx9Qw8Er7Ty6Ui5'),
    ('a-case1', 'CRED', 'label', 'BASIC correct Zx9Qw8Er7Ty6Ui5'),
    ('a-case2', 'CRED', 'label', 'BaSiC correct Zx9Qw8Er7Ty6Ui5'),
    ('a-indent', 'CRED', 'label', 'Basic correct\n  Zx9Qw8Er7Ty6Ui5'),
    ('a-blank-indent', 'CRED', 'label', 'Basic correct\n\n  Zx9Qw8Er7Ty6Ui5'),
    ('a-assign-after', 'CRED', 'label', 'Basic correct response=Zx9Qw8Er7Ty6Ui5'),
    ('a-pubhead-after', 'CRED', 'label', 'Basic correct page=2 Zx9Qw8Er7Ty6Ui5'),
    ('a-unknownhead-after', 'CRED', 'label', 'Basic correct foo=Zx9Qw8Er7Ty6Ui5'),
    ('b-plan', 'KEEP', 'label', 'the basic plan is active'),
    ('b-xkcd', 'KEEP', 'label', 'Basic correct horse battery staple'),
    ('b-token-valid', 'KEEP', 'label', 'my token is valid'),
    ('b-pw-correct', 'KEEP', 'label', 'the password is correct'),
    ('b-token-is-valid', 'KEEP', 'label', 'token is valid'),
    ('b-bearer-fund', 'KEEP', 'label', 'Bearer the fund'),
    ('b-digest-plain', 'KEEP', 'label', 'Digest correct horse'),
    ('b-apikey-plain', 'KEEP', 'label', 'ApiKey correct horse'),
    ('b-hyph-keep', 'KEEP', 'label', 'Basic well-known plan'),
    ('b-apos-keep', 'KEEP', 'label', "Basic don't worry"),
    ('b-under-keep', 'KEEP', 'label', 'Basic correct_horse battery'),
    ('b-expires', 'KEEP', 'label', 'token expires soon'),
    ('b-secret-safe', 'KEEP', 'label', 'the secret is safe'),
    ('b-token2024', 'DOCMASK', 'label', 'Token 2024 report'),
    ('b-basic2024', 'DOCMASK', 'label', 'Basic 2024 annual report'),
    ('b-date', 'DOCMASK', 'label', 'Basic 2024-01-15 report'),
    ('b-month', 'DOCMASK', 'label', 'Basic January 2024 report'),
    ('b-camel-plain', 'DOCMASK', 'label', 'Basic CorrectHorse battery'),
    ('b-correct2024', 'DOCMASK', 'label', 'Basic correct 2024'),
    ('b-tail-keep', 'DOCMASK', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 report'),
    ('b-tail-keep2', 'DOCMASK', 'label', 'Basic Zx9Qw8Er7Ty6Ui5 report'),
    ('b-lower-token', 'DOCCHECK', 'label', 'Basic zxqwzxqwzxqwzxqw'),
    ('c-plain-first', 'CRED', 'label', 'password correct Zx9Qw8Er7Ty6Ui5'),
    ('c-plain-boundary', 'CRED', 'label', 'password correct Zx9Qw8Er7Ty6Ui5 report'),
    ('c-capital-first', 'CRED', 'label', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('c-numeric-first', 'CRED', 'label', 'password 2024 Zx9Qw8Er7Ty6Ui5'),
    ('c-opaque-first', 'CRED', 'label', 'password x9y8z7w6 Zx9Qw8Er7Ty6Ui5'),
    ('c-two-opaque', 'CRED', 'label', 'password Zx9Qw8Er7Ty6Ui5 Qw8Er7Ty6Ui5Zx9'),
    ('c-a1-first', 'CRED', 'label', 'password a1 Zx9Qw8Er7Ty6Ui5'),
    ('c-dot-first', 'CRED', 'label', 'password a.b Zx9Qw8Er7Ty6Ui5'),
    ('c-secret-cap', 'CRED', 'label', 'secret Correct Zx9Qw8Er7Ty6Ui5'),
    ('c-apikey-num', 'CRED', 'label', 'api_key 2024 Zx9Qw8Er7Ty6Ui5'),
    ('c-cap-horse', 'CRED', 'label', 'password Correct horse Zx9Qw8Er7Ty6Ui5'),
    ('c-num-report', 'CRED', 'label', 'password 2024 report Zx9Qw8Er7Ty6Ui5'),
    ('c-cap-comma', 'CRED', 'label', 'password Correct, Zx9Qw8Er7Ty6Ui5'),
    ('c-my-cap', 'CRED', 'label', 'my password Correct Zx9Qw8Er7Ty6Ui5'),
    ('c-cap-indent', 'CRED', 'label', 'password Correct\n  Zx9Qw8Er7Ty6Ui5'),
    ('c-plain-cap', 'CRED', 'label', 'password correct Correct Zx9Qw8Er7Ty6Ui5'),
    ('c-tab-cap', 'CRED', 'label', 'password\tCorrect Zx9Qw8Er7Ty6Ui5'),
    ('c-comma-cap', 'CRED', 'label', 'password, Correct Zx9Qw8Er7Ty6Ui5'),
    ('c-token-cap', 'CRED', 'label', 'token Valid Zx9Qw8Er7Ty6Ui5'),
    ('c-quoted-tail', 'CRED', 'label', 'password correct "Zx9Qw8Er7Ty6Ui5"'),
    ('c-quoted-tail-sq', 'CRED', 'label', "password correct 'Zx9Qw8Er7Ty6Ui5'"),
    ('c-quoted-word', 'CRED', 'label', 'password correct "horse" Zx9Qw8Er7Ty6Ui5'),
    ('c-quoted-pass', 'CRED', 'label', 'password "correct horse" Zx9Qw8Er7Ty6Ui5'),
    ('c-quoted-first', 'CRED', 'label', 'password "Zx9Qw8Er7Ty6Ui5"'),
    ('c-paren-tail', 'CRED', 'label', 'password correct (Zx9Qw8Er7Ty6Ui5)'),
    ('c-bracket-tail', 'CRED', 'label', 'password correct [Zx9Qw8Er7Ty6Ui5]'),
    ('c-curly-tail', 'CRED', 'label', 'password correct “Zx9Qw8Er7Ty6Ui5”'),
    ('c-op-quoted', 'CRED', 'label', 'password: correct "Zx9Qw8Er7Ty6Ui5"'),
    ('c-op-cap', 'CRED', 'label', 'password: Correct Zx9Qw8Er7Ty6Ui5'),
    ('c-op-plain', 'CRED', 'label', 'password: correct Zx9Qw8Er7Ty6Ui5'),
    ('c-op-tail', 'DOCCHECK', 'label', 'password: correct Zx9Qw8Er7Ty6Ui5 report'),
    ('c-scheme-op-tail', 'DOCCHECK', 'label', 'token: Basic correct Zx9Qw8Er7Ty6Ui5 report'),
    ('c-valid-tail', 'DOCMASK', 'label', 'token is valid Zx9Qw8Er7Ty6Ui5'),
    ('c-valid2024', 'DOCMASK', 'label', 'token is valid 2024'),
    ('c-tab-valid', 'DOCMASK', 'label', 'token\tis valid'),
    ('c-expires2024', 'DOCMASK', 'label', 'token expires 2024 report'),
    ('d-quote-attached', 'CRED', 'label', 'token="abc" Zx9Qw8Er7Ty6Ui5'),
    ('d-squote-attached', 'CRED', 'label', "token='abc' Zx9Qw8Er7Ty6Ui5"),
    ('d-pw-quote-attached', 'CRED', 'label', 'password="abc" Zx9Qw8Er7Ty6Ui5'),
    ('d-quote-pass-attached', 'CRED', 'label', 'token="correct horse" Zx9Qw8Er7Ty6Ui5'),
    ('d-colon-quote-attached', 'CRED', 'label', 'token:"abc" Zx9Qw8Er7Ty6Ui5'),
    ('d-paren-attached', 'CRED', 'label', 'token=(abc) Zx9Qw8Er7Ty6Ui5'),
    ('d-bracket-attached', 'CRED', 'label', 'token=[abc] Zx9Qw8Er7Ty6Ui5'),
    ('d-spaced-quote', 'CRED', 'label', 'token = "abc" Zx9Qw8Er7Ty6Ui5'),
    ('e-cache1', 'CRED', 'label', 'Bearer the Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('e-cache2', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 Bearer the Qw8Er7Ty6Ui5Zx9'),
    ('e-cache3', 'CRED', 'label', 'Bearer the Zx9Qw8Er7Ty6Ui5 Basic correct Qw8Er7Ty6Ui5Zx9'),
    ('e-cache-qual', 'CRED', 'label', 'Basic (a) correct Zx9Qw8Er7Ty6Ui5 Bearer correct Qw8Er7Ty6Ui5Zx9'),
    ('e-cache-qual2', 'CRED', 'label', 'Basic (a) Zx9Qw8Er7Ty6Ui5 Bearer correct Qw8Er7Ty6Ui5Zx9'),
    ('e-cache-assign', 'CRED', 'label', 'Basic correct token=Zx9Qw8Er7Ty6Ui5 Bearer the Qw8Er7Ty6Ui5Zx9'),
    ('e-cache-triple', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 Basic correct Qw8Er7Ty6Ui5Zx9 Basic correct x9y8z7w6'),
    ('e-cache-indent', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5\n  Bearer the Qw8Er7Ty6Ui5Zx9'),
    ('f-colon', 'CRED', 'label', 'Basic: Zx9Qw8Er7Ty6Ui5'),
    ('f-eq-attached', 'CRED', 'label', 'Basic=Zx9Qw8Er7Ty6Ui5'),
    ('f-paren', 'CRED', 'label', 'Basic (Zx9Qw8Er7Ty6Ui5)'),
    ('f-quote', 'CRED', 'label', 'Basic "Zx9Qw8Er7Ty6Ui5"'),
    ('f-emdash', 'CRED', 'label', 'Basic — Zx9Qw8Er7Ty6Ui5'),
    ('f-slash-spaced', 'CRED', 'label', 'Basic / Zx9Qw8Er7Ty6Ui5'),
    ('f-slash-attached', 'DOCCHECK', 'label', 'Basic/Zx9Qw8Er7Ty6Ui5'),
    ('f-chain', 'CRED', 'label', 'Basic,; Zx9Qw8Er7Ty6Ui5'),
    ('f-pipe', 'CRED', 'label', 'Basic | Zx9Qw8Er7Ty6Ui5'),
    ('f-qmark', 'CRED', 'label', 'Basic ? Zx9Qw8Er7Ty6Ui5'),
    ('f-hash', 'CRED', 'label', 'Basic # Zx9Qw8Er7Ty6Ui5'),
    ('f-emdash-plain', 'CRED', 'label', 'Basic — correct Zx9Qw8Er7Ty6Ui5'),
    ('f-slash-plain', 'CRED', 'label', 'Basic / correct Zx9Qw8Er7Ty6Ui5'),
    ('f-dots', 'CRED', 'label', 'Basic ... Zx9Qw8Er7Ty6Ui5'),
    ('f-unterm-quote', 'CRED', 'label', 'Basic " Zx9Qw8Er7Ty6Ui5'),
    ('g-marker-tail', 'CRED', 'label', 'Basic [redacted-path] correct Zx9Qw8Er7Ty6Ui5'),
    ('g-marker-keep', 'DOCMASK', 'label', 'Basic [redacted-path] report'),
    ('g-pubassign', 'CRED', 'label', 'Token: en correct Zx9Qw8Er7Ty6Ui5'),
    ('g-lang-tail', 'CRED', 'label', 'lang=en correct Zx9Qw8Er7Ty6Ui5'),
    ('g-page-tail', 'CRED', 'label', 'page=2 correct Zx9Qw8Er7Ty6Ui5'),
    ('g-qual2', 'CRED', 'label', 'Basic (a) (b) correct Zx9Qw8Er7Ty6Ui5'),
    ('g-qual-nested', 'CRED', 'label', 'Basic ((a)) correct Zx9Qw8Er7Ty6Ui5'),
    ('g-qual-bracket', 'CRED', 'label', 'Basic [eu] correct Zx9Qw8Er7Ty6Ui5'),
    ('g-combine', 'CRED', 'label', 'Bearer Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('g-combine2', 'CRED', 'label', 'Basic Token correct Zx9Qw8Er7Ty6Ui5'),
    ('g-auth-digest', 'CRED', 'label', 'Authorization: Digest correct Zx9Qw8Er7Ty6Ui5'),
    ('g-auth-bearer', 'CRED', 'label', 'Authorization: Bearer the Zx9Qw8Er7Ty6Ui5'),
    ('g-cue-url', 'CRED', 'label', 'token: https://x.test/ Zx9Qw8Er7Ty6Ui5'),
    ('g-cue-path', 'CRED', 'label', 'see /x/token=Zx9Qw8Er7Ty6Ui5 end'),
    ('g-bare-path', 'DOCCHECK', 'label', 'see /x/token/Zx9Qw8Er7Ty6Ui5 end'),
    ('g-joined-cue', 'CRED', 'label', 'pass-word correct Zx9Qw8Er7Ty6Ui5'),
    ('g-split-cue', 'CRED', 'label', 'pass word correct Zx9Qw8Er7Ty6Ui5'),
    ('g-unknown-name', 'RESIDUAL', 'label', 'foo=Zx9Qw8Er7Ty6Ui5'),
    ('g-lang-opaque', 'CRED', 'label', 'lang=Zx9Qw8Er7Ty6Ui5'),  # FIX-R2-02: public scalar gate
    ('g-comment-tail', 'RESIDUAL', 'label', 'token = correct #x Zx9Qw8Er7Ty6Ui5'),
    ('g-attached-tail', 'RESIDUAL', 'label', 'token:correct Zx9Qw8Er7Ty6Ui5'),
    ('g-closer', 'RESIDUAL', 'label', 'Basic correct} Zx9Qw8Er7Ty6Ui5'),
    ('g-unindented', 'RESIDUAL', 'label', 'Basic correct\nZx9Qw8Er7Ty6Ui5'),
    ('x-e1:fields', 'CRED', 'methodology+label+source', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('x-e1:warnings', 'CRED', 'warnings', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('x-e1:failure', 'CRED', 'failure-echo', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('x-f1:fields', 'CRED', 'methodology+label+source', 'password correct "Zx9Qw8Er7Ty6Ui5"'),
    ('x-f1:warnings', 'CRED', 'warnings', 'password correct "Zx9Qw8Er7Ty6Ui5"'),
    ('x-f1:failure', 'CRED', 'failure-echo', 'password correct "Zx9Qw8Er7Ty6Ui5"'),
    ('x-q1:fields', 'CRED', 'methodology+label+source', 'token="abc" Zx9Qw8Er7Ty6Ui5'),
    ('x-q1:warnings', 'CRED', 'warnings', 'token="abc" Zx9Qw8Er7Ty6Ui5'),
    ('x-q1:failure', 'CRED', 'failure-echo', 'token="abc" Zx9Qw8Er7Ty6Ui5'),
    ('x-s1:fields', 'CRED', 'methodology+label+source', 'Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('x-s1:warnings', 'CRED', 'warnings', 'Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('x-s1:failure', 'CRED', 'failure-echo', 'Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('x-e1-benchmark', 'CRED', 'benchmark', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('x-e1-fx', 'CRED', 'fx_fixing', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('x-e1-cal', 'CRED', 'calendar_id', 'password Correct Zx9Qw8Er7Ty6Ui5'),
    ('x-f1-source', 'CRED', 'source_name', 'password correct "Zx9Qw8Er7Ty6Ui5"'),
    ('x-q1-url', 'CRED', 'methodology_url', 'token="abc" Zx9Qw8Er7Ty6Ui5'),]


@pytest.mark.parametrize(
    "pid,category,field,shape", RECORDS, ids=[r[0] for r in RECORDS]
)
def test_confirm04j_record(pid, category, field, shape):
    if field in ("methodology+label+source", "warnings", "failure-echo"):
        assert not _leaked(_render_placement(shape, field)), pid
        return
    exported, rendered = _render(shape, field)
    if category in ("CRED", "DOCMASK"):
        assert not _leaked(rendered), pid
    elif category == "KEEP":
        assert exported == shape, pid
    elif category == "RESIDUAL":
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
# Every kind below appears at first, middle, and last positions in
# the cue and scheme matrices. Structured kinds set the structured
# end; qualifier kinds (plain-content quoted/wrapped operands and
# empty quotes) keep the operand pending without setting it.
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


# --- Family E: cue structured-first tails (must mask) ---
@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_cue_kind_first_masks_tail(kind, operand):
    _assert_masks(f"password {operand} {NV}")
    _assert_masks(f"secret {operand} {NV}")
    _assert_masks(f"api_key {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_cue_kind_middle_masks_tail(kind, operand):
    _assert_masks(f"password correct {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_cue_kind_last_masks(kind, operand):
    _assert_masks(f"password correct {NV2} {operand}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_cue_structured_kind_alone_masks(kind, operand):
    _assert_exported(f"password {operand}", MARKER)


@pytest.mark.parametrize("kind,operand", sorted(QUALIFIER_KINDS.items()))
def test_cue_qualifier_kind_alone_preserved(kind, operand):
    _assert_exported(f"password {operand}", f"password {operand}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_cue_structured_kind_trailing_prose_survives(kind, operand):
    _assert_exported(f"password {operand} report", f"{MARKER} report")


def test_cue_public_and_marker_kinds():
    _assert_masks(f"password {PUBLIC_KIND} {NV}")
    _assert_masks(f"password correct {PUBLIC_KIND} {NV}")
    _assert_masks(f"password {MARKER_KIND} {NV}")
    _assert_masks(f"password correct {MARKER_KIND} {NV}")
    _assert_exported(f"password {MARKER_KIND}", f"password {MARKER_KIND}")
    # A marker first operand extends to the segment boundary.
    _assert_exported(f"password {MARKER_KIND} report", MARKER)
    _assert_exported(f"password correct {MARKER_KIND} report", f"{MARKER} report")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_cue_spacing_matrix(kind, operand):
    _assert_masks(f"password\t{operand} {NV}")
    _assert_masks(f"password {operand}\n  {NV}")
    _assert_masks(f"password correct\n  {operand}")
    _assert_masks(f"password correct\n\n  {operand}")


def test_cue_family_e_shapes():
    for shape in (
        f"password Correct {NV}",
        f"password 2024 {NV}",
        f"password {SV} {NV}",
        f"password {NV} {NV2}",
        f"password a1 {NV}",
        f"password a.b {NV}",
        f"secret Correct {NV}",
        f"api_key 2024 {NV}",
        f"password Correct horse {NV}",
        f"password 2024 report {NV}",
        f"password Correct, {NV}",
        f"my password Correct {NV}",
        f"password Correct\n  {NV}",
        f"password correct\n  {NV}",
        f"password don't {NV}",
        f"password o'clock {NV}",
    ):
        _assert_masks(shape)
    _assert_exported(f"password Correct {NV} report", f"{MARKER} report")
    _assert_exported(f"password correct\n{NV}", f"password correct\n{NV}")


# --- Family F: cue plain-then-quoted operands (must mask) ---
@pytest.mark.parametrize(
    "shape",
    [
        f'password correct "{NV}"',
        f"password correct '{NV}'",
        f'password correct "horse" {NV}',
        f"password correct 'horse' {NV}",
        f'password "correct horse" {NV}',
        f"password 'correct horse' {NV}",
        f'password correct "" {NV}',
        f"password correct '' {NV}",
        f'password "" {NV}',
        f'password "horse" correct {NV}',
        f'password Correct "horse" {NV}',
        f'password 2024 "horse" {NV}',
        f'password correct \u201c{NV}\u201d',
        f'password correct "{NV}" report',
        f'password correct "horse"',
        f'password "horse"',
    ],
)
def test_cue_family_f_shapes(shape):
    exported = _assert_masks(shape)
    if shape.endswith('"horse"') and NV not in shape:
        assert exported == shape


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_cue_operator_quoted_matrix(kind, operand):
    # Operator cues: quoted operands are structured operands, not a
    # skip compensated by another scan.
    _assert_masks(f"password: correct {operand} {NV}")
    _assert_masks(f"password: {operand} {NV}")


def test_cue_operator_split_name_quoted():
    _assert_masks(f'pass word: correct "{NV}"')
    _assert_masks(f"pass word: Correct {NV}")
    _assert_masks(f'pass-word correct "{NV}"')
    _assert_exported(f"password: correct {NV} report", MARKER)
    _assert_exported(f"password: correct horse", MARKER)


# --- Family Q: attached wrapped operands extend ---
WRAPPERS = {
    "double-quote": '"abc"',
    "single-quote": "'abc'",
    "paren": "(abc)",
    "bracket": "[abc]",
    "brace": "{abc}",
    "angle": "<abc>",
    "double-quote-passphrase": '"correct horse"',
    "single-quote-passphrase": "'correct horse'",
    "double-quote-empty": '""',
    "single-quote-empty": "''",
    "paren-empty": "()",
    "json": '{"a":1}',
}


@pytest.mark.parametrize("kind,wrapped", sorted(WRAPPERS.items()))
@pytest.mark.parametrize("operator", ["=", ":", " = ", " : "])
def test_attached_wrapped_masks_tail(kind, wrapped, operator):
    _assert_exported(f"token{operator}{wrapped} {NV}", MARKER)
    _assert_exported(f"password{operator}{wrapped} {NV}", MARKER)


@pytest.mark.parametrize("kind,wrapped", sorted(WRAPPERS.items()))
def test_attached_wrapped_trailing_prose(kind, wrapped):
    # Ordinary prose after an attached wrapped operand survives;
    # angle operands are markup-shaped, so the markup-stripped view
    # sweeps the tail (privacy-safe direction, pinned).
    expected = MARKER if kind == "angle" else f"{MARKER} report"
    _assert_exported(f"token={wrapped} report", expected)
    _assert_exported(f"token={wrapped} {NV} report", expected)


@pytest.mark.parametrize("kind,wrapped", sorted(WRAPPERS.items()))
@pytest.mark.parametrize(
    "tail",
    [NV, f"correct {NV}", f'"{NV}"', f"'{NV}'", "2024", f"({NV})", f"response={NV}"],
)
def test_attached_wrapped_tail_kinds(kind, wrapped, tail):
    _assert_masks(f"token={wrapped} {tail}")


def test_attached_scalar_residual_d_unchanged():
    _assert_exported(f"token:correct {NV}", f"{MARKER} {NV}")
    _assert_exported(f"token=correct {NV}", f"{MARKER} {NV}")
    _assert_exported(f"token =abc {NV}", f"{MARKER} {NV}")
    _assert_exported(f"password=Correct {NV}", f"{MARKER} {NV}")
    _assert_exported(f"token:correct {NV} report", f"{MARKER} {NV} report")


# --- Scheme matrix (regression guard for the unified rule) ---
@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_scheme_kind_first_masks_tail(kind, operand):
    _assert_masks(f"Basic {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_scheme_kind_middle_masks_tail(kind, operand):
    _assert_masks(f"Basic correct {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_scheme_kind_last_masks(kind, operand):
    _assert_masks(f"Basic correct {NV2} {operand}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_scheme_kind_alone_masks(kind, operand):
    # Scheme scans mask wrapped operands as first operands, unlike
    # cue scans, whose plain-content wrapped operands are qualifiers.
    # A plain word alone stays prose (plain-only segment).
    if kind == "plain":
        _assert_exported(f"Basic {operand}", f"Basic {operand}")
    else:
        _assert_exported(f"Basic {operand}", MARKER)


def test_scheme_public_and_marker_kinds():
    _assert_masks(f"Basic {PUBLIC_KIND} {NV}")
    _assert_masks(f"Basic {MARKER_KIND} {NV}")
    _assert_exported(f"Basic correct {MARKER_KIND} report", f"{MARKER} report")
    _assert_exported(f"Basic correct {NV} page=2", f"{MARKER} page=2")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_scheme_spacing_matrix(kind, operand):
    _assert_masks(f"Basic\t{operand} {NV}")
    _assert_masks(f"Basic {operand}\n  {NV}")
    _assert_masks(f"Basic correct\n  {operand}")


# --- Site matrices: the 11 spot-checked 04j sites ---
@pytest.mark.parametrize(
    "delimiter",
    [": ", "= ", " ", ", ", "; ", " — ", " / ", " | ", " ? ", " ... ", " (", ' "'],
)
@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_site_delimiter_first(delimiter, kind, operand):
    _assert_masks(f"Basic{delimiter}{operand} {NV}")


def test_site_delimiter_first_shapes():
    for shape in (
        f"Basic: {NV}",
        f"Basic={NV}",
        f"Basic ({NV})",
        f'Basic "{NV}"',
        f"Basic — {NV}",
        f"Basic / {NV}",
        f"Basic,; {NV}",
        f"Basic | {NV}",
        f"Basic ? {NV}",
        f"Basic ... {NV}",
        f'Basic " {NV}',
        f"Basic # {NV}",
    ):
        _assert_masks(shape)
    _assert_exported(f"Basic/{NV}", f"Basic/{NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_site_cue_operator_scheme_branch(kind, operand):
    _assert_masks(f"token: Basic {operand} {NV}")
    _assert_masks(f"token: Basic correct {operand} {NV}")


def test_site_cue_operator_scheme_record():
    _assert_exported("token: Basic correct horse", MARKER)
    _assert_exported(f"token: Basic {NV} report", MARKER)


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_site_suffix_cache(kind, operand):
    _assert_masks(f"Bearer the Basic {operand} {NV}")
    _assert_masks(f"Basic {operand} {NV} Bearer the {NV2}")
    _assert_masks(f"Bearer the {NV} Basic correct {NV2}")


def test_site_suffix_cache_shapes():
    for shape in (
        f"Basic (a) correct {NV} Bearer correct {NV2}",
        f"Basic (a) {NV} Bearer correct {NV2}",
        f"Basic correct token={NV} Bearer the {NV2}",
        f"Basic correct {NV} Basic correct {NV2} Basic correct {SV}",
        f"Basic correct {NV}\n  Bearer the {NV2}",
    ):
        _assert_masks(shape)


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_site_marker_clean(kind, operand):
    _assert_masks(f"Basic {MARKER_KIND} {operand} {NV}")
    _assert_masks(f"token: {MARKER_KIND} {operand} {NV}")
    _assert_masks(f"password {MARKER_KIND} {operand} {NV}")


def test_site_marker_clean_shapes():
    _assert_exported(f"Basic {MARKER_KIND}", f"Basic {MARKER_KIND}")
    _assert_masks(f"Basic correct {MARKER_KIND} {NV}")
    _assert_masks(f"token: {MARKER_KIND} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_site_public_gate(kind, operand):
    if kind.startswith("assignment-"):
        # A following substring-free assignment is gated on its own
        # extent and stays the documented plain-text residual; the
        # public gate itself still judges its full extent.
        exported, rendered = _render(f"page=2 {operand} {NV}")
        assert exported == f"page=2 {operand} {NV}"
        _assert_masks(f"Token: en {operand} {NV}")
        return
    _assert_masks(f"page=2 {operand} {NV}")
    _assert_masks(f"lang=en {operand} {NV}")
    _assert_masks(f"Token: en {operand} {NV}")


def test_site_public_gate_shapes():
    # FIX-R2-02 masks credential-shaped lang values.
    _assert_exported(f"lang={NV}", MARKER)
    _assert_exported(f"year={NV}", MARKER)
    _assert_exported(f"page={NV}", MARKER)
    _assert_masks(f"page=2 {MARKER_KIND} {NV}")
    _assert_masks(f"lang=en {MARKER_KIND} {NV}")
    _assert_exported("page=2&lang=en", "page=2&lang=en")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_site_qualifier_loop(kind, operand):
    _assert_masks(f"Basic (a) {operand} {NV}")
    _assert_masks(f"Basic [eu] {operand} {NV}")
    _assert_masks(f"Basic (a) (b) {operand} {NV}")


def test_site_qualifier_newline_semantics():
    # Paren/bracket/brace qualifier groups keep the operand pending
    # across an unindented newline; quoted operands are value
    # operands, so a started spaced value ends at the newline.
    _assert_masks(f"Basic (a)\n{NV}")
    _assert_masks(f"password (a)\n{NV}")
    _assert_exported(f'Basic "a"\n{NV}', f"{MARKER}\n{NV}")
    _assert_exported(f'password "a"\n{NV}', f'password "a"\n{NV}')
    _assert_exported(f'token = "a"\n{NV}', f"{MARKER}\n{NV}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_site_scheme_word_combine(kind, operand):
    _assert_masks(f"Basic Bearer {operand} {NV}")
    _assert_masks(f"Bearer Basic {operand} {NV}")
    _assert_masks(f"Basic Token {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_site_authorization_record(kind, operand):
    _assert_masks(f"Authorization: Digest {operand} {NV}")
    _assert_masks(f"Authorization: Digest correct {operand} {NV}")
    _assert_masks(f"Authorization: Bearer {operand} {NV}")


def test_site_authorization_record_shapes():
    _assert_masks(f"Authorization: Digest correct response={NV}")
    _assert_masks(f'Authorization: Digest username="abc" response={NV}')
    _assert_exported("Authorization: Digest correct horse", MARKER)
    _assert_masks(f"Authorization: Basic correct {NV}")


def test_site_cue_url_skip():
    _assert_masks(f"token: https://x.test/?a={NV}")
    _assert_masks(f"token: https://x.test/ {NV}")
    _assert_masks(f"password: https://x.test/?x={NV} tail")
    _assert_exported(
        f"see https://x.test/?password=abc&x={NV} end",
        f"see https://x.test/?{MARKER}&x={MARKER} end",
    )


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_site_direct_value_fallback(kind, operand):
    _assert_masks(f"Basic --- {operand} {NV}")
    _assert_masks(f"Basic> {operand} {NV}")
    _assert_masks(f"Basic>{operand} {NV}")


def test_site_direct_value_fallback_shapes():
    _assert_masks(f"Basic> {NV}")
    _assert_masks(f"Basic>{NV}")
    _assert_masks(f'Basic " {NV}')
    _assert_masks(f"password --- {NV}")
    _assert_masks(f"password --- correct {NV}")


def test_site_d_guard_matrix():
    # Attached bare scalars keep residual D for every tail kind;
    # attached wrapped operands extend (Family Q contrast).
    for tail in (NV, f"correct {NV}", f'"{NV}"', "2024", f"({NV})"):
        _assert_exported(f"token:correct {tail}", f"{MARKER} {tail}")
        _assert_masks(f'token="abc" {tail}')


# --- Preservation: plain-only segments stay prose ---
@pytest.mark.parametrize(
    "shape",
    [
        "my token is valid",
        "the password is correct",
        "token is valid",
        "the basic plan is active",
        "Basic correct horse battery staple",
        "Bearer the fund",
        "Digest correct horse",
        "ApiKey correct horse",
        "token expires soon",
        "the secret is safe",
        "Basic well-known plan",
        "Basic don't worry",
        "Basic correct_horse battery",
        'password "horse"',
        'password correct "horse" report',
        "password (horse) report",
        "Basic correct (horse)",
        'Basic correct "horse"',
        "password correct horse battery staple",
    ],
)
def test_plain_only_preserved(shape):
    _assert_exported(shape, shape)


def test_plain_only_boundaries():
    _assert_exported(f"password correct {NV} report", f"{MARKER} report")
    _assert_exported(f"password Correct {NV} report", f"{MARKER} report")
    _assert_exported("Token 2024 report", f"{MARKER} report")
    _assert_exported("Basic January 2024 report", f"{MARKER} report")
    _assert_exported("Basic CorrectHorse battery", f"{MARKER} battery")
    _assert_exported(f"token is valid {NV}", MARKER)
    _assert_exported("token is valid 2024", MARKER)
    _assert_exported("token\tis valid", MARKER)
    _assert_exported("token expires 2024 report", f"{MARKER} report")


def test_documented_residuals_pinned():
    _assert_exported(f"foo={NV}", f"foo={NV}")
    # FIX-R2-02 masks credential-shaped lang values.
    _assert_exported(f"lang={NV}", MARKER)
    _assert_exported(f"token = correct #x {NV}", f"{MARKER} #x {NV}")
    _assert_exported(f"password correct #x {NV}", f"password correct #x {NV}")
    _assert_exported(f"Basic correct}} {NV}", f"Basic correct}} {NV}")
    _assert_exported(f"Basic correct\n{NV}", f"Basic correct\n{NV}")
    _assert_exported(f"password correct\n{NV}", f"password correct\n{NV}")
    _assert_exported("Basic zxqwzxqwzxqwzxqw", "Basic zxqwzxqwzxqwzxqw")


def test_path_context_cue_prose_preserved():
    _assert_exported(
        "⁄home⁄SECRET ＼home＼SECRET ⧵home⧵SECRET \u200bbase",
        "⁄home⁄SECRET ＼home＼SECRET ⧵home⧵SECRET \u200bbase",
    )
    _assert_masks(f"see /home/password {NV}")
    _assert_exported("see /home/password file", "see [redacted-path]")


# --- Unit tests for the unified machinery ---
def test_cue_scan_unified_unit():
    from basismatch.io import _scan_credential_cues

    for text in (
        f"password Correct {NV} report",
        f'password correct "{NV}" report',
        f"password 2024 {NV}",
        f"token: Basic correct {NV}",
    ):
        spans = [(i, i + 1) for i in range(len(text))]
        masks = _scan_credential_cues(text, spans, text, glued=False, base_text=text)
        assert any(end >= text.index(NV) + len(NV) for _, end in masks), text
    for text in ("password correct horse battery staple", 'password "horse"'):
        spans = [(i, i + 1) for i in range(len(text))]
        assert _scan_credential_cues(text, spans, text, glued=False, base_text=text) == []


def test_extent_machinery_unit():
    from basismatch.io import _extend_value_extent, _scan_value_extent

    text = f'password correct "{NV}" report'
    end = _extend_value_extent(
        text, len("password"), record=False, public_mode=False,
        web_operand=False, pending=False, stop_at_ordinary=True,
        cross_closers=True,
    )
    assert text[end:] == " report"
    extent = _scan_value_extent(f'token="abc" {NV} report', len("token="), credential=True)
    assert extent is not None and extent[1] == len(f'token="abc" {NV}')
    closer = f"password correct}} {NV}"
    crossed = _extend_value_extent(
        closer, len("password"), record=False, public_mode=False,
        web_operand=False, pending=False, stop_at_ordinary=True,
        cross_closers=True,
    )
    assert crossed == len(closer)
    stopped = _extend_value_extent(
        closer, len("password"), record=False, public_mode=False,
        web_operand=False, pending=False, stop_at_ordinary=True,
    )
    assert stopped < len(closer)


# --- Second-opinion regressions (Codex gpt-6.2-sol review) ---


def test_review_glued_operator_no_value_no_crash():
    _assert_exported("password:!", MARKER)
    _assert_masks(f'password="<redacted>" password:!')


def test_review_token_chain_last_structured():
    _assert_exported(f"/x/password 2024 {NV} report", f"{MARKER} report")
    _assert_exported(f'pa% 73sword "2024" "{NV}" report', f"{MARKER} report")
    _assert_exported(f"/x/password 2024 {NV2} 2024 report", f"{MARKER} report")


def test_review_attached_tail_structured_unit():
    _assert_exported(f'password="<redacted>" "correct"{NV} report', f"{MARKER} report")
    _assert_exported(f'password correct "horse"{NV} report', f"{MARKER} report")
    _assert_exported(f"password correct (horse){NV} report", f"{MARKER} report")
    _assert_masks(f"Basic: (correct){NV} report")
    _assert_masks(f'Basic (correct){NV} report')


def test_review_url_after_structured_operand():
    _assert_masks(f"password {NV} https://x.test/")
    _assert_exported(
        f"password correct {NV} https://x.test/?a=1 end", f"{MARKER} end"
    )
    _assert_masks("my password is https://x.test/?a=1")


def test_review_assigned_unknown_head_trailing_prose():
    exported, _ = _render(f"Basic: foo={NV} report")
    assert NV not in exported
    _assert_masks(f"Basic: foo=abc {NV} report")


# --- Matrix completion: marker positions, exact last-position ---


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_cue_kind_last_exact(kind, operand):
    # A structured operand in last position sets the mask end:
    # the whole segment masks, operand included.
    _assert_exported(f"password correct {NV2} {operand}", MARKER)
    _assert_exported(f"password {operand} {NV2} {operand}", MARKER)


@pytest.mark.parametrize("kind,operand", sorted(QUALIFIER_KINDS.items()))
def test_cue_qualifier_last_survives(kind, operand):
    _assert_exported(
        f"password correct {NV2} {operand}", f"{MARKER} {operand}"
    )


@pytest.mark.parametrize("kind,operand", sorted(STRUCTURED_KINDS.items()))
def test_scheme_kind_last_exact(kind, operand):
    _assert_exported(f"Basic correct {NV2} {operand}", MARKER)


def test_marker_positions_matrix():
    _assert_exported(f"password {MARKER_KIND} correct {NV}", MARKER)
    _assert_exported(f"password correct {MARKER_KIND} {NV}", MARKER)
    _assert_exported(f"password correct {NV2} {MARKER_KIND}", MARKER)
    _assert_exported(f"Basic {MARKER_KIND} correct {NV}", MARKER)
    _assert_exported(f"Basic correct {MARKER_KIND} {NV}", MARKER)
    _assert_exported(f"Basic correct {NV2} {MARKER_KIND}", MARKER)
    _assert_exported(f"token: {MARKER_KIND} {NV}", MARKER)
    _assert_exported(f"token: correct {MARKER_KIND} {NV}", MARKER)


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_cue_spacing_matrix_all_kinds(kind, operand):
    _assert_masks(f"password\t{operand} {NV}")
    _assert_masks(f"password {operand}\n  {NV}")
    _assert_masks(f"password correct\n  {operand} {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_cue_operator_last_position(kind, operand):
    _assert_exported(f"token: {NV2} {operand}", MARKER)


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_site_assigned_qualifier_loop(kind, operand):
    _assert_masks(f"Basic: (a) {operand} {NV}")
    _assert_masks(f"Basic: [eu] {operand} {NV}")


def test_suffix_cache_matches_uncached_unit():
    from basismatch.io import _extend_value_extent

    texts = (
        f'password correct "{NV}" report',
        f"password 2024 Correct {NV} report",
        f"Basic (a) correct {NV} report",
        f"password page=2 {NV} report",
        f"password correct}} {NV} report",
        f"password correct {NV}\nreport",
    )
    for text in texts:
        for stop in (True, False):
            for pending in (True, False):
                for cross in (True, False):
                    kwargs = dict(
                        record=False, public_mode=False, web_operand=False,
                        pending=pending, stop_at_ordinary=stop,
                        cross_closers=cross,
                    )
                    cache: dict = {}
                    for start in range(0, len(text), 3):
                        uncached = _extend_value_extent(text, start, **kwargs)
                        cached = _extend_value_extent(
                            text, start, suffix_cache=cache, **kwargs
                        )
                        assert cached == uncached, (text, start, stop, pending, cross)


# --- Re-review regressions ---


def test_review_url_path_segment_membership():
    _assert_masks(f"password/file {NV} https://x.test/")
    _assert_masks(f"password /home/{NV} https://x.test/")
    _assert_exported(
        f"password correct {NV} https://x.test/?a=1 end", f"{MARKER} end"
    )


def test_review_assigned_unknown_head_exact():
    # The plain scheme scan stops at the unknown-head value; the
    # full export then sweeps trailing prose under the documented
    # marker/started-value boundary mode.
    from basismatch.io import _scan_auth_schemes

    text = f"Basic: foo={NV} report"
    assert _scan_auth_schemes(text) == [(len("Basic: "), len(f"Basic: foo={NV}"))]
    _assert_exported(text, f"Basic: {MARKER}")


def test_marker_spacing_and_operator_last():
    _assert_masks(f"password\t{MARKER_KIND} {NV}")
    _assert_masks(f"password {MARKER_KIND}\n  {NV}")
    _assert_masks(f"password correct\n  {MARKER_KIND} {NV}")
    _assert_exported(f"token: {NV2} {MARKER_KIND}", MARKER)
    _assert_exported(f"token: {NV} {MARKER_KIND}", MARKER)
    _assert_masks(f"Basic\t{MARKER_KIND} {NV}")
    _assert_masks(f"Basic {MARKER_KIND}\n  {NV}")


@pytest.mark.parametrize("kind,operand", sorted(ALL_KINDS.items()))
def test_scheme_spacing_matrix_all_kinds(kind, operand):
    _assert_masks(f"Basic\t{operand} {NV}")
    _assert_masks(f"Basic {operand}\n  {NV}")
    _assert_masks(f"Basic correct\n  {operand} {NV}")
```
