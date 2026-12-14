# Review Pack 12

## `tests/integration/test_fix_r1_04h_failclosed.py`
```
"""FIX-R1-04h: fail-closed structural closure of the export backstop.

Regression matrix converted from the 04g re-confirmer corpora
(confirm04g_probes.json 222 records + confirm04g_supplement.json 41
records), plus 04h adversarial probes in the same spirit. All fake
values are neutral (no credential substring) so a value cannot mask
itself through the credential-cue scan. CRED assertions run against
reader views of the exported JSON (percent-decode, HTML-unescape,
tag-strip, invisible-strip, NFKC), matching the confirmer method.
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
NV3 = "NV-48151623"
MARKER = "[redacted-path]"
FAKES = (NV, NV2, SV, NV3, "staple")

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


def _assert_no_fake(rendered: str) -> None:
    for view in _reader_views(rendered):
        for fake in FAKES:
            assert fake not in view


def _exported(shape: str, field: str = "label") -> tuple[str, str]:
    contract = json.loads(CONTRACT_TEXT)
    contract["series"]["strategy"][field] = shape
    _, report, _ = run_audit_data(RETURNS, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


def _assert_masked(shape: str, field: str = "label") -> None:
    _, rendered = _exported(shape, field)
    _assert_no_fake(rendered)

MASK_CASES = [
    ('F1-g01', 'tok<b>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g02', 'to<em>ken=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g03', 't<span>oken=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g04', 't<b>o</b>ken=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g05', 't<b>o</b>k<b>e</b>n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g06', 'tok<!--x-->en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g07', 'tok&lt;b&gt;en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g08', 'tok%3Cb%3Een=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g09', 'tok<code>en</code>=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g10', '<span class=x>token</span>=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g11', 'token<span>=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g12', 'tok<?pi?>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g13', 'api_<b>key</b>=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g14', 'pass<b>word</b>=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-g15', 'https://example.test/x?tok<b>en=Zx9Qw8Er7Ty6Ui5&page=2', 'methodology_url'),
    ('F1-g16', 'https://example.test/x?q=tok<b>en=Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('F2-q01', 'token, a, b, c, d = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q02', 'token, a, b, c = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q03', 'api_key, a, b, c, d = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q04', 'token; a; b; c; d = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q05', 'api_key; a; b; c; d = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q06', 'api_key (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q07', 'password (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q08', 'secret (a) (b) (c) = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q09', 'token (prod) (eu) (v2) (x) = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q10', 'token/a/b/c/d=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q11', 'token|a|b|c|d=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q12', '**token** (prod) &equals; Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q13', 'token[prod][eu][v2][x]=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q14', 'token.prod.eu.v2.x=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q15', 'token [a] [b] [c] [d] = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-q16', 'the api key for the prod eu v2 x = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i01', 't\x01o\x01k\x01e\x01n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i02', 't\x01o\x01k\x01en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i03', 'tok\x01en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i04', 't\ue000o\ue000k\ue000e\ue000n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i05', 't\u0378o\u0378k\u0378e\u0378n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i06', 't⠀o⠀k⠀e⠀n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i07', 't\u2065o\u2065k\u2065e\u2065n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i08', 't￼o￼k￼e￼n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i09', 't\u2028o\u2028k\u2028e\u2028n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i10', 't\u2029o\u2029k\u2029e\u2029n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i11', 'tok\U000e0001en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i12', 'tok\ufff9en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i13', 'tokाen=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i14', 't\\o\\k\\e\\n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i15', 't^o^k^e^n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i16', 't·o·k·e·n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i17', 't|o|k|e|n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i18', 't_o_k_e_n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i19', 't-o-k-e-n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i20', 't.o.k.e.n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i21', 'token\x01Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i22', 'token\ue000Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i23', 'token\u2028Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i24', 'token\u2029Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F3-i25', 't&#1;o&#1;k&#1;e&#1;n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d01', 't%6fken&#61;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d02', 'tok\\u0065n%3DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d03', '&#116;oken\\u003dZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d04', '%74ok&#101;n&equals;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d05', 'token&#0000061;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d06', 'token&#X3D;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d07', '&#116oken=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d08', 'token&#x3DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d09', 'tok&#55296;en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d10', 'token\\x3dZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d11', 'token\\u{3D}Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d12', 'token\\u00\x013dZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d13', 'token%3\x01DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d14', 'token&equ\x01als;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d15', 'token%3\ue000DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d16', 'token&equ\u2028als;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d17', 'token&percnt;3DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d18', 'token%26%2361%3BZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d19', 'token\\u00253DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d20', 'token%25252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525253DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d21', 'token%2525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525253DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d22', 'token%252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525253DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d23', 'token%252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525252525253DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d24', 'ⓣⓞⓚⓔⓝ=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d25', '𝐭𝐨𝐤𝐞𝐧=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d26', '🅃🄾🄺🄴🄽=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d28', 'token⑴=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d31', 'paſſword=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d32', 'token％3DZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d33', 'token＆equals;Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d34', 'token＼u003dZx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d35', 'token＝Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d36', 'ｔoken=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d37', 'token≡Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d38', 'access_token=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d39', 'ACCESS_TOKEN=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a01', '{"token": "Zx9Qw8Er7Ty6Ui5"}', 'label'),
    ('F4-a02', 'token: Zx9Qw8Er7Ty6Ui5 # comment', 'label'),
    ('F4-a03', "token = 'Zx9Qw8Er7Ty6Ui5'", 'label'),
    ('F4-a04', 'token\\=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a05', 'token\\:Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a06', 'token==Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a07', 'token::=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a08', 'token=a=b=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a09', 'token=<b>Zx9Qw8Er7Ty6Ui5</b>', 'label'),
    ('F4-a10', 'token: <Zx9Qw8Er7Ty6Ui5>', 'label'),
    ('F4-a11', 'token: [Zx9Qw8Er7Ty6Ui5]', 'label'),
    ('F4-a12', 'token: `Zx9Qw8Er7Ty6Ui5`', 'label'),
    ('F4-a13', '«token»=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a14', '[token](x)=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a15', 'token= page=2&x=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a16', 'token=, page=2', 'label'),
    ('F4-a17', 'token= - Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a18', 'token= / Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a19', 'token= | Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a20', 'token=Zx9Qw8Er7Ty6Ui5 token=Qw8Er7Ty6Ui5Zx9', 'label'),
    ('F4-a21', 'token=token=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a22', 'q=token=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a23', 'token={{token=Zx9Qw8Er7Ty6Ui5}}', 'label'),
    ('F4-a27', 'token = a; Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a28', 'token = a, b, c, Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a29', 'token = a b c d e f g h Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-a30', 'token=, a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b01', 'bEaReR Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b02', 'Bea\u200brer Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b03', 'Bea\x01rer Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b04', 'Bea\x01rer x9y8z7w6', 'label'),
    ('F6-b05', 'Bea<b>rer Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b06', 'Bea<b>rer x9y8z7w6', 'label'),
    ('F6-b07', 'Bearer (a) (b) (c) Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b08', 'Bearer (a) (b) Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b09', 'Bearer (prod) Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b10', 'Authorization: Bearer\nZx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b11', 'Authorization:\nBearer Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b12', 'Authorization: Digest username="u",\n response="Zx9Qw8Er7Ty6Ui5"', 'label'),
    ('F6-b13', 'Authorization: Digest username="u"; response="Zx9Qw8Er7Ty6Ui5"', 'label'),
    ('F6-b14', 'Authorization: Digest response="a,b", username="u", opaque="Zx9Qw8Er7Ty6Ui5"', 'label'),
    ('F5-b15', 'Authorization: MyScheme a=1, response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F5-b16', 'Authorization: Custom a=1; response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F5-b17', 'Proxy-Authorization: Custom a=1, response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F5-b18', 'api_key: Custom a=1, response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F5-b19', 'Authorization: CustomScheme response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F5-b20', 'Authorization: CustomScheme Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b21', 'Bearer "Zx9Qw8Er7Ty6Ui5"', 'label'),
    ('F6-b22', "Bearer 'x9y8z7w6'", 'label'),
    ('F6-b23', 'Bearer x9y8z7w6', 'label'),
    ('F6-b24', 'NTLM Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b25', 'Negotiate Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b26', 'ApiKey Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-b27', 'Digest response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F7-e01', '{page: Zx9Qw8Er7Ty6Ui5}', 'label'),
    ('F7-e02', '} {page: Zx9Qw8Er7Ty6Ui5}', 'label'),
    ('F7-e03', ') (page: Zx9Qw8Er7Ty6Ui5)', 'label'),
    ('F7-e04', '} else {page: Zx9Qw8Er7Ty6Ui5}', 'label'),
    ('F7-e05', '{"page": "Zx9Qw8Er7Ty6Ui5"}', 'label'),
    ('F7-e06', '} {"page": "Zx9Qw8Er7Ty6Ui5"}', 'label'),
    ('F7-e07', 'q: Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F7-e09', 'https://example.test/x?page2=Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('F7-e10', '{page: Zx9Qw8Er7Ty6Ui5, token: Qw8Er7Ty6Ui5Zx9}', 'label'),
    ('KEEP-k16', 'token count = 3', 'label'),
    ('KEEP-k17', 'tokenizer=fast', 'label'),
    ('KEEP-k18', 'keyboard=us', 'label'),
    ('KEEP-k19', 'secretary=city', 'label'),
    ('KEEP-k20', 'signal=strong', 'label'),
    ('F1-x10', 'tok<b>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-x11', 'tok<b>en=Zx9Qw8Er7Ty6Ui5', 'fx_fixing'),
    ('F2-x12', 'token, a, b, c, d = Zx9Qw8Er7Ty6Ui5', 'calendar_id'),
    ('F1-x13', 'tok<b>en=Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('F2-x14', 'token, a, b, c, d = Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('F4-s01', 'token = correct Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s02', 'password = correct horse Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s03', 'token = a Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s04', 'token= a Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s05', 'token: a Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s06', 'token = correct horse battery staple', 'label'),
    ('F4-s07', 'token = "correct Zx9Qw8Er7Ty6Ui5"', 'label'),
    ('F4-s08', 'token = a | Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s09', 'token = a / Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s10', 'token = a - Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s11', 'token = a & Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s12', 'token= . Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s13', 'token= ! Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s14', 'token= * Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s15', 'token=-Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F4-s16', 'token= + Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s17', 'tok<i>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s18', 'tok<u>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s19', 'tok<br>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s20', 'toke<b>n=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s21', 't<wbr>oken=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s22', 'sec<b>ret=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s23', 'pass<wbr>word=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F1-s24', 'tok<svg>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-s25', 'secret (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-s26', 'token, prod, eu, v2, x = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F2-s27', 'api_key (prod) (eu-west) (v2) (primary) = Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-s28', 'Bearer (prod) (eu) (v2) Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-s29', 'Basic (a) (b) (c) Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F6-s30', 'Bea\ue000rer x9y8z7w6', 'label'),
    ('F5-s31', 'Authorization: Custom a=1, b=2, response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F5-s32', 'Authorization: Custom response=Zx9Qw8Er7Ty6Ui5, a=1', 'label'),
    ('F5-s33', 'Authorization: Digest a=1, response=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F7-s34', '[1,2] {page: Zx9Qw8Er7Ty6Ui5}', 'label'),
    ('F7-s35', 'x] {page: Zx9Qw8Er7Ty6Ui5}', 'label'),
    ('F2-s39', 'api_key (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('F4-s40', 'token = a b Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('F1-s41', 'benchmark methodology_url=tok<b>en=Zx9Qw8Er7Ty6Ui5', 'label'),
    # FIX-R2-02 masks credential-shaped path segments and q values.
    ('KEEP-k23', 'https://example.test/reset/Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
    ('KEEP-k24', 'https://example.test/x?q=Zx9Qw8Er7Ty6Ui5', 'methodology_url'),
]
KEEP_CASES = [
    ('KEEP-k01', 'my token is valid', 'label'),
    ('KEEP-k02', 'the tokenizer is fast', 'label'),
    ('KEEP-k03', 'secretary general', 'label'),
    ('KEEP-k04', 'keyboard layout', 'label'),
    ('KEEP-k05', '**Status**: OK', 'label'),
    ('KEEP-k06', '2026-12-13', 'label'),
    ('KEEP-k07', 'score = 3', 'label'),
    ('KEEP-k08', 'if x == 3: page = 2', 'label'),
    ('KEEP-k09', 'signal strength', 'label'),
    ('KEEP-k10', 'design notes', 'label'),
    ('KEEP-k11', 'https://example.test/method?page=2&lang=en&q=paris&sort=desc', 'methodology_url'),
    ('KEEP-k12', 'Ratio 3:1 linking', 'label'),
    ('KEEP-k13', 'bearer bond fund', 'label'),
    ('KEEP-k14', '{"page": 2}', 'label'),
    ('KEEP-k15', 'well-known', 'label'),
    ('KEEP-s38', 'page=2', 'label'),
]
RESIDUAL_CASES = [
    ('DECODE-d27', '🆃🅾🅺🅴🅽=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d29', 'tok½en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('DECODE-d30', 'tok℀en=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('F7-e08', 'page2=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('KEEP-k21', 'license_grant=Zx9Qw8Er7Ty6Ui5', 'label'),
    ('KEEP-k22', 'private=Zx9Qw8Er7Ty6Ui5', 'label'),
]
PLACEMENT_CASES = [
    ('F1-x01:fields', 'tok<b>en=Zx9Qw8Er7Ty6Ui5'),
    ('F1-x01:warnings', 'tok<b>en=Zx9Qw8Er7Ty6Ui5'),
    ('F1-x01:failure', 'tok<b>en=Zx9Qw8Er7Ty6Ui5'),
    ('F2-x02:fields', 'token, a, b, c, d = Zx9Qw8Er7Ty6Ui5'),
    ('F2-x02:warnings', 'token, a, b, c, d = Zx9Qw8Er7Ty6Ui5'),
    ('F2-x02:failure', 'token, a, b, c, d = Zx9Qw8Er7Ty6Ui5'),
    ('F3-x03:fields', 't\x01o\x01k\x01e\x01n=Zx9Qw8Er7Ty6Ui5'),
    ('F3-x03:warnings', 't\x01o\x01k\x01e\x01n=Zx9Qw8Er7Ty6Ui5'),
    ('F3-x03:failure', 't\x01o\x01k\x01e\x01n=Zx9Qw8Er7Ty6Ui5'),
    ('F2-x04:fields', 'api_key (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5'),
    ('F2-x04:warnings', 'api_key (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5'),
    ('F2-x04:failure', 'api_key (a) (b) (c) (d) = Zx9Qw8Er7Ty6Ui5'),
    ('F5-x05:fields', 'Authorization: MyScheme a=1, response=Zx9Qw8Er7Ty6Ui5'),
    ('F5-x05:warnings', 'Authorization: MyScheme a=1, response=Zx9Qw8Er7Ty6Ui5'),
    ('F5-x05:failure', 'Authorization: MyScheme a=1, response=Zx9Qw8Er7Ty6Ui5'),
    ('F6-x06:fields', 'Bearer (a) (b) (c) Zx9Qw8Er7Ty6Ui5'),
    ('F6-x06:warnings', 'Bearer (a) (b) (c) Zx9Qw8Er7Ty6Ui5'),
    ('F6-x06:failure', 'Bearer (a) (b) (c) Zx9Qw8Er7Ty6Ui5'),
    ('F7-x07:fields', '} {page: Zx9Qw8Er7Ty6Ui5}'),
    ('F7-x07:warnings', '} {page: Zx9Qw8Er7Ty6Ui5}'),
    ('F7-x07:failure', '} {page: Zx9Qw8Er7Ty6Ui5}'),
    ('F1-x08:fields', 'Bea<b>rer Zx9Qw8Er7Ty6Ui5'),
    ('F1-x08:warnings', 'Bea<b>rer Zx9Qw8Er7Ty6Ui5'),
    ('F1-x08:failure', 'Bea<b>rer Zx9Qw8Er7Ty6Ui5'),
    ('F4-x09:fields', 'token = a; Zx9Qw8Er7Ty6Ui5'),
    ('F4-x09:warnings', 'token = a; Zx9Qw8Er7Ty6Ui5'),
    ('F4-x09:failure', 'token = a; Zx9Qw8Er7Ty6Ui5'),
]


@pytest.mark.parametrize("case_id,shape,field", MASK_CASES, ids=[c[0] for c in MASK_CASES])
def test_confirmer_cred_shapes_mask(case_id, shape, field):
    _assert_masked(shape, field)


@pytest.mark.parametrize("case_id,shape,field", KEEP_CASES, ids=[c[0] for c in KEEP_CASES])
def test_keep_byte_preserved(case_id, shape, field):
    exported, _ = _exported(shape, field)
    assert exported == shape


@pytest.mark.parametrize("case_id,shape,field", RESIDUAL_CASES, ids=[c[0] for c in RESIDUAL_CASES])
def test_documented_residuals_stay_verbatim(case_id, shape, field):
    exported, _ = _exported(shape, field)
    assert exported == shape


@pytest.mark.parametrize("case_id,shape", PLACEMENT_CASES, ids=[c[0] for c in PLACEMENT_CASES])
def test_placement_surfaces_mask(case_id, shape):
    contract = json.loads(CONTRACT_TEXT)
    side = contract["series"]["strategy"]
    side.update(label=shape, source_name=shape, methodology_url=shape)
    contract_text = json.dumps(contract)
    _, report, _ = run_audit(RETURNS, contract_text)
    _assert_no_fake(report_to_json(report))
    result, _, _ = run_audit(RETURNS, contract_text)
    result.warnings = [shape]
    warning_report = build_report(load_bundle(RETURNS, contract_text), result, None)
    _assert_no_fake(report_to_json(warning_report))
    fail_contract = json.loads(contract_text)
    del fail_contract["target"]["compounding"]
    _, failure_report, _ = run_audit(RETURNS, json.dumps(fail_contract))
    assert failure_report["verdict"] == "INVALID"
    _assert_no_fake(report_to_json(failure_report))


# --- Over-redaction contract: benign segments stay byte-identical ----

def test_overredaction_benign_assignments_preserved():
    exported, _ = _exported(f"page=2 token={NV} page=3")
    assert "page=2" in exported and "page=3" in exported
    assert NV not in exported


def test_overredaction_prose_around_assignment_preserved():
    exported, _ = _exported(f"note: token={NV} end")
    assert exported.startswith("note:")
    assert exported.endswith("end")
    assert NV not in exported


def test_overredaction_comma_benign_first_preserved():
    exported, _ = _exported(f"page=2, token={NV}")
    assert "page=2" in exported
    assert NV not in exported


def test_overredaction_credential_first_benign_preserved():
    exported, _ = _exported(f"token={NV} page=2")
    assert "page=2" in exported
    assert NV not in exported


def test_overredaction_see_prose_preserved():
    exported, _ = _exported(f"see token={NV} for details")
    assert "see" in exported and "for details" in exported
    assert NV not in exported


def test_overredaction_scheme_word_number_prose_not_whole_field():
    exported, _ = _exported("Token 2024 report")
    assert "report" in exported
    assert exported != MARKER


def test_overredaction_yaml_comment_preserved():
    exported, _ = _exported(f"token: {NV} # comment")
    assert "# comment" in exported
    assert NV not in exported


def test_overredaction_quoted_value_trailing_prose_preserved():
    exported, _ = _exported(f'token="{NV}" end')
    assert exported.endswith("end")
    assert NV not in exported


# --- 04h adversarial probes (classes, not instances) ------------------

ADVERSARIAL = [
    # F1 markup variants
    ("F1-adv-tag-attr", f'tok<span class="x">en={NV}'),
    ("F1-adv-tag-nested", f't<em><b>o</b></em>ken={NV}'),
    ("F1-adv-comment-long", f'tok<!-- note -->en={NV}'),
    ("F1-adv-tag-uppercase", f'tok<B>en={NV}'),
    ("F1-adv-scheme-tag-attr", f'Bea<span id=y>rer {SV}'),
    ("F1-adv-tag-split-secret", f'se<wbr>cret={NV}'),
    ("F1-adv-doctype-ish", f'tok<!---->en={NV}'),
    # F2 qualifiers 5-10 deep
    ("F2-adv-comma-x8", f'token, a, b, c, d, e, f, g, h = {NV}'),
    ("F2-adv-paren-x7", f'api_key (a) (b) (c) (d) (e) (f) (g) = {NV}'),
    ("F2-adv-semi-x9", f'secret; a; b; c; d; e; f; g; h; i = {NV}'),
    ("F2-adv-bracket-x6", f'password [a] [b] [c] [d] [e] [f] = {NV}'),
    ("F2-adv-mixed-qual", f'api_key (prod), eu; v2 [x] (y) = {NV}'),
    ("F2-adv-words-x10", f'the api key for prod eu west v2 primary backup region x = {NV}'),
    # F3 splits: many pieces, mixed joiners
    ("F3-adv-cc-x9", "t\u0001o\u0002k\u0003e\u0004n\u0001=\u0001" .replace("=\u0001","=") + NV),
    ("F3-adv-mixed-joiners", "t\u200bo\u0001k^e\ue000n=" + NV),
    ("F3-adv-visible-x7", f'a.p.i.k.e.y={NV}'),
    ("F3-adv-braille-x6", "p\u2800a\u2800s\u2800s\u2800w\u2800o\u2800r\u2800d=" + NV),
    ("F3-adv-scheme-cc-x3", "B\u0001e\u0001a\u0001rer " + SV),
    # F4 value extent variants
    ("F4-adv-spaced-3words", f'password = alpha beta {NV}'),
    ("F4-adv-quoted-3words", f'password = "alpha beta {NV}"'),
    ("F4-adv-single-quoted-spaced", f"token = 'alpha {NV}'"),
    ("F4-adv-punct-led-2", f'token= -- {NV}'),
    ("F4-adv-delim-chain", f'token=, , , {NV}'),
    ("F4-adv-long-tail", f'token = a b c d e f g h i j k l m n o p {NV}'),
    ("F4-adv-colon-spaced-tail", f'token: alpha beta {NV}'),
    ("F4-adv-marker-attached-tail", f'token={MARKER}{NV}'),
    ("F4-adv-marker-spaced-tail", f'token={MARKER} {NV}'),
    ("F4-adv-marker-slash-tail", f'token={MARKER}/{NV}'),
    ("F4-adv-quoted-attached-tail", f'token="{NV}"x9y8z7w6'),
    ("F4-adv-bracket-tail", f'token=[{NV}]x9y8z7w6'),
    # F5 custom schemes / records
    ("F5-adv-custom-3attrs", f'Authorization: AcmeV9 a=1, b=2, c=3, response={NV}'),
    ("F5-adv-proxy-custom", f'Proxy-Authorization: Zz9 q=1; response={NV}'),
    ("F5-adv-cred-name-record", f'api_key: Zz9 a=1, b=2, response={NV}'),
    ("F5-adv-auth-bare-then-attr", f'Authorization: Zz9 {NV}'),
    ("F5-adv-auth-quoted-attr", f'Authorization: Zz9 a="1,2", response="{NV}"'),
    ("F5-adv-auth-folded", f'Authorization: Zz9 a=1,\n response={NV}'),
    # F6 scheme qualifiers / splits
    ("F6-adv-bearer-qual-x5", f'Bearer (a) (b) (c) (d) (e) {NV}'),
    ("F6-adv-basic-qual-x4", f'Basic [a] [b] [c] [d] {NV}'),
    ("F6-adv-scheme-tag-qual", f'Bea<b>rer (a) (b) (c) {SV}'),
    ("F6-adv-short-opaque", f'Bearer a1b2c3'),
    ("F6-adv-numeric-opaque", f'Bearer 48151623'),
    # F7 exemption contexts
    ("F7-adv-closers-x3", "}}} {page: " + NV + "}"),
    ("F7-adv-mixed-closers", "])} (page: " + NV + ")"),
    ("F7-adv-code-prefix", "if (x) { y(); } {page: " + NV + "}"),
    ("F7-adv-bare-public-colon", f'page: {NV}'),
    ("F7-adv-public-spaced-tail", f'{{page: 2 {NV}}}'),
    # neutral-value controls in other fields
    ("FX-adv-neutral-dash-value", f'token={NV3}'),
    ("FX-adv-neutral-spaced", f'api_key = {NV3}'),
    # builder second-wave probes (unseen-shape classes)
    ("F1-adv2-svg-attr", f'tok<svg onload=x>en={NV}'),
    ("F1-adv2-double-comment", f't<!--a--><!--b-->oken={NV}'),
    ("F1-adv2-closing-tag", f'tok</b>en={NV}'),
    ("F1-adv2-selfclosing", f'tok<b/>en={NV}'),
    ("F1-adv2-entity-tag", f'tok&#60;b&#62;en={NV}'),
    ("F1-adv2-encoded-tag-letter", f'tok%3c%62%3een={NV}'),
    ("F2-adv2-newline-quals", f'api_key\n(a)\n(b)\n(c)\n(d)\n= {NV}'),
    ("F2-adv2-comma-parens", f'token (a),(b),(c),(d),(e) = {NV}'),
    ("F2-adv2-nested-parens", f'token (a (b (c))) = {NV}'),
    ("F2-adv2-dotted-deep", f'a.b.c.d.e.token={NV}'),
    ("F3-adv2-combining", "tok\u0301\u0301en=" + NV),
    ("F3-adv2-soft-hyphen", "t\u00ado\u00adk\u00ade\u00adn=" + NV),
    ("F3-adv2-newline-split", f'tok\nen={NV}'),
    ("F3-adv2-scheme-soft-hyphen", "Bea\u00adrer " + SV),
    ("F4-adv2-quoted-then-tail", f'token = "a" {NV}'),
    ("F4-adv2-squoted-then-tail", f"token = 'a b' {NV}"),
    ("F4-adv2-record-tail", f'token = a, page=2, {NV}'),
    ("F4-adv2-tab-value", f'token=\t{NV}\tmore'),
    ("F4-adv2-colon-head-tail", f'token = {NV} page: 2'),
    ("F5-adv2-response-first", f'Authorization: Zz9 response={NV}, a=1'),
    ("F5-adv2-space-attrs", f'Authorization: Zz9 a=1 response={NV}'),
    ("F5-adv2-quoted-attr-comma", f'Authorization: Zz9 a="x y", response={NV}'),
    ("F5-adv2-bare-then-attr", f'Authorization: Zz9 {NV} response={NV2}'),
    ("F5-adv2-lowercase-auth", f'authorization: zz9 a=1, response={NV}'),
    ("F5-adv2-x-auth", f'X-Authorization: Zz9 a=1, response={NV}'),
    ("F5-adv2-cred-name-record", f'token: Zz9 a=1, response={NV}'),
    ("F6-adv2-comma-quals", f'Bearer (a),(b),(c) {NV}'),
    ("F6-adv2-double-paren", f'Bearer ((a)) {NV}'),
    ("F6-adv2-bracket-quals", f'Bearer [a] [b] [c] {NV}'),
    ("F6-adv2-brace-qual", f'Bearer {{a}} {NV}'),
    ("F6-adv2-quoted-qual", f'Bearer "a" {NV}'),
    ("F6-adv2-tab-operand", f'Bearer\t{NV}'),
    ("F6-adv2-folded-qual", f'Bearer\n(a)\n{NV}'),
    ("F7-adv2-double-bracket", "[[page: " + NV + "]]"),
    ("F7-adv2-assigned-structure", "x={page: " + NV + "}"),
    ("F7-adv2-quoted-public-pair", '{"page": 2, "q": "' + NV + '"}'),
    ("F7-adv2-split-public-name", "{pa ge: " + NV + "}"),
    ("F7-adv2-letter-split-public-name", "{p a g e: " + NV + "}"),
    ("F7-adv2-split-public-name-peer", "{pa ge: " + NV + ", q: 2}"),
    ("F8-adv2-marker-x-tail", f'token={MARKER}x{NV}'),
    ("F8-adv2-marker-spaced-value", f'token= {MARKER} {NV}'),
    ("F8-adv2-scheme-marker-tail", f'Bearer {MARKER} {NV}'),
    ("F8-adv2-marker-dot-tail", f'token={MARKER}.{NV}'),
    ("F8-adv2-marker-query-tail", f'token={MARKER}?{NV}'),
    ("F4-adv2-spaced-then-head", f'token = a b {NV} page=2'),
    ("F4-adv2-newline-boundary", f'token={NV}\npage=2'),
    ("F4-adv2-colon-spaced-extra", f'api_key: {NV} extra'),
    ("F4-adv2-semi-head", f'token = {NV};page=2'),
    # builder third-wave probes (stop-char splits, deep scheme
    # qualifiers, &-separated record tails, folded continuations)
    ("F3-adv3-public-colon-split", "{p:a:g:e: " + NV + "}"),
    ("F3-adv3-public-paren-split", "{p(a(g(e: " + NV + "}"),
    ("F3-adv3-public-bracket-split", "{p[a[g[e: " + NV + "}"),
    ("F3-adv3-public-brace-split", "{p{a{g{e: " + NV + "}"),
    ("F3-adv3-public-close-split", "{p}a}g}e: " + NV + "}"),
    ("F3-adv3-public-quote-split", "{p'a'g'e: " + NV + "}"),
    ("F3-adv3-public-dquote-split", '{p"a"g"e: ' + NV + "}"),
    ("F3-adv3-cred-colon-split", "{t:o:k:e:n: " + NV + "}"),
    ("F3-adv3-cred-paren-split", f"t(o)k(e)n={NV}"),
    ("F6-adv3-digit-quals-x5", f'Bearer (q0) (q1) (q2) (q3) (q4) {NV}'),
    ("F6-adv3-digit-quals-x12", "Bearer " + " ".join(f"(q{i})" for i in range(12)) + f" {NV}"),
    ("F6-adv3-wrapped-opaque-then-prose", f'Bearer ({NV}) hello'),
    ("F4-adv3-amp-record-tail", f'token = a & page=2 & {NV}'),
    ("F4-adv3-question-record-tail", f'token = a ? page=2 ? {NV}'),
    ("F4-adv3-folded-bare", f'token: a\n  {NV}'),
    ("F4-adv3-folded-attr", f'token: a\n  response={NV}'),
    ("F5-adv3-auth-folded-indent", f'Authorization: Zz9 a=1\n  response={NV}'),
]


@pytest.mark.parametrize("case_id,shape", ADVERSARIAL, ids=[c[0] for c in ADVERSARIAL])
def test_adversarial_classes_mask(case_id, shape):
    _assert_masked(shape)


def test_adversarial_url_field_classes():
    _assert_masked(f"api_key (a) (b) (c) (d) (e) = {NV}", "methodology_url")
    _assert_masked(f"token = alpha beta {NV}", "methodology_url")
    _assert_masked(f"tok<b>en={NV}", "methodology_url")


def test_opaque_pair_name_masks_whole_pair():
    # Name-position opacity with a neutral value: length >= 16 with a
    # digit and mixed case masks the whole pair, name included.
    exported, _ = _exported(
        "https://example.test/method?Zx9Qw8Er7Ty6Ui5Op3As9=2&page=2",
        "methodology_url",
    )
    assert exported == "https://example.test/method?[redacted-path]&page=2"


def test_credential_shaped_short_pair_name_masks_whole_pair():
    # FIX-R2-02 masks the entire pair when a 15-character name meets the shape rule.
    exported, _ = _exported(
        f"https://example.test/method?{NV}=2&page=2", "methodology_url"
    )
    assert exported == "https://example.test/method?[redacted-path]&page=2"


@pytest.mark.parametrize(
    "shape",
    [
        "{pa ge: 2}",
        "{per page: 25}",
        "{utm source: newsletter}",
    ],
)
def test_split_public_name_clean_values_preserved(shape):
    exported, _ = _exported(shape, "label")
    assert exported == shape


def test_folded_public_peer_preserved():
    exported, _ = _exported("token: a\n  page=2", "label")
    assert exported == "[redacted-path]\n  page=2"


def test_unindented_newline_boundary_preserved():
    exported, _ = _exported("token: a\npage=2", "label")
    assert exported == "[redacted-path]\npage=2"
```
