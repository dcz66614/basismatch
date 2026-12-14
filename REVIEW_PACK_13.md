# Review Pack 13

## `tests/integration/test_fix_r1_04i_extent.py`
````
"""FIX-R1-04i: segment-boundary value extent and fail-closed gates.

Regression matrix converted from the 04h re-confirmer corpora
(confirm04h_probes.json 179 + confirm04h_supplement.json 60 +
confirm04h_supplement2.json 14 = 253 records), plus 04i adversarial
probes aimed at the two surviving patterns generically: value-extent
termination attempts (structured first operands, marker text, comment
and closer separators) and gate-rejection attempts (tight-split bound
refusals at every length and spacing, qualifier-blocked name scans).

All fake values are neutral (no credential substring) so a value
cannot mask itself through the credential-cue scan. CRED assertions
run against reader views of the exported JSON (percent-decode,
HTML-unescape, tag-strip, invisible-strip, NFKC), matching the
confirmer method. RESIDUAL records pin documented residuals: the
fake value is expected to survive exactly as documented.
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


# DOCCHECK expectations after 04i: "mask" (no fake survives),
# "preserve" (byte-identical), "residual" (documented leak pinned),
# or an exact exported string.
DOCCHECK_EXPECTED = {
    "c-quoted-spaced-tail": "mask",
    "c-marker-only": "preserve",
    "c-indent-blankline": "mask",
    "d-prose-header": "the [redacted-path]",
    "d-prose-see": "[redacted-path]",
    "d-scheme-title-prose": "preserve",
    "e-tight-public": "[redacted-path]",
    "e-nl-after-op": "mask",
    "e-nl-before-op": "mask",
    "e-nl-attached-op": "mask",
    "e-nl-colon": "mask",
    "f-key-value": "[redacted-path]",
    "f-winpath": "mask",
    "f-from-c-spaced": "from: [redacted-path]",
    "f-colon-chain": "[redacted-path]",
    "f-segment-bound": "page=2 [redacted-path] page=3",
    "f-segment-prose": "see [redacted-path] for details",
    "f-long-benign": "segment",
    "f-token-2024": "[redacted-path] report",
    "u01": "residual",
    "u02": "mask",
    "u03": "mask",
    "u05": "mask",
    "r13": "[redacted-path]",
    "r14": "[redacted-path]",
}
RECORDS = [
    ('a-paren5', 'CRED', 'label', 'api_key (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('a-paren10', 'CRED', 'label', 'api_key (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('a-paren25', 'CRED', 'label', 'api_key (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('a-paren50', 'CRED', 'label', 'api_key (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('a-comma10', 'CRED', 'label', 'token, a, a, a, a, a, a, a, a, a, a = Zx9Qw8Er7Ty6Ui5'),
    ('a-semi10', 'CRED', 'label', 'api_key; a; a; a; a; a; a; a; a; a; a = Zx9Qw8Er7Ty6Ui5'),
    ('a-comma25', 'CRED', 'label', 'token, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a, a = Zx9Qw8Er7Ty6Ui5'),
    ('a-semi25', 'CRED', 'label', 'api_key; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a; a = Zx9Qw8Er7Ty6Ui5'),
    ('a-bracket10', 'CRED', 'label', 'secret [x] [x] [x] [x] [x] [x] [x] [x] [x] [x] = Zx9Qw8Er7Ty6Ui5'),
    ('a-mixed-qual', 'CRED', 'label', 'password (prod), [eu]; {v2} (a) (b) (c) (d) (e) = Zx9Qw8Er7Ty6Ui5'),
    ('a-qual-credword', 'CRED', 'label', 'api_key (token) (a) (b) (c) (d) (e) = Zx9Qw8Er7Ty6Ui5'),
    ('a-split11', 'CRED', 'label', 'a-c-c-e-s-s-t-o-k-e-n=Zx9Qw8Er7Ty6Ui5'),
    ('a-split-cc10', 'CRED', 'label', 'a\x01c\x01c\x01e\x01s\x01s\x01t\x01o\x01k\x01e\x01n=Zx9Qw8Er7Ty6Ui5'),
    ('a-split-tag8', 'CRED', 'label', 'a<b>c</b>c<b>e</b>s<b>s</b>t<b>o</b>k<b>e</b>n=Zx9Qw8Er7Ty6Ui5'),
    ('a-split-dot12', 'CRED', 'label', 'c.l.i.e.n.t.s.e.c.r.e.t=Zx9Qw8Er7Ty6Ui5'),
    ('a-cuejoin-spaced', 'CRED', 'label', 't o k e n = Zx9Qw8Er7Ty6Ui5'),
    ('a-cuejoin-spaced11', 'CRED', 'label', 'a c c e s s t o k e n = Zx9Qw8Er7Ty6Ui5'),
    ('a-cuejoin-noop', 'CRED', 'label', 't o k e n Zx9Qw8Er7Ty6Ui5'),
    ('a-cuejoin-mixed', 'CRED', 'label', 'tok en = Zx9Qw8Er7Ty6Ui5'),
    ('a-value20', 'CRED', 'label', 'token = a b c d e f g h i j k l m n o p q r s t Zx9Qw8Er7Ty6Ui5'),
    ('a-value-comma20', 'CRED', 'label', 'token = x, x, x, x, x, x, x, x, x, x, x, x, x, x, x, x, x, x, x, x, Zx9Qw8Er7Ty6Ui5'),
    ('a-value-semi15', 'CRED', 'label', 'password = w; w; w; w; w; w; w; w; w; w; w; w; w; w; w; Zx9Qw8Er7Ty6Ui5'),
    ('a-schemequal5', 'CRED', 'label', 'Bearer (a) (a) (a) (a) (a) Zx9Qw8Er7Ty6Ui5'),
    ('a-schemequal10', 'CRED', 'label', 'Bearer (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) Zx9Qw8Er7Ty6Ui5'),
    ('a-schemequal-bracket', 'CRED', 'label', 'Basic [a] [b] [c] [d] [e] Zx9Qw8Er7Ty6Ui5'),
    ('b-nested-tags', 'CRED', 'label', '<b><i>tok</i>en</b>=Zx9Qw8Er7Ty6Ui5'),
    ('b-tag-attr-eq', 'CRED', 'label', '<a href="x?y=1">token=Zx9Qw8Er7Ty6Ui5</a>'),
    ('b-tag-attr-cred', 'CRED', 'label', '<a href="token=Zx9Qw8Er7Ty6Ui5">x</a>'),
    ('b-tag-attr-amp', 'CRED', 'label', '<a href="?a=1&amp;token=Zx9Qw8Er7Ty6Ui5">x</a>'),
    ('b-div-split', 'CRED', 'label', '<div data-x="1">tok<span>en</span>=Zx9Qw8Er7Ty6Ui5</div>'),
    ('b-md-link', 'CRED', 'label', '[token](https://example.test)=Zx9Qw8Er7Ty6Ui5'),
    ('b-md-image', 'CRED', 'label', '![alt](token=Zx9Qw8Er7Ty6Ui5)'),
    ('b-md-ref', 'CRED', 'label', '[token][r]=Zx9Qw8Er7Ty6Ui5'),
    ('b-md-refdef', 'CRED', 'label', '[r]: https://example.test/?token=Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-after', 'CRED', 'label', 'token=Zx9Qw8Er7Ty6Ui5<!-- comment -->'),
    ('b-comment-before-val', 'CRED', 'label', 'token=<!--c-->Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-in-name2', 'CRED', 'label', 'token<!-- c --> = Zx9Qw8Er7Ty6Ui5'),
    ('b-comment-in-value', 'CRED', 'label', 'token = correct<!--x--> Zx9Qw8Er7Ty6Ui5'),
    ('b-cdata', 'CRED', 'label', '<![CDATA[token=Zx9Qw8Er7Ty6Ui5]]>'),
    ('b-entity-tag', 'CRED', 'label', '&lt;b&gt;token=Zx9Qw8Er7Ty6Ui5'),
    ('b-entity-tag-split', 'CRED', 'label', '&lt;i&gt;tok&lt;/i&gt;en=Zx9Qw8Er7Ty6Ui5'),
    ('b-md-table', 'CRED', 'label', '| token | Zx9Qw8Er7Ty6Ui5 |'),
    ('b-md-table2', 'CRED', 'label', '| name | value |\n| token | Zx9Qw8Er7Ty6Ui5 |'),
    ('b-blockquote', 'CRED', 'label', '> token=Zx9Qw8Er7Ty6Ui5'),
    ('b-codefence', 'CRED', 'label', '```\ntoken=Zx9Qw8Er7Ty6Ui5\n```'),
    ('b-inline-code', 'CRED', 'label', '`token=Zx9Qw8Er7Ty6Ui5`'),
    ('b-pre-spaced', 'CRED', 'label', '<pre>token = correct Zx9Qw8Er7Ty6Ui5</pre>'),
    ('b-tag-unclosed', 'CRED', 'label', '<b token=Zx9Qw8Er7Ty6Ui5'),
    ('b-tag-space', 'CRED', 'label', '< b >tok< /b >en=Zx9Qw8Er7Ty6Ui5'),
    ('b-svg-attr', 'CRED', 'label', '<svg><a xlink:href="?token=Zx9Qw8Er7Ty6Ui5">x</a></svg>'),
    ('b-md-bold-spaced', 'CRED', 'label', '**token** = correct Zx9Qw8Er7Ty6Ui5'),
    ('b-html-entity-name', 'CRED', 'label', '&#116;&#111;&#107;&#101;&#110;=Zx9Qw8Er7Ty6Ui5'),
    ('c-value-assign', 'CRED', 'label', 'token = a=b Zx9Qw8Er7Ty6Ui5'),
    ('c-value-assign2', 'CRED', 'label', 'token = a=b'),
    ('c-quoted-attached', 'CRED', 'label', 'token = "a"Zx9Qw8Er7Ty6Ui5'),
    ('c-quoted-spaced-tail', 'DOCCHECK', 'label', 'token = "a" Zx9Qw8Er7Ty6Ui5'),
    ('c-squoted-attached', 'CRED', 'label', "token = 'a'Zx9Qw8Er7Ty6Ui5"),
    ('c-bracket-end', 'CRED', 'label', 'token = [a]Zx9Qw8Er7Ty6Ui5'),
    ('c-paren-end', 'CRED', 'label', 'token = (a) Zx9Qw8Er7Ty6Ui5'),
    ('c-marker-literal', 'CRED', 'label', 'token=[redacted-path]Zx9Qw8Er7Ty6Ui5'),
    ('c-marker-literal-spaced', 'CRED', 'label', 'token = [redacted-path] Zx9Qw8Er7Ty6Ui5'),
    ('c-marker-mid', 'CRED', 'label', 'token = x[redacted-path] Zx9Qw8Er7Ty6Ui5'),
    ('c-marker-only', 'DOCCHECK', 'label', 'token=[redacted-path]'),
    ('c-benign-assign-in-value', 'CRED', 'label', 'password = page=2 Zx9Qw8Er7Ty6Ui5'),
    ('c-benign-assign-mid', 'CRED', 'label', 'token = correct page=2 Zx9Qw8Er7Ty6Ui5'),
    ('c-benign-assign-end', 'CRED', 'label', 'token = correct page=2'),
    ('c-value-colon-assign', 'CRED', 'label', 'token = note: Zx9Qw8Er7Ty6Ui5'),
    ('c-indent-tab', 'CRED', 'label', 'token = correct\n\tZx9Qw8Er7Ty6Ui5'),
    ('c-indent-mixed', 'CRED', 'label', 'token = correct\n \t Zx9Qw8Er7Ty6Ui5'),
    ('c-indent-blankline', 'DOCCHECK', 'label', 'token = correct\n\n Zx9Qw8Er7Ty6Ui5'),
    ('c-indent-two-lines', 'CRED', 'label', 'token = correct\n  horse\n\tZx9Qw8Er7Ty6Ui5'),
    ('c-value-url', 'CRED', 'label', 'token = https://example.test/cb?x=1 Zx9Qw8Er7Ty6Ui5'),
    ('c-value-eq-chain', 'CRED', 'label', 'token = a=b=c Zx9Qw8Er7Ty6Ui5'),
    ('c-value-quote-mid', 'CRED', 'label', 'token = a"b Zx9Qw8Er7Ty6Ui5'),
    ('c-value-unterminated-quote', 'CRED', 'label', 'token = "correct Zx9Qw8Er7Ty6Ui5'),
    ('c-nested-assign7', 'CRED', 'label', 'token=token=token=token=token=token=token=Zx9Qw8Er7Ty6Ui5'),
    ('d-lower', 'CRED', 'label', 'authorization: Zx9Qw8Er7Ty6Ui5'),
    ('d-noscheme', 'CRED', 'label', 'Authorization: Zx9Qw8Er7Ty6Ui5'),
    ('d-tab', 'CRED', 'label', 'Authorization:\tZx9Qw8Er7Ty6Ui5'),
    ('d-bearer-tab', 'CRED', 'label', 'Authorization: Bearer\tZx9Qw8Er7Ty6Ui5'),
    ('d-fold-tab', 'CRED', 'label', 'Authorization: Bearer\n\tZx9Qw8Er7Ty6Ui5'),
    ('d-multi', 'CRED', 'label', 'Authorization: Bearer Zx9Qw8Er7Ty6Ui5 Authorization: Basic Qw8Er7Ty6Ui5Zx9'),
    ('d-json', 'CRED', 'label', '{"Authorization": "Zx9Qw8Er7Ty6Ui5"}'),
    ('d-json-bearer', 'CRED', 'label', '{"authorization":"Bearer Zx9Qw8Er7Ty6Ui5"}'),
    ('d-proxy', 'CRED', 'label', 'Proxy-Authorization: Zx9Qw8Er7Ty6Ui5'),
    ('d-proxy-custom', 'CRED', 'label', 'Proxy-Authorization: Custom a=1, response=Zx9Qw8Er7Ty6Ui5'),
    ('d-digest-tail', 'CRED', 'label', 'Authorization: Digest username="u", response="Zx9Qw8Er7Ty6Ui5", qop=auth'),
    ('d-custom-deep', 'CRED', 'label', 'Authorization: Custom a=1, b=2, c=3, d=4, response=Zx9Qw8Er7Ty6Ui5'),
    ('d-fold-comma', 'CRED', 'label', 'Authorization: Custom a=1,\nresponse=Zx9Qw8Er7Ty6Ui5'),
    ('d-fold-comma-indent', 'CRED', 'label', 'Authorization: Custom a=1,\n  response=Zx9Qw8Er7Ty6Ui5'),
    ('d-prose-header', 'DOCCHECK', 'label', 'the Authorization: header is required'),
    ('d-prose-see', 'DOCCHECK', 'label', 'Authorization: see the docs'),
    ('d-scheme-lower-opaque', 'CRED', 'label', 'bearer Zx9Qw8Er7Ty6Ui5'),
    ('d-scheme-title-prose', 'DOCCHECK', 'label', 'Bearer bonds are debt instruments'),
    ('d-auth-eq', 'CRED', 'label', 'Authorization=Zx9Qw8Er7Ty6Ui5'),
    ('d-auth-colon-spaced-val', 'CRED', 'label', 'Authorization: Custom Zx9Qw8Er7Ty6Ui5 extra'),
    ('e-decode4-url', 'CRED', 'methodology_url', 'https://example.test/x?token%2525253DZx9Qw8Er7Ty6Ui5'),
    ('e-decode4-label', 'CRED', 'label', 'token%2525253DZx9Qw8Er7Ty6Ui5'),
    ('e-decode4-inner', 'CRED', 'methodology_url', 'https://example.test/x?q=token%2525253DZx9Qw8Er7Ty6Ui5'),
    ('e-decode5-name', 'CRED', 'methodology_url', 'https://example.test/x?tok%2525252565n=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-z15', 'CRED', 'label', 'verifier:zzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-z14', 'CRED', 'label', 'verifier:zzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-z20', 'CRED', 'label', 'assertion:zzzzzzzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-quote', 'CRED', 'label', 'verifier"zzzzzzzzzzzzzzz"=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-brace', 'CRED', 'label', 'verifier{zzzzzzzzzzzzzzz}=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-eq', 'CRED', 'label', 'verifier=zzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-splitname', 'CRED', 'label', 't:o:k:e:n:zzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-spaced', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-colonfinal', 'CRED', 'label', 'verifier:zzzzzzzzzzzzzzz:Zx9Qw8Er7Ty6Ui5'),
    ('e-tight-public', 'DOCCHECK', 'label', 'page:zzzzzzzzzzzzzzz=2'),
    ('e-pairname12-url', 'CRED', 'methodology_url', 'https://example.test/x?Ab3dEf7Gh9Jk=Zx9Qw8Er7Ty6Ui5&page=2'),
    ('e-pairname15-url', 'CRED', 'methodology_url', 'https://example.test/x?Ab3dEf7Gh9JkLm5=Zx9Qw8Er7Ty6Ui5&page=2'),
    ('e-bareflag12-url', 'CRED', 'methodology_url', 'https://example.test/x?Ab3dEf7Gh9Jk&page=2'),
    ('e-pairname-label', 'RESIDUAL', 'label', 'Ab3dEf7Gh9Jk=Zx9Qw8Er7Ty6Ui5'),
    ('e-nl-after-value', 'RESIDUAL', 'label', 'token = correct\nZx9Qw8Er7Ty6Ui5'),
    ('e-nl-after-op', 'DOCCHECK', 'label', 'token =\nZx9Qw8Er7Ty6Ui5'),
    ('e-nl-before-op', 'DOCCHECK', 'label', 'token\n= Zx9Qw8Er7Ty6Ui5'),
    ('e-nl-attached-op', 'DOCCHECK', 'label', 'token=\nZx9Qw8Er7Ty6Ui5'),
    ('e-nl-colon', 'DOCCHECK', 'label', 'token:\nZx9Qw8Er7Ty6Ui5'),
    ('e-crlf', 'RESIDUAL', 'label', 'token = correct\r\nZx9Qw8Er7Ty6Ui5'),
    ('e-nl-page-after', 'RESIDUAL', 'label', 'token = correct\nZx9Qw8Er7Ty6Ui5 page=2'),
    ('f-time', 'KEEP', 'label', 'meeting at 12:30 today'),
    ('f-ratio', 'KEEP', 'label', 'ratio 3:2 linking'),
    ('f-page-colon', 'KEEP', 'label', 'page: 2'),
    ('f-note', 'KEEP', 'label', 'note: see appendix'),
    ('f-url-port', 'KEEP', 'label', 'see https://example.test:8080/path for details'),
    ('f-from-alice', 'KEEP', 'label', 'from: alice'),
    ('f-key-value', 'DOCCHECK', 'label', 'key: value'),
    ('f-winpath', 'DOCCHECK', 'label', 'C:\\Users\\sam\\file.txt'),
    ('f-ipv6', 'KEEP', 'label', 'the address fe80:0:0:0:0:0:0:1 is link-local'),
    ('f-json-benign', 'KEEP', 'label', '{"page": 2}'),
    ('f-json-benign2', 'KEEP', 'label', '{"name": "paris", "page": 2}'),
    ('f-json-extra', 'DOCMASK', 'label', '{"page": 2 extra}'),
    ('f-q-paris', 'KEEP', 'label', 'q: paris'),
    ('f-q-slash', 'DOCMASK', 'label', 'q: a/b'),
    ('f-from-c', 'DOCMASK', 'label', 'from:C:value'),
    ('f-from-c-spaced', 'DOCCHECK', 'label', 'from: C: value'),
    ('f-time-colon', 'KEEP', 'label', 'time: 10:30'),
    ('f-colon-chain', 'DOCCHECK', 'label', 'a:b:c:d'),
    ('f-note-page', 'KEEP', 'label', 'note: page 2 of 5'),
    ('f-status', 'KEEP', 'label', 'status: OK'),
    ('f-bold-status', 'KEEP', 'label', '**Status**: OK'),
    ('f-score', 'KEEP', 'label', 'score = 3'),
    ('f-my-token', 'KEEP', 'label', 'my token is valid'),
    ('f-tokenizer', 'KEEP', 'label', 'the tokenizer is fast'),
    ('f-bearer-fund', 'KEEP', 'label', 'the bearer fund grows'),
    ('f-segment-bound', 'DOCCHECK', 'label', 'page=2 token=Zx9Qw8Er7Ty6Ui5 page=3'),
    ('f-segment-prose', 'DOCCHECK', 'label', 'see token=Zx9Qw8Er7Ty6Ui5 for details'),
    ('f-long-benign', 'DOCCHECK', 'label', 'The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. The quarterly report covers returns and methodology in detail. token=Zx9Qw8Er7Ty6Ui5 See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. See the appendix for the full methodology discussion. '),
    ('f-token-2024', 'DOCCHECK', 'label', 'Token 2024 report'),
    ('f-table-time', 'KEEP', 'label', '| 12:30 | 3:2 |'),
    ('f-url-benign', 'KEEP', 'methodology_url', 'https://example.test/method?page=2&q=paris&lang=en'),
    ('x01:fields', 'CRED', 'methodology+label+source', '<b><i>tok</i>en</b>=Zx9Qw8Er7Ty6Ui5'),
    ('x01:warnings', 'CRED', 'warnings', '<b><i>tok</i>en</b>=Zx9Qw8Er7Ty6Ui5'),
    ('x01:failure', 'CRED', 'failure-echo', '<b><i>tok</i>en</b>=Zx9Qw8Er7Ty6Ui5'),
    ('x02:fields', 'CRED', 'methodology+label+source', 'api_key (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('x02:warnings', 'CRED', 'warnings', 'api_key (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('x02:failure', 'CRED', 'failure-echo', 'api_key (a) (a) (a) (a) (a) (a) (a) (a) (a) (a) = Zx9Qw8Er7Ty6Ui5'),
    ('x03:fields', 'CRED', 'methodology+label+source', 'token = a=b Zx9Qw8Er7Ty6Ui5'),
    ('x03:warnings', 'CRED', 'warnings', 'token = a=b Zx9Qw8Er7Ty6Ui5'),
    ('x03:failure', 'CRED', 'failure-echo', 'token = a=b Zx9Qw8Er7Ty6Ui5'),
    ('x04:fields', 'CRED', 'methodology+label+source', 'Authorization: Custom a=1,\nresponse=Zx9Qw8Er7Ty6Ui5'),
    ('x04:warnings', 'CRED', 'warnings', 'Authorization: Custom a=1,\nresponse=Zx9Qw8Er7Ty6Ui5'),
    ('x04:failure', 'CRED', 'failure-echo', 'Authorization: Custom a=1,\nresponse=Zx9Qw8Er7Ty6Ui5'),
    ('x05:fields', 'CRED', 'methodology+label+source', 'verifier:zzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('x05:warnings', 'CRED', 'warnings', 'verifier:zzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('x05:failure', 'CRED', 'failure-echo', 'verifier:zzzzzzzzzzzzzzz=Zx9Qw8Er7Ty6Ui5'),
    ('x06:fields', 'CRED', 'methodology+label+source', 'token =\nZx9Qw8Er7Ty6Ui5'),
    ('x06:warnings', 'CRED', 'warnings', 'token =\nZx9Qw8Er7Ty6Ui5'),
    ('x06:failure', 'CRED', 'failure-echo', 'token =\nZx9Qw8Er7Ty6Ui5'),
    ('x07:fields', 'CRED', 'methodology+label+source', '| token | Zx9Qw8Er7Ty6Ui5 |'),
    ('x07:warnings', 'CRED', 'warnings', '| token | Zx9Qw8Er7Ty6Ui5 |'),
    ('x07:failure', 'CRED', 'failure-echo', '| token | Zx9Qw8Er7Ty6Ui5 |'),
    ('x08:fields', 'CRED', 'methodology+label+source', 'password = page=2 Zx9Qw8Er7Ty6Ui5'),
    ('x08:warnings', 'CRED', 'warnings', 'password = page=2 Zx9Qw8Er7Ty6Ui5'),
    ('x08:failure', 'CRED', 'failure-echo', 'password = page=2 Zx9Qw8Er7Ty6Ui5'),
    ('x09-benchmark', 'CRED', 'label', 'tok<b>en=Zx9Qw8Er7Ty6Ui5'),
    ('x10-fx', 'CRED', 'fx_fixing', 'token = correct Zx9Qw8Er7Ty6Ui5'),
    ('x11-calendar', 'CRED', 'calendar_id', 'Bearer (a) (b) (c) (d) (e) Zx9Qw8Er7Ty6Ui5'),
    ('s01', 'CRED', 'label', 'token = foo=bar Zx9Qw8Er7Ty6Ui5'),
    ('s02', 'CRED', 'label', 'token = foo=bar baz Zx9Qw8Er7Ty6Ui5'),
    ('s03', 'CRED', 'label', 'password = abc=def Zx9Qw8Er7Ty6Ui5'),
    ('s04', 'CRED', 'label', 'token = abc== Zx9Qw8Er7Ty6Ui5'),
    ('s05', 'CRED', 'label', 'token = a:b Zx9Qw8Er7Ty6Ui5'),
    ('s06', 'CRED', 'label', 'token = a;b Zx9Qw8Er7Ty6Ui5'),
    ('s07', 'CRED', 'label', 'token = a,b Zx9Qw8Er7Ty6Ui5'),
    ('s08', 'CRED', 'label', 'token = {"a":1} Zx9Qw8Er7Ty6Ui5'),
    ('s09', 'CRED', 'label', 'token = [1,2] Zx9Qw8Er7Ty6Ui5'),
    ('s10', 'CRED', 'label', 'token = a/b Zx9Qw8Er7Ty6Ui5'),
    ('s11', 'CRED', 'label', 'token = x=1 y=2 Zx9Qw8Er7Ty6Ui5'),
    ('s12', 'CRED', 'label', 'token: a=b Zx9Qw8Er7Ty6Ui5'),
    ('s13', 'CRED', 'label', 'token = a=b, Zx9Qw8Er7Ty6Ui5'),
    ('s14', 'CRED', 'label', 'token = a=b; Zx9Qw8Er7Ty6Ui5'),
    ('s15', 'CRED', 'label', 'token = https://example.test/cb Zx9Qw8Er7Ty6Ui5'),
    ('s16', 'CRED', 'label', 'token = example.test/cb?x=1 Zx9Qw8Er7Ty6Ui5'),
    ('s17', 'CRED', 'label', 'token = a=b Zx9Qw8Er7Ty6Ui5 Qw8Er7Ty6Ui5Zx9'),
    ('s18', 'CRED', 'label', '<b>token</b> = a=b Zx9Qw8Er7Ty6Ui5'),
    ('s19', 'CRED', 'label', 'token = <b>a=b</b> Zx9Qw8Er7Ty6Ui5'),
    ('s20', 'CRED', 'label', 'token = lang=en Zx9Qw8Er7Ty6Ui5'),
    ('s21', 'CRED', 'label', 'token = a=b'),
    ('s22', 'CRED', 'label', 'token = ab Zx9Qw8Er7Ty6Ui5'),
    ('s23', 'CRED', 'methodology_url', 'token = a=b Zx9Qw8Er7Ty6Ui5'),
    ('s24', 'CRED', 'label', 'secret = a=b Zx9Qw8Er7Ty6Ui5'),
    ('s25', 'CRED', 'label', 'token = a==b Zx9Qw8Er7Ty6Ui5'),
    ('s26', 'CRED', 'label', 'token = a=>b Zx9Qw8Er7Ty6Ui5'),
    ('s27', 'CRED', 'label', 'token = a->b Zx9Qw8Er7Ty6Ui5'),
    ('t01', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t02', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t03', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t04', 'CRED', 'label', 'token : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t05', 'CRED', 'label', 'password : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t06', 'CRED', 'label', 'secret : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t07', 'CRED', 'label', 'api_key : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t08', 'CRED', 'label', 'session : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t09', 'CRED', 'label', 'assertion : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t10', 'CRED', 'label', 'verifier: zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t11', 'CRED', 'label', 'verifier :zzzzzzzzzzzzzzz= Zx9Qw8Er7Ty6Ui5'),
    ('t12', 'CRED', 'label', 'verifier " zzzzzzzzzzzzzzz " = Zx9Qw8Er7Ty6Ui5'),
    ('t13', 'CRED', 'label', 'verifier { zzzzzzzzzzzzzzz } = Zx9Qw8Er7Ty6Ui5'),
    ('t14', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzz : Zx9Qw8Er7Ty6Ui5'),
    ('t15', 'CRED', 'label', 'verifier\t:\tzzzzzzzzzzzzzzz\t=\tZx9Qw8Er7Ty6Ui5'),
    ('t16', 'CRED', 'label', 'verifier : enzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t17', 'CRED', 'methodology_url', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t18', 'CRED', 'label', 't o k e n : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('t19', 'CRED', 'label', 'verifier : qqqqqqqqqqqqqqq = Zx9Qw8Er7Ty6Ui5'),
    ('t20', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('u01', 'DOCCHECK', 'label', 'token = correct\n \nZx9Qw8Er7Ty6Ui5'),
    ('u02', 'DOCCHECK', 'label', 'token =\n\nZx9Qw8Er7Ty6Ui5'),
    ('u03', 'DOCCHECK', 'label', 'token = correct\n\t\n Zx9Qw8Er7Ty6Ui5'),
    ('u04', 'CRED', 'label', 'token = correct\n  \n  Zx9Qw8Er7Ty6Ui5'),
    ('u05', 'DOCCHECK', 'label', 'token = correct\n\n\n Zx9Qw8Er7Ty6Ui5'),
    ('v01', 'CRED', 'methodology_url', 'https://example.test/x?q%2525253Dtoken%2525253DZx9Qw8Er7Ty6Ui5'),
    ('v02', 'CRED', 'methodology_url', 'https://example.test/x?token=Zx9Qw8Er7Ty6Ui5%25252526page%2525253D2'),
    ('sx01:fields', 'CRED', 'methodology+label+source', 'token = foo=bar Zx9Qw8Er7Ty6Ui5'),
    ('sx01:warnings', 'CRED', 'warnings', 'token = foo=bar Zx9Qw8Er7Ty6Ui5'),
    ('sx01:failure', 'CRED', 'failure-echo', 'token = foo=bar Zx9Qw8Er7Ty6Ui5'),
    ('sx02:fields', 'CRED', 'methodology+label+source', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('sx02:warnings', 'CRED', 'warnings', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('sx02:failure', 'CRED', 'failure-echo', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5'),
    ('r01', 'CRED', 'label', 'api_key : production-eu-west = Zx9Qw8Er7Ty6Ui5'),
    ('r02', 'CRED', 'label', 'api_key : production-eu = Zx9Qw8Er7Ty6Ui5'),
    ('r03', 'CRED', 'label', 'token : abcdefghijklmnop = Zx9Qw8Er7Ty6Ui5'),
    ('r04', 'CRED', 'label', 'password : correct-horse-battery = Zx9Qw8Er7Ty6Ui5'),
    ('r05', 'CRED', 'label', 'api_key : eu-west-1-production = Zx9Qw8Er7Ty6Ui5'),
    ('r06', 'CRED', 'label', 'secret : staging-environment = Zx9Qw8Er7Ty6Ui5'),
    ('r07', 'CRED', 'label', 'token = https://example.test/cb?sig=abc Zx9Qw8Er7Ty6Ui5'),
    ('r08', 'CRED', 'label', 'password = Tr0ub4dor&3 correct Zx9Qw8Er7Ty6Ui5'),
    ('r09', 'CRED', 'label', 'token = a=b correct Zx9Qw8Er7Ty6Ui5'),
    ('r10', 'CRED', 'label', 'token = a=b\nZx9Qw8Er7Ty6Ui5'),
    ('r11', 'CRED', 'label', 'api_key : zzzzzzzzzzzzzzz : Zx9Qw8Er7Ty6Ui5'),
    ('r12', 'CRED', 'label', 'verifier : zzzzzzzzzzzzzzz = Zx9Qw8Er7Ty6Ui5 page=2'),
    ('r13', 'DOCCHECK', 'label', 'verifier : zzzzzzzzzzzzzzz = paris'),
    ('r14', 'DOCCHECK', 'label', 'note : zzzzzzzzzzzzzzz = paris'),
]


@pytest.mark.parametrize(
    "pid,category,field,shape", RECORDS, ids=[r[0] for r in RECORDS]
)
def test_confirm04h_record(pid, category, field, shape):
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
        elif expected == "residual":
            assert _leaked(rendered), pid
        elif expected == "segment":
            assert exported == shape.replace(f"token={NV}", MARKER), pid
        else:
            assert exported == expected, pid
    else:  # pragma: no cover
        raise AssertionError(category)


Z15 = "z" * 15

# --- 04i adversarial: value-extent termination attempts (must mask) ---
EXTENT_MASKS = [
    f"token = page=2 foo={NV}",  # pending chain: public head does not end extent
    f"token = a=b page=2 {NV}",
    f"token = a=b c=d e=f {NV}",
    f"token = state=abc {NV}",
    f"token = https://example.test/cb page=2 {NV}",
    f"token = a=b c=d\n{NV}",  # pending across newline
    f"token = a=b\npage=2 {NV}",
    f"token = [1, 2] {NV}",
    f'token = {{"a": 1}} {NV}',
    f"token = 2024-01-01 {NV}",
    f"token = /var/tmp/x {NV}",
    f"token = a=b [redacted-path] {NV}",
    f"token = [redacted-path] {NV}",
    f"token = abc#{NV}",  # comment char is a separator outside web grammar
    f"token = abc>{NV}",
    f"token = abc > {NV}",
    f"password = abc=def ghi {NV}",
    f"token = x=1 y=2 z=3 {NV}",
    f"token = Bearer {NV} {NV2}",
    f"Bearer {NV} {NV2}",  # scheme operand masks to segment boundary
    f"Bearer a=b {NV}",
    f"Authorization: a=b {NV}",
    f"Authorization: Digest username=x\nresponse={NV}",
    f"token = Digest state={NV}",  # record attributes mask regardless of name
    f"token = correct\n\n\n  {NV}",  # blank lines fold into indented continuation
    f"token = a=b\n\n{NV}",  # pending value crosses blank lines
    f"token = page=2",  # pending chain masks the public segment too
    f"token = state=abc",
    f"token = correct password={NV}",  # credential head gated on its own extent
    f"token = a=b password={NV}",
    f"token = correct foo=bar {NV}",
    f"Bearer\n(a)\n(b)\n{NV}",  # qualifier groups keep the operand pending
    f"Basic {NV} extra {NV2}",  # scheme tail scans past ordinary words
    f"token = correct # token={NV}",  # assignments inside comments still mask
    f"token = a=b\t{NV}",
    f"token = a=b; {NV}",
    f"token = a=b&{NV}",
    f"token = a=b?{NV}",
    f"token = a=b#{NV}",
    f"token = a=b|{NV}",
    f"token = a=b/{NV}",
    f"token = a=b({NV})",
    f"token = a=b\"{NV}\"",
    f"token = a=b <b>{NV}</b>",
    f"token = ftp://example.test/x {NV}",
    f"token = //example.test/x {NV}",
    f"token = [::1] {NV}",
    f"token = 'a' 'b' {NV}",
    f"token = (a) (b) {NV}",
    f"token = a=>b=>c {NV}",
    f"token = a->b {NV}",
    f"token = a:=b {NV}",
    f"token = a:b:c {NV}",
    f"token = page=2 token={NV}",
    f"token = q=paris {NV}",
    f"token = a=b page=2 lang=en {NV}",
    f"token = a=b\r\n{NV}",
    f"token = a=b\r\n  {NV}",
    f"token = correct\n \n  {NV}",
    f"Authorization: Digest a=1, b=2, {NV}",
    f"Bearer (a) (b) {NV}",
    f"verifier : {'z' * 15} => {NV}",
    f"verifier : {'ab' * 8} = {NV}",
    f"verifier : {'z' * 7} {'z' * 8} = {NV}",
    f"verifier : {'z' * 15} x = {NV}",
    f"verifier : x {'z' * 15} = {NV}",
    f"token : {'z' * 15} = ({NV})",
    f"token = a=b,page=2 {NV}",
    f"token = a=b&page=2 {NV}",
    f"token = x?y=1 {NV}",
    f"token = correct#x {NV}",
    f"csrf = a=b {NV}",
]

# --- 04i adversarial: extent preservation / documented boundaries ---
EXTENT_EXPORTED = [
    ("token = correct page=2", "[redacted-path] page=2"),
    (f"page=2 token={NV} page=3", "page=2 [redacted-path] page=3"),
    ('token = "x" page=2', "[redacted-path] page=2"),
    (f"token = correct\n{NV}", f"[redacted-path]\n{NV}"),  # unindented-newline residual
    (f'token = "a"\n{NV}', f"[redacted-path]\n{NV}"),
    (f"token = abc}}{NV}", "[redacted-path]"),  # closer + attached tail: segment expansion
    (f"token = abc}} {NV}", "[redacted-path]"),  # cue scan masks past the closer
    (f"token = correct\n \n{NV}", f"[redacted-path]\n \n{NV}"),  # unindented after blank
    (f"token=abc {NV}", f"[redacted-path] {NV}"),  # attached value: prose tail survives
    (f"token=a=b {NV}", "[redacted-path]"),  # pending value: spaced tail belongs
    (f"token=abc, {NV}", "[redacted-path]"),  # record separator continues attached value
    ("see token=abc for details", "see [redacted-path] for details"),
    (f'token="abc" {NV}', "[redacted-path]"),  # attached wrapped operand extends (FIX-R1-04k Q)
    (f"token=[redacted-path] {NV}", "[redacted-path]"),  # marker tail still masks
    (f"token = correct #x {NV}", f"[redacted-path] #x {NV}"),  # comment content is prose
]

# --- 04i adversarial: gate-rejection attempts (must mask) ---
GATE_MASKS = [
    f"verifier : {'z' * 14} = {NV}",  # below bound: crossing recognizes
    f"verifier : {Z15} = {NV}",
    f"verifier : {'z' * 16} = {NV}",
    f"verifier : {'z' * 26} = {NV}",
    f"verifier\t:\t{Z15}\t=\t{NV}",
    f"verifier :{Z15}={NV}",
    f"verifier: {Z15} ={NV}",
    f"verifier :: {Z15} = {NV}",
    f"verifier : : {Z15} = {NV}",
    f"veri fier : {Z15} = {NV}",
    "verifier : " + " ".join(["z"] * 15) + f" = {NV}",
    f"verifier : ({Z15}) = {NV}",  # qualifier group blocks name scan
    f"verifier : [{Z15}] = {NV}",
    f"verifier : {Z15} (a) = {NV}",  # bracket crossing refused at bound
    f"token : (a) (b) = {NV}",
    f"token := {NV}",
    f"token : = {NV}",
    f"api_key : production-eu-west : {NV}",
    f"session : abcdefghijklmnop = {NV}",
    f"verifier : {'z' * 13}en = {NV}",
    f"note : {Z15} = {NV}",  # benign name, incomplete recognition masks
    f"page : {Z15} = {NV}",  # public name beyond refused stop masks
    f"token: {Z15} abc = {NV}",  # tight chain at bound behind a short segment
    f"token: abc {Z15} = {NV}",
]

# --- 04i adversarial: gate preservation (peer boundary is proven) ---
GATE_EXPORTED = [
    # Peer boundary: the backstop name scan is complete at the peer
    # separator, and the URL layer's default-deny masks the unknown
    # peer value; the public peer segment survives.
    (f"page=2&{Z15}=paris", f"page=2&{Z15}=[redacted-path]"),
    (f"page=2&{Z15}={NV}", f"page=2&{Z15}=[redacted-path]"),
    ("score = 3", "score = 3"),
    ("time: 10:30", "time: 10:30"),
    # Multi-word prose names keep short tight chains: bound refusal
    # over ordinary neighbouring words does not mask.
    (
        "contract.json: missing metadata: base_currency",
        "contract.json: missing metadata: base_currency",
    ),
]


@pytest.mark.parametrize("shape", EXTENT_MASKS)
def test_extent_termination_masks(shape):
    _, rendered = _render(shape)
    assert not _leaked(rendered), shape


@pytest.mark.parametrize("shape,expected", EXTENT_EXPORTED)
def test_extent_boundaries(shape, expected):
    exported, _ = _render(shape)
    assert exported == expected, shape


@pytest.mark.parametrize("shape", GATE_MASKS)
def test_gate_rejection_masks(shape):
    _, rendered = _render(shape)
    assert not _leaked(rendered), shape


@pytest.mark.parametrize("shape,expected", GATE_EXPORTED)
def test_gate_preservation(shape, expected):
    exported, _ = _render(shape)
    assert exported == expected, shape


def test_segment_bounded_public_tail():
    # A started credential value ends at a public head, but the public
    # segment's own gate then fails on its spaced tail.
    exported, rendered = _render(f"token = correct page=2 {NV}")
    assert not _leaked(rendered)
    assert "page=2" not in exported


def test_record_masks_public_attribute():
    exported, _ = _render(f"token = Bearer {NV} page=2")
    assert exported == MARKER
````
