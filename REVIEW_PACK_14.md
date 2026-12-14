# Review Pack 14

## `tests/integration/test_fix_r1_04j_scheme.py`
```
"""FIX-R1-04j: scheme plain-first scan and first-operand pattern audit.

Regression matrix converted from the 04i re-confirmer corpora
(confirm04i_probes.json 127 + confirm04i_supplement.json 47 = 174
records), plus 04j adversarial probes for the scheme plain-first
family and for every other first-operand classification site found
by the pattern audit (cue scan, assignment value classification,
Authorization record consumption, scheme qualifier handling,
web-reference handling). Each audit claim in
r1-fix-evidence/fix04j_audits.md cites a test in this file.

All fake values are neutral (no credential substring). CRED
assertions run against reader views of the exported JSON
(percent-decode, HTML-unescape, tag-strip, invisible-strip, NFKC),
matching the confirmer method. RESIDUAL records pin documented
residuals: the fake value is expected to survive exactly as
documented in docs/KNOWN_LIMITATIONS.md.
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


# DOCCHECK expectations after 04j: "mask" (no fake survives),
# "preserve" (byte-identical), "residual" (documented leak pinned),
# or an exact exported string. Residual classes: B comment word +
# tail, C opaque value under allowlisted names, D attached-scalar
# tail, and the unindented-newline boundary (extent class 2).
DOCCHECK_EXPECTED = {
    "a-paren-attached": "mask",
    "a-bracket-attached": "mask",
    "a-json-attached": "mask",
    "b-comment-plain": "mask",
    "b-comment-note": "mask",
    "b-comment-pinned": "residual",  # B
    "b-comment-eq-tail": "mask",
    "b-hash-tab": "mask",
    "d-glued-eq": "mask",
    "d-glued-prose": "residual",  # D
    "e-token-report": "[redacted-path] report",
    "e-scheme-newline-plain": "residual",  # unindented newline
    "e-auth-bearer-plain": "residual",  # unindented newline
    "f-peergap-amp": "mask",
    "f-peergap-semi": "mask",
    "f-peergap-slash": "mask",
    "f-peergap-hash": "mask",
    "f-peergap-comma": "mask",
    "f-peergap-q": "mask",
    "s16": "preserve",
    "t01": "residual",  # B
    "t02": "residual",  # B
    "t03": "residual",  # B
    "t04": "residual",  # B
    "t05": "mask",
    "t07": "mask",
    "t08": "mask",
    "u01": "mask",  # FIX-R2-02: credential-shaped public scalar
    "u02": "mask",  # FIX-R2-02: credential-shaped public scalar
    "u03": "residual",  # C
    "u04": "residual",  # C
    "u05": "mask",  # FIX-R2-02: credential-shaped public scalar
    "u06": "mask",  # FIX-R2-02: credential-shaped public scalar
    "u07": "mask",  # FIX-R2-02: credential-shaped public scalar
    "u08": "mask",  # FIX-R2-02: both the cue value and following lang scalar mask.
    "u09": "mask",
    "v01": "residual",  # D
    "v02": "residual",  # D
    "v03": "residual",  # D
    "v04": "residual",  # D
    "v06": "residual",  # D
}

RECORDS = [
    ('a-paren-spaced', 'CRED', 'label', 'token = (abc) Zx9Qw8Er7Ty6Ui5'),
    ('a-bracket-spaced', 'CRED', 'label', 'token = [abc] Zx9Qw8Er7Ty6Ui5'),
    ('a-paren-attached', 'DOCCHECK', 'label', 'token=(abc) Zx9Qw8Er7Ty6Ui5'),
    ('a-bracket-attached', 'DOCCHECK', 'label', 'token=[abc] Zx9Qw8Er7Ty6Ui5'),
    ('a-nested-paren', 'CRED', 'label', 'token = ((abc)) Zx9Qw8Er7Ty6Ui5'),
    ('a-mismatch', 'CRED', 'label', 'token = (abc] Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-tail', 'CRED', 'label', 'token = abc} Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-tail2', 'CRED', 'label', 'token = abc) Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-tail3', 'CRED', 'label', 'token = abc] Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-in-quote', 'CRED', 'label', 'token = "a)b" Zx9Qw8Er7Ty6Ui5'),
    ('a-json-value', 'CRED', 'label', 'token = {"a":1} Zx9Qw8Er7Ty6Ui5'),
    ('a-json-attached', 'DOCCHECK', 'label', 'token={"a":1} Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-cred-tail', 'CRED', 'label', 'token = (abc) password=Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-glued-tail', 'CRED', 'label', 'token = (abc)Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-chain', 'CRED', 'label', 'token = (a) (b) (c) Zx9Qw8Er7Ty6Ui5'),
    ('a-closer-newline', 'CRED', 'label', 'token = (abc)\n  Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-assign', 'CRED', 'label', 'page=2 # token=Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-plain', 'DOCCHECK', 'label', 'token = correct # Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-note', 'DOCCHECK', 'label', 'token = correct #note: Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-pinned', 'DOCCHECK', 'label', 'token = correct #x Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-assign-tail', 'CRED', 'label', 'token = correct # token=Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-eq-tail', 'DOCCHECK', 'label', 'token = correct #a=Zx9Qw8Er7Ty6Ui5'),
    ('b-hash-attached', 'CRED', 'label', 'token=abc#Zx9Qw8Er7Ty6Ui5'),
    ('b-hash-attached-spaced', 'CRED', 'label', 'token = abc#Zx9Qw8Er7Ty6Ui5'),
    ('b-hash-url-frag', 'CRED', 'label', 'token = https://x.test/p#frag Zx9Qw8Er7Ty6Ui5'),
    ('b-hash-url-frag2', 'CRED', 'label', 'token = https://x.test/p#Zx9Qw8Er7Ty6Ui5 tail'),
    ('b-hash-first', 'CRED', 'label', 'token = #Zx9Qw8Er7Ty6Ui5'),
    ('b-hash-tab', 'DOCCHECK', 'label', 'token = correct\t# Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-public', 'CRED', 'label', 'token = correct # page=2 Zx9Qw8Er7Ty6Ui5'),
    ('c-pubhead-tail', 'CRED', 'label', 'token = abc page=2 Zx9Qw8Er7Ty6Ui5'),
    ('c-pubhead-tail2', 'CRED', 'label', 'token = abc lang=en Zx9Qw8Er7Ty6Ui5'),
    ('c-pubhead-tail3', 'CRED', 'label', 'token = abc q=paris Zx9Qw8Er7Ty6Ui5'),
    ('c-enc-head', 'CRED', 'label', 'token = abc tok%65n=Zx9Qw8Er7Ty6Ui5'),
    ('c-enc-head2', 'CRED', 'label', 'token = abc tok&#101;n=Zx9Qw8Er7Ty6Ui5'),
    ('c-cred-head', 'CRED', 'label', 'token = abc password=Zx9Qw8Er7Ty6Ui5'),
    ('c-unknown-head-spaced', 'CRED', 'label', 'token = abc foo=Zx9Qw8Er7Ty6Ui5'),
    ('c-unknown-head-glued', 'CRED', 'label', 'token=abc;foo=Zx9Qw8Er7Ty6Ui5'),
    ('c-unknown-head-opgap', 'CRED', 'label', 'token = abc=foo=Zx9Qw8Er7Ty6Ui5'),
    ('c-unknown-head-comma', 'CRED', 'label', 'token = abc, foo=Zx9Qw8Er7Ty6Ui5'),
    ('c-unknown-head-amp', 'CRED', 'label', 'token = abc&foo=Zx9Qw8Er7Ty6Ui5'),
    ('c-pubhead-glued', 'CRED', 'label', 'token=abc page=2 Zx9Qw8Er7Ty6Ui5'),
    ('c-head-in-pending', 'CRED', 'label', 'token =\nfoo=bar Zx9Qw8Er7Ty6Ui5'),
    ('c-head-colon', 'CRED', 'label', 'token = abc note: Zx9Qw8Er7Ty6Ui5'),
    ('c-head-split', 'CRED', 'label', 'token = abc tok en=Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-eq', 'DOCCHECK', 'label', 'token=abc=def Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-semi', 'CRED', 'label', 'token=abc;Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-paren', 'CRED', 'label', 'token=(abc)Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-quote', 'CRED', 'label', 'token="abc"Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-url', 'CRED', 'label', 'token=https://x.test/?a=Zx9Qw8Er7Ty6Ui5 tail'),
    ('d-glued-url2', 'CRED', 'label', 'token=https://x.test/?a=Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-comma', 'CRED', 'label', 'token=abc,Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-amp', 'CRED', 'label', 'token=abc&Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-prose', 'DOCCHECK', 'label', 'token=abc Zx9Qw8Er7Ty6Ui5'),
    ('d-glued-marker', 'CRED', 'label', 'token=[redacted-path] Zx9Qw8Er7Ty6Ui5'),
    ('e-basic-plain-opaque', 'CRED', 'label', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('e-bearer-the', 'CRED', 'label', 'Bearer the Zx9Qw8Er7Ty6Ui5'),
    ('e-token-abc', 'CRED', 'label', 'Token abc Zx9Qw8Er7Ty6Ui5'),
    ('e-basic-plan', 'KEEP', 'label', 'the basic plan includes support'),
    ('e-token-report', 'DOCCHECK', 'label', 'Token 2024 report'),
    ('e-scheme-newline-plain', 'DOCCHECK', 'label', 'Bearer correct\nZx9Qw8Er7Ty6Ui5'),
    ('e-scheme-newline-qual', 'CRED', 'label', 'Bearer (a)\n(b)\nZx9Qw8Er7Ty6Ui5'),
    ('e-scheme-indent', 'CRED', 'label', 'Bearer correct\n  Zx9Qw8Er7Ty6Ui5'),
    ('e-auth-bearer-plain', 'DOCCHECK', 'label', 'Authorization: Bearer correct\nZx9Qw8Er7Ty6Ui5'),
    ('e-scheme-structured-tail', 'CRED', 'label', 'Basic correct a=b Zx9Qw8Er7Ty6Ui5'),
    ('e-scheme-two-opaque', 'CRED', 'label', 'Basic Zx9Qw8Er7Ty6Ui5 extra Qw8Er7Ty6Ui5Zx9'),
    ('e-scheme-qual-newline2', 'CRED', 'label', 'Bearer (prod)\nZx9Qw8Er7Ty6Ui5'),
    ('e-token-prose', 'KEEP', 'label', 'the Token economy grows steadily'),
    ('f-peergap-amp', 'DOCCHECK', 'label', 'tok&en=Zx9Qw8Er7Ty6Ui5'),
    ('f-peergap-semi', 'DOCCHECK', 'label', 'api;key=Zx9Qw8Er7Ty6Ui5'),
    ('f-peergap-slash', 'DOCCHECK', 'label', 'tok/en=Zx9Qw8Er7Ty6Ui5'),
    ('f-peergap-hash', 'DOCCHECK', 'label', 'tok#en=Zx9Qw8Er7Ty6Ui5'),
    ('f-peergap-comma', 'DOCCHECK', 'label', 'tok,en=Zx9Qw8Er7Ty6Ui5'),
    ('f-peergap-q', 'DOCCHECK', 'label', 'tok?en=Zx9Qw8Er7Ty6Ui5'),
    ('f-peergap-url', 'CRED', 'methodology_url', 'https://x.test/?tok&en=Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-13', 'CRED', 'label', 'verifier : zzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-14', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-15', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-16', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-assembled', 'CRED', 'label', 'tok en : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-assembled2', 'CRED', 'label', 'a c c e s s : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-chain-tab', 'CRED', 'label', 'verifier\t:\tzzzzzzzzzzzzzzz\t=\tZx9Qw8Er7Ty6Ui5'),
    ('f-chain-mixed', 'CRED', 'label', 'verifier :\tzzzzzzz zzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('f-ipv6-value', 'CRED', 'label', 'token: 1:2:3:4:5:6:7:8 Zx9Qw8Er7Ty6Ui5'),
    ('f-ipv6-keep', 'KEEP', 'label', 'addr 2001:db8:85a3:8d3:1319:8a2e:370:7348 ok'),
    ('f-ipv6-embed', 'CRED', 'label', 'addr 1:2:3:4:5:6:7:8 token=Zx9Qw8Er7Ty6Ui5'),
    ('f-ipv6-bracket', 'KEEP', 'label', 'host [::1]:8080 path'),
    ('f-time-cred', 'CRED', 'label', 'token 12:30:45 Zx9Qw8Er7Ty6Ui5'),
    ('f-time-keep', 'KEEP', 'label', 'run at 12:30:45 daily'),
    ('f-zerostop-many', 'CRED', 'label', 'verifier : : : : = Zx9Qw8Er7Ty6Ui5'),
    ('f-zerostop-qual', 'CRED', 'label', 'token : (a) : (b) : (c) = Zx9Qw8Er7Ty6Ui5'),
    ('f-zerostop-value', 'CRED', 'label', 'token = a : : Zx9Qw8Er7Ty6Ui5'),
    ('f-ipv6-short', 'CRED', 'label', 'token: 1:2:3 Zx9Qw8Er7Ty6Ui5'),
    ('f-logline', 'KEEP', 'label', 'contract.json: missing metadata: currency'),
    ('g-proven-empty', 'CRED', 'label', 'token=&page=2 Zx9Qw8Er7Ty6Ui5'),
    ('g-proven-empty2', 'CRED', 'label', 'token=&page=Zx9Qw8Er7Ty6Ui5'),
    ('g-marker-tail', 'CRED', 'label', 'page=2 [redacted-path] Zx9Qw8Er7Ty6Ui5'),
    ('g-marker-clean', 'CRED', 'label', 'token=[redacted-path]. Zx9Qw8Er7Ty6Ui5'),
    ('g-cue-url', 'CRED', 'label', 'token: https://x.test/?a=Zx9Qw8Er7Ty6Ui5'),
    ('g-cue-quoted', 'CRED', 'label', 'token: "abc" Zx9Qw8Er7Ty6Ui5'),
    ('g-cue-path', 'CRED', 'label', 'see /x/token=Zx9Qw8Er7Ty6Ui5 end'),
    ('g-public-gate', 'CRED', 'label', 'page=Zx9Qw8Er7Ty6Ui5'),
    ('g-public-gate2', 'CRED', 'label', 'lang=Zx9Qw8Er7Ty6Ui5'),  # FIX-R2-02: public scalar gate
    ('g-public-keep', 'KEEP', 'label', 'page=2&lang=en'),
    ('g-pending-blank', 'CRED', 'label', 'token =\n\nZx9Qw8Er7Ty6Ui5'),
    ('g-pending-assign', 'CRED', 'label', 'token =\npage=2 Zx9Qw8Er7Ty6Ui5'),
    ('g-started-unindented', 'RESIDUAL', 'label', 'token = correct\nZx9Qw8Er7Ty6Ui5'),
    ('g-blank-indent', 'CRED', 'label', 'token = correct\n\n  Zx9Qw8Er7Ty6Ui5'),
    ('h-benign-multi', 'KEEP', 'label', 'page=2, lang=en, sort=asc'),
    ('h-markdown', 'KEEP', 'label', 'see **report** for details'),
    ('h-code-span', 'KEEP', 'label', 'run `make test` now'),
    ('h-url-keep', 'KEEP', 'methodology_url', 'https://example.test/docs?page=2&lang=en'),
    ('h-json-keep', 'KEEP', 'label', '{"page": 2, "lang": "en"}'),
    ('h-benchmark', 'CRED', 'benchmark', 'token = a=b Zx9Qw8Er7Ty6Ui5'),
    ('h-fxfixing', 'CRED', 'fx_fixing', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('h-calendar', 'CRED', 'calendar_id', 'token = correct # token=Zx9Qw8Er7Ty6Ui5'),
    ('x01:fields', 'CRED', 'methodology+label+source', 'token = abc} Zx9Qw8Er7Ty6Ui5'),
    ('x01:warnings', 'CRED', 'warnings', 'token = abc} Zx9Qw8Er7Ty6Ui5'),
    ('x01:failure', 'CRED', 'failure-echo', 'token = abc} Zx9Qw8Er7Ty6Ui5'),
    ('x02:fields', 'CRED', 'methodology+label+source', 'token = abc page=2 Zx9Qw8Er7Ty6Ui5'),
    ('x02:warnings', 'CRED', 'warnings', 'token = abc page=2 Zx9Qw8Er7Ty6Ui5'),
    ('x02:failure', 'CRED', 'failure-echo', 'token = abc page=2 Zx9Qw8Er7Ty6Ui5'),
    ('x03:fields', 'CRED', 'methodology+label+source', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('x03:warnings', 'CRED', 'warnings', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('x03:failure', 'CRED', 'failure-echo', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('x04:fields', 'CRED', 'methodology+label+source', 'token=abc;Zx9Qw8Er7Ty6Ui5'),
    ('x04:warnings', 'CRED', 'warnings', 'token=abc;Zx9Qw8Er7Ty6Ui5'),
    ('x04:failure', 'CRED', 'failure-echo', 'token=abc;Zx9Qw8Er7Ty6Ui5'),
    ('s01', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('s02', 'CRED', 'label', 'Bearer abc Zx9Qw8Er7Ty6Ui5'),
    ('s03', 'CRED', 'label', 'Authorization: Basic correct Zx9Qw8Er7Ty6Ui5'),
    ('s04', 'CRED', 'label', 'Authorization: Bearer the Zx9Qw8Er7Ty6Ui5'),
    ('s05', 'CRED', 'label', 'Basic correct horse battery Zx9Qw8Er7Ty6Ui5'),
    ('s06', 'CRED', 'label', 'Negotiate correct Zx9Qw8Er7Ty6Ui5'),
    ('s07', 'CRED', 'label', 'Digest correct Zx9Qw8Er7Ty6Ui5'),
    ('s08', 'CRED', 'label', 'ApiKey correct Zx9Qw8Er7Ty6Ui5'),
    ('s09', 'CRED', 'label', 'Basic 2024 Zx9Qw8Er7Ty6Ui5'),
    ('s10', 'CRED', 'label', 'Basic correct Zx9Qw8Er7Ty6Ui5 Qw8Er7Ty6Ui5Zx9'),
    ('s11', 'CRED', 'label', 'basic correct Zx9Qw8Er7Ty6Ui5'),
    ('s12', 'CRED', 'label', 'Basic correct\n  Zx9Qw8Er7Ty6Ui5'),
    ('s13', 'CRED', 'label', 'Basic (a) correct Zx9Qw8Er7Ty6Ui5'),
    ('s14', 'CRED', 'label', 'Basic "correct" Zx9Qw8Er7Ty6Ui5'),
    ('s15', 'CRED', 'label', 'Token correct horse Zx9Qw8Er7Ty6Ui5'),
    ('s16', 'DOCCHECK', 'label', 'Basic correct horse battery staple'),
    ('s17', 'CRED', 'label', 'Basic correct, Zx9Qw8Er7Ty6Ui5'),
    ('s18', 'CRED', 'label', 'Bearer correct; Zx9Qw8Er7Ty6Ui5'),
    ('t01', 'DOCCHECK', 'label', 'token = correct #x Zx9Qw8Er7Ty6Ui5 Qw8Er7Ty6Ui5Zx9'),
    ('t02', 'DOCCHECK', 'label', 'token = correct #xy Zx9Qw8Er7Ty6Ui5'),
    ('t03', 'DOCCHECK', 'label', 'token = correct # x Zx9Qw8Er7Ty6Ui5'),
    ('t04', 'DOCCHECK', 'label', 'password = correct #note Zx9Qw8Er7Ty6Ui5'),
    ('t05', 'DOCCHECK', 'label', 'token = correct # Zx9Qw8Er7Ty6Ui5 tail'),
    ('t06', 'CRED', 'label', 'token = correct #x token=Zx9Qw8Er7Ty6Ui5'),
    ('t07', 'DOCCHECK', 'label', 'token = correct ## Zx9Qw8Er7Ty6Ui5'),
    ('t08', 'DOCCHECK', 'label', 'token = correct #x\nZx9Qw8Er7Ty6Ui5'),
    ('u01', 'DOCCHECK', 'label', 'q=Zx9Qw8Er7Ty6Ui5'),
    ('u02', 'DOCCHECK', 'label', 'sort=Zx9Qw8Er7Ty6Ui5'),
    ('u03', 'DOCCHECK', 'label', 'state=Zx9Qw8Er7Ty6Ui5'),
    ('u04', 'DOCCHECK', 'label', 'hash=Zx9Qw8Er7Ty6Ui5'),
    ('u05', 'DOCCHECK', 'label', 'dataset=Zx9Qw8Er7Ty6Ui5'),
    ('u06', 'DOCCHECK', 'methodology_url', 'lang=Zx9Qw8Er7Ty6Ui5'),
    ('u07', 'DOCCHECK', 'methodology_url', 'https://x.test/?lang=Zx9Qw8Er7Ty6Ui5'),
    ('u08', 'DOCCHECK', 'label', 'token = abc lang=Zx9Qw8Er7Ty6Ui5'),
    ('u09', 'DOCCHECK', 'label', 'year=Zx9Qw8Er7Ty6Ui5'),
    ('v01', 'DOCCHECK', 'label', 'token=abc Zx9Qw8Er7Ty6Ui5 Qw8Er7Ty6Ui5Zx9'),
    ('v02', 'DOCCHECK', 'label', 'password=abc Zx9Qw8Er7Ty6Ui5'),
    ('v03', 'DOCCHECK', 'label', 'token=abc correct Zx9Qw8Er7Ty6Ui5'),
    ('v04', 'DOCCHECK', 'label', 'token=abc123 Zx9Qw8Er7Ty6Ui5'),
    ('v05', 'RESIDUAL', 'label', 'token =abc Zx9Qw8Er7Ty6Ui5'),
    ('v06', 'DOCCHECK', 'label', 'token:abc Zx9Qw8Er7Ty6Ui5'),
    ('sx01:fields', 'CRED', 'methodology+label+source', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('sx01:warnings', 'CRED', 'warnings', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('sx01:failure', 'CRED', 'failure-echo', 'Basic correct horse Zx9Qw8Er7Ty6Ui5'),
    ('sx02:fields', 'CRED', 'methodology+label+source', 'token = correct #x Zx9Qw8Er7Ty6Ui5'),
    ('sx02:warnings', 'CRED', 'warnings', 'token = correct #x Zx9Qw8Er7Ty6Ui5'),
    ('sx02:failure', 'CRED', 'failure-echo', 'token = correct #x Zx9Qw8Er7Ty6Ui5'),
]


@pytest.mark.parametrize(
    "pid,category,field,shape", RECORDS, ids=[r[0] for r in RECORDS]
)
def test_confirm04i_record(pid, category, field, shape):
    if field in ("methodology+label+source", "warnings", "failure-echo"):
        if pid.startswith("sx02"):
            # B residual (comment word + tail) on every surface.
            assert _leaked(_render_placement(shape, field)), pid
            return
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
        elif expected == "residual":
            assert _leaked(rendered), pid
        else:
            assert exported == expected, pid
    else:  # pragma: no cover
        raise AssertionError(category)


# --- 04j adversarial: scheme plain-first (must mask) ---
SCHEME_PLAIN_MASKS = [
    f"Basic a b {NV}",  # two plain words
    f"Basic a b c d e {NV}",  # five plain words
    f"Bearer one two three four five {NV}",
    f"Basic correct 2024 horse {NV}",  # plain, numeric, plain, opaque
    f"Basic correct 2024 {NV}",
    f"see Basic correct {NV} for details",  # mid-prose
    f"note: Basic correct {NV}",  # after a label colon
    f"line one\nBasic correct {NV}",  # scheme at line start
    f'"Basic correct {NV}"',  # scheme inside quotes
    f"**Basic** correct {NV}",  # markdown emphasis on scheme
    f"`Basic correct {NV}`",  # code span
    f"**Basic correct {NV}**",  # markdown emphasis over segment
    f"  Basic correct {NV}",  # indented scheme
    f"\tBasic\tcorrect\t{NV}",  # tab-separated
    f"Basic correct\n\thorse\n\t{NV}",  # indented continuation chain
    f"Basic correct\n\n  {NV}",  # blank line then indented
    f"Basic, {NV}",  # delimiter-first operand
    f"Basic,{NV}",
    f"Basic; {NV}",
    f"Basic;{NV}",
    f"Basic , correct {NV}",
    f"Basic> {NV}",
    f"Basic>{NV}",
    f"Basic --- {NV}",
    f"Basic & {NV}",
    f"Basic (a) (b) correct {NV}",  # qualifiers then plain then opaque
    f"Basic [eu] correct horse {NV}",
    f"Basic (a) correct response={NV}",
    f"Basic correct [redacted-path] {NV}",  # plain, marker, opaque
    f'Basic correct "horse" {NV}',  # plain, quoted plain, opaque
    f"Basic correct foo={NV}",  # plain then unknown assignment
    f"Basic correct page=2 {NV}",  # plain then public assignment tail
    f"Basic correct lang=en {NV}",
    f"Basic correct token={NV}",  # plain then credential assignment
    f"Basic correct lang={NV}",  # scheme record attribute masks
    f"Basic correct response={NV}",  # bare item then attribute
    f"Basic correct horse response={NV}",  # two bare items then attribute
    f"Basic Bearer correct {NV}",  # nested scheme word operand
    f"Basic correct {NV} Bearer the {NV2}",  # two schemes
    f"Bearer the Basic correct {NV}",  # shared suffix across scheme scans
    f"Basic correct Bearer the {NV}",
    f"NTLM correct {NV}",
    f"api-key correct {NV}",
    f"BEARER correct {NV}",  # uppercase scheme
    f"bearer Correct {NV}",  # mixed-case plain word is opaque-shaped
]


@pytest.mark.parametrize("shape", SCHEME_PLAIN_MASKS)
def test_scheme_plain_first_masks(shape):
    _, rendered = _render(shape)
    assert not _leaked(rendered), shape


# --- 04j adversarial: plain-only scheme segments stay prose ---
# A plain-only segment is a scheme segment (same line, plus indented
# continuations) whose operands are all ordinary words: no digit,
# mixed-case, dot, quoted/wrapped structured operand, assignment
# structure, or marker. Numeric operands are structured, so
# "Basic correct 2024 report" masks through 2024 (see
# test_scheme_plain_first_boundaries).
SCHEME_PLAIN_PRESERVED = [
    "the basic plan is active",
    "Basic correct (horse)",  # trailing qualifier group only
    'Basic correct "horse"',  # quoted plain word only
    "the basic plan\n2024 report",  # unindented newline ends segment
    "password correct horse battery staple",  # cue plain-only segment
    "the password is correct",
    "my token is valid",
    "Basic correct horse battery staple",
]


@pytest.mark.parametrize("shape", SCHEME_PLAIN_PRESERVED)
def test_scheme_plain_only_preserved(shape):
    exported, _ = _render(shape)
    assert exported == shape, shape


SCHEME_PLAIN_BOUNDARIES = [
    (f"Basic correct {NV} report", "[redacted-path] report"),
    (f"Basic correct {NV} extra {NV2} tail", "[redacted-path] tail"),
    ("Basic correct 2024 report", "[redacted-path] report"),
    ("Basic correct 2024", "[redacted-path]"),
    (f"Basic correct\n{NV}", f"Basic correct\n{NV}"),  # unindented-newline residual
    (f"Basic correct\n\n{NV}", f"Basic correct\n\n{NV}"),  # unindented after blank line
    (f"Authorization: Basic correct\n{NV}", f"[redacted-path]\n{NV}"),
    (f"see Basic correct {NV} for details", "see [redacted-path] for details"),
]


@pytest.mark.parametrize("shape,expected", SCHEME_PLAIN_BOUNDARIES)
def test_scheme_plain_first_boundaries(shape, expected):
    exported, _ = _render(shape)
    assert exported == expected, shape


# --- 04j pattern audit: cue scan plain-first (must mask) ---
CUE_PLAIN_MASKS = [
    f"password correct {NV}",
    f"secret correct horse {NV}",
    f"api_key correct {NV}",
    f"token is {NV}",
    f"my token is {NV}",
    f"token correct {NV}",
    f"password correct 2024 {NV}",  # plain, numeric, opaque
    f"password\tcorrect {NV}",  # structured gap (pre-existing)
    f"token: Basic correct {NV}",  # cue operator + scheme plain-first
    f'password: "correct horse" {NV}',  # cue quoted-operand deferral
    f"token: page=2 {NV}",  # cue assignment-head deferral
    f"token: [redacted-path] {NV}",  # cue marker deferral
    f"token: https://x.test/?a={NV}",  # cue :// deferral
]


@pytest.mark.parametrize("shape", CUE_PLAIN_MASKS)
def test_cue_plain_first_masks(shape):
    _, rendered = _render(shape)
    assert not _leaked(rendered), shape


def test_cue_plain_first_boundary():
    exported, _ = _render(f"password correct {NV} report")
    assert exported == "[redacted-path] report"


# --- 04j pattern audit: Authorization record plain-first ---
AUTH_PLAIN_MASKS = [
    f"Authorization: Basic correct horse {NV}",
    f"Authorization: Bearer the {NV}",
    f"Authorization: correct {NV}",
    f"Authorization: correct horse battery {NV}",
    f"Authorization: Basic correct\n  {NV}",
    f"Authorization: Digest correct response={NV}",
    f"Authorization: Custom correct a=1 {NV}",
]


@pytest.mark.parametrize("shape", AUTH_PLAIN_MASKS)
def test_authorization_plain_first_masks(shape):
    _, rendered = _render(shape)
    assert not _leaked(rendered), shape


# --- 04j pattern audit: assignment/public-gate full-extent proofs ---
AUDIT_MASKS = [
    f"lang=en {NV}",  # public gate judges the full extent
    f"page=2 [redacted-path] {NV}",  # marker trim keeps later operand
    f"lang=en [redacted-path] {NV}",
    f"lang=en token={NV}",  # following credential head gated separately
    f"Token: en {NV}",  # scheme public-assignment deferral
    f"Basic [redacted-path] {NV}",  # scheme marker-clean deferral
    f"Token: page=2 {NV}",  # scheme assigned-head deferral
    f"Token: lang=en {NV}",
    f"token = correct horse {NV}",  # spaced credential extent scans past plain
    f"token = correct page=2 {NV}",  # public head tail judged by its gate
    f"see /x/token={NV} end",  # assignment-shaped path segment
]


@pytest.mark.parametrize("shape", AUDIT_MASKS)
def test_pattern_audit_masks(shape):
    _, rendered = _render(shape)
    assert not _leaked(rendered), shape


def test_pattern_audit_url_masks():
    for shape in (
        f"https://x.test/?q=Basic%20correct%20{NV}",
        f"https://x.test/?foo={NV}",  # unknown URL name default-denies
        f"https://x.test/?page=2&token={NV}",
        f"https://user:{NV}@x.test/p",  # userinfo governed by URL layer
    ):
        _, rendered = _render(shape, "methodology_url")
        assert not _leaked(rendered), shape


def test_pattern_audit_url_preserved():
    exported, _ = _render("https://x.test/?q=paris&lang=en", "methodology_url")
    assert exported == "https://x.test/?q=paris&lang=en"


# --- 04j documented residuals pinned (B, C, D, boundaries) ---
RESIDUAL_EXPORTED = [
    (f"Basic correct #x {NV}", f"Basic correct #x {NV}"),  # B: scheme comment word + tail
    (f"Basic correct #note {NV}", f"Basic correct #note {NV}"),  # B
    (f"Basic correct # x {NV}", f"Basic correct # x {NV}"),  # B
    (f"token:correct {NV}", f"[redacted-path] {NV}"),  # D: attached scalar tail
    (f"Token:correct {NV}", f"[redacted-path] {NV}"),  # D via scheme word
    (f"token =abc {NV}", f"[redacted-path] {NV}"),  # D
    (f"foo={NV}", f"foo={NV}"),  # substring-free name in plain text
]


@pytest.mark.parametrize("shape,expected", RESIDUAL_EXPORTED)
def test_documented_residuals_pinned(shape, expected):
    exported, _ = _render(shape)
    assert exported == expected, shape


def test_bare_credential_shaped_path_segment_masks():
    # FIX-R2-02 masks a credential-shaped bare path segment.
    exported, rendered = _render(f"https://x.test/token/{NV}", "methodology_url")
    assert MARKER in exported
    assert not _leaked(rendered)


def test_structural_closer_boundary():
    # A structural closer ends the scheme segment; a bare opaque
    # token after it has no cue, assignment, or scheme in its own
    # segment (extent class 3 plus the bare-token scope boundary).
    exported, _ = _render(f"Basic correct}} {NV}")
    assert exported == f"Basic correct}} {NV}"


# --- 04j unit proofs for the two changed scanners ---
def test_scheme_scan_plain_first_unit():
    from basismatch.io import _scan_auth_schemes

    text = f"Basic correct {NV} report"
    masks = _scan_auth_schemes(text)
    assert masks and masks[0][0] == 0 and text[masks[0][1]:] == " report"
    assert _scan_auth_schemes("Basic correct horse battery staple") == []


def test_cue_scan_plain_first_unit():
    from basismatch.io import _scan_credential_cues

    for text in (f"password correct {NV} report", f"token: Basic correct {NV}"):
        spans = [(i, i + 1) for i in range(len(text))]
        masks = _scan_credential_cues(text, spans, text, glued=False, base_text=text)
        assert any(end >= text.index(NV) + len(NV) for _, end in masks), text
    text = "password correct horse battery staple"
    spans = [(i, i + 1) for i in range(len(text))]
    assert _scan_credential_cues(text, spans, text, glued=False, base_text=text) == []
```
