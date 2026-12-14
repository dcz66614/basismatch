# Review Pack 18

## `tests/integration/test_fix_r2_02b_url_credential_shape_residuals.py`
```
"""FIX-R2-02b: close the residual credential-shape classes found by the
independent FIX-R2-02 confirmation (single-case+digit tokens, random
lowercase+digit tokens, deep percent-encoding in path segments,
sub-delimiter invalidation, many-dot tokens, digit-only tokens, and
NFKC-foldable path spellings). Synthetic values only."""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from basismatch.io import report_to_json, run_audit

PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
HOST = "https://example.test"
MARKER = "[redacted-path]"
FAKE = "FAKE_TOKEN_VALUE_123"

UPPER_DIGIT_20 = "XK7P2M9Q4R8T5W1Z3B6N"
AWS_SHAPE = "AKIAIOSFODNN7EXAMPLE"
BASE32_SHAPE = "JBSWY3DPEHPK3PXPNBSWY3DPEB"
BASE32_LOWER = "jbswy3dpehpk3pxpnbswy3dpeb"
LOWER_RANDOM_24 = "zxqvkj9w8er7ty6ui5op3as"
LOWER_RANDOM_31 = LOWER_RANDOM_24 + "df4gh5j"
VIN_SHAPE = "1HGCM82633A004352"
DOTTED_5 = "Ab3Cd5.Ef7Gh9.Jk2Lm4.No6Pq8.Rs0Tu2.Vw4Xy6"
DOTTED_6 = DOTTED_5 + ".Za8Bc0"
TILDE_TOKEN = "Ab3Cd5Ef7Gh9Jk2Lm4No6Pq8Rs~Tu0"
BANG_TOKEN = "Ab3Cd5Ef7Gh9!Jk2Lm4No6Pq8Rs0"
DOLLAR_TOKEN = "Ab3Cd5Ef7Gh9Jk2$Lm4No6Pq8Rs0Tu2"
NUMERIC_20 = "12345678901234567890"
NUMERIC_19 = "1234567890123456789"
CARD_SHAPE = "4111-1111-1111-1111-1111"
FULLWIDTH_FAKE = "ＦＡＫＥ＿ＴＯＫＥＮ＿ＶＡＬＵＥ＿１２３"
MATH_FAKE = "𝐅𝐀𝐊𝐄_𝐓𝐎𝐊𝐄𝐍_𝐕𝐀𝐋𝐔𝐄_𝟏𝟐𝟑"


def _encode_rounds(text: str, rounds: int) -> str:
    """Percent-encode text, then re-encode the % signs rounds-1 more times."""
    encoded = "".join(f"%{ord(char):02X}" for char in text)
    for _ in range(rounds - 1):
        encoded = encoded.replace("%", "%25")
    return encoded


def _exported_url(url: str, field: str = "methodology_url") -> tuple[str, str]:
    returns = (PRESET / "returns.csv").read_text(encoding="utf-8")
    contract = json.loads((PRESET / "contract.json").read_text(encoding="utf-8"))
    contract["series"]["strategy"][field] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(UPPER_DIGIT_20, id="upper-digit-20"),
        pytest.param(AWS_SHAPE, id="aws-shape"),
        pytest.param(BASE32_SHAPE, id="base32-shape"),
        pytest.param(BASE32_LOWER, id="base32-lower"),
        pytest.param(LOWER_RANDOM_24, id="lower-random-24"),
        pytest.param(LOWER_RANDOM_31, id="lower-random-31"),
        pytest.param(DOTTED_5, id="dotted-5"),
        pytest.param(DOTTED_6, id="dotted-6"),
        pytest.param(NUMERIC_20, id="numeric-20"),
        pytest.param(CARD_SHAPE, id="card-shape"),
        pytest.param("DE89370400440532013000", id="iban-shape"),
        pytest.param("FAKE_TOKEN~VALUE_123", id="underscore-tilde-split"),
        pytest.param("XK7P-2M9Q-4R8T-5W1Z", id="upper-hyphenated-random"),
        pytest.param("1Z999AA10123456784", id="tracking-shape"),
        pytest.param("abc12345678901234567890", id="letters3-digits20"),
        pytest.param("XK7P2M9Q4R.8T5W1Z3B6N", id="upper-dotted-split"),
        pytest.param("zxqvkj9w8er.7ty6ui5op3as", id="lower-dotted-split"),
        pytest.param("XK7P2M9Q4R~8T5W1Z3B6N", id="upper-tilde-split"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_residual_credential_shapes_are_redacted(prefix, token):
    exported, rendered = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "suffix,expected",
    [
        pytest.param(f"/reset/{VIN_SHAPE}", f"/reset/{MARKER}", id="vin-overredacted"),
        pytest.param("/reset/XKQPZMWJVBNDFGTY", f"/reset/{MARKER}", id="upper-letters-only-16"),
        pytest.param(f"/reset/{TILDE_TOKEN}", f"/reset/{MARKER}", id="tilde-path"),
        pytest.param(f"/reset/{BANG_TOKEN}", f"/reset/{MARKER}", id="bang-path"),
        pytest.param(f"/reset/{DOLLAR_TOKEN}", f"/reset/{MARKER}", id="dollar-path"),
        pytest.param(f"/method?q={TILDE_TOKEN}", f"/method?q={MARKER}", id="tilde-query"),
        pytest.param(f"/method#{UPPER_DIGIT_20}", f"/method#{MARKER}", id="upper-fragment"),
        pytest.param(f"/method;{UPPER_DIGIT_20}", f"/method;{MARKER}", id="upper-matrix"),
        pytest.param(f"/?{UPPER_DIGIT_20}=paris", f"/?{MARKER}", id="upper-pair-name"),
        pytest.param(f"/reset/{FULLWIDTH_FAKE}", f"/reset/{MARKER}", id="fullwidth-path"),
        pytest.param(f"/reset/{MATH_FAKE}", f"/reset/{MARKER}", id="math-alphanumeric-path"),
        pytest.param(f"/reset/{_encode_rounds(FAKE, 4)}", f"/reset/{MARKER}", id="encoded-4x-path"),
        pytest.param(f"/reset/{_encode_rounds(FAKE, 5)}", f"/reset/{MARKER}", id="encoded-5x-path"),
        pytest.param(f"/reset/{_encode_rounds('paris', 4)}", f"/reset/{MARKER}", id="benign-4x-failclosed"),
        pytest.param(f"/method?q={_encode_rounds(FAKE, 4)}", f"/method?q={MARKER}", id="encoded-4x-query"),
        pytest.param("/p/XK7P2M9Q4R8T%3B5W1Z3B6N8K2R", f"/p/{MARKER}", id="encoded-matrix-split-token"),
        pytest.param("/p%3BAaaBbCdeFgH1", f"/{MARKER}", id="encoded-matrix-bare-flag"),
        pytest.param("/p;AaaBbCdeFgH1", f"/p;{MARKER}", id="literal-matrix-bare-flag"),
        pytest.param("/p/X.K7.P2.M9.Q4.R8.T5W1Z", f"/p/{MARKER}", id="fragmented-dotted-upper"),
        pytest.param("/p/Ab3.Cd5.Ef7.Gh9.Jk2", f"/p/{MARKER}", id="fragmented-dotted-mixed"),
        pytest.param("/p/Ab3Cd5Ef7Gh9%EF%AC%832", f"/p/{MARKER}", id="nfkc-ligature-expansion"),
        pytest.param(f"/p/{UPPER_DIGIT_20}%40example", f"/p/{MARKER}", id="at-joined-token"),
        pytest.param(f"/p/{UPPER_DIGIT_20}%25", f"/p/{MARKER}", id="percent-joined-token"),
        pytest.param("/p/zxqvkj9wertyuiopsad2", f"/p/{MARKER}", id="lower20-two-digits"),
        pytest.param("/p/1q23456789z012345678", f"/p/{MARKER}", id="digit-heavy-serial"),
        pytest.param("/reset/AB1234567890123456789", f"/reset/{MARKER}", id="letters2-digits19-serial"),
        pytest.param("/p/Ab3Cd5Ef7Gh9Jk2%5CLm4No6Pq8Rs0", f"/p/{MARKER}", id="encoded-backslash-token"),
        pytest.param("/p/Ab3Cd5Ef7Gh9Jk2%3ALm4No6Pq8Rs0", f"/p/{MARKER}", id="encoded-colon-token"),
        pytest.param("/p/x%3Blang%3Den", "/p/x%3Blang%3Den", id="encoded-matrix-clean"),
        pytest.param("/api/XMLHTTPREQUESTAPI", "/api/XMLHTTPREQUESTAPI", id="acronym-stack"),
        pytest.param("/files/xml.http.requests.documentation.html", "/files/xml.http.requests.documentation.html", id="dotted-words-filename"),
        pytest.param("/files/Summer2025.Sale2025", "/files/Summer2025.Sale2025", id="dotted-mixed-benign"),
        pytest.param("/p/A1BﬃC2ﬃD3eF", f"/p/{MARKER}", id="raw-nfkc-ligature-path"),
        pytest.param("/p/QZ-123456-XK-987654-WJ", f"/p/{MARKER}", id="serial-groups-path"),
        pytest.param("/p?q=QZ-123456-XK-987654-WJ", f"/p?q={MARKER}", id="serial-groups-query"),
        pytest.param("/files/html.css.xml.http.reference.html", "/files/html.css.xml.http.reference.html", id="dotted-acronym-filename"),
        pytest.param("/p/q%3Dparis%253Blang%253Den", f"/p/q={MARKER}", id="encoded-semi-deeper-than-equals"),
        pytest.param("/p/x%3Blang%253Den", f"/p/{MARKER}", id="encoded-semi-before-equals"),
        pytest.param("/p/notes%20Ab3Cd5Ef7Gh9Jk2Lm4No6Pq8Rs0", f"/p/{MARKER}", id="space-joined-token"),
        pytest.param("/p/%5BAb3Cd5Ef7Gh9Jk2Lm4No6Pq8Rs0%5D", f"/p/{MARKER}", id="bracket-wrapped-token"),
        pytest.param("/p/Ab3Cd5Ef7Gh9Jk2Lm4No6Pq8Rs0%3Fnotes", f"/p/{MARKER}", id="question-joined-token"),
        pytest.param("/files/how-to-read-the-report.html", "/files/how-to-read-the-report.html", id="hyphenated-filename"),
        pytest.param("/docs/rfc9110.section.15.5.1.html", "/docs/rfc9110.section.15.5.1.html", id="rfc-version-path"),
        pytest.param("/releases/python-3.12.10-linux-x86_64", "/releases/python-3.12.10-linux-x86_64", id="release-name"),
        pytest.param("/docs?q=this-is-the-contributors-guide.html", "/docs?q=this-is-the-contributors-guide.html", id="hyphenated-query-filename"),
        pytest.param("/p/notes%EF%BC%9DXKQPZMWJVBNDFGTY", f"/p/{MARKER}", id="fullwidth-equals-token"),
        pytest.param("/docs/rfc9110.section.15.5.1.1.1.1.1.html", "/docs/rfc9110.section.15.5.1.1.1.1.1.html", id="rfc-long-section"),
        pytest.param("/p/guide%20notes%3Bdraft", "/p/guide%20notes%3Bdraft", id="encoded-matrix-space-head"),
        pytest.param("/p/guide%20notes;draft", "/p/guide%20notes;draft", id="literal-matrix-space-head"),
        pytest.param(
            "/guide%3Bq%3Dparis%253Bstate%253DXKQPZMWJVBNDFGTY",
            f"/{MARKER}",
            id="matrix-deeper-peer-promotion",
        ),
        pytest.param("/files/chapter.100.section.200.html", "/files/chapter.100.section.200.html", id="chapter-numbers"),
        pytest.param(
            "/files/getting.started.en.gb.guide.html",
            "/files/getting.started.en.gb.guide.html",
            id="locale-dotted-filename",
        ),
        pytest.param("/docs?q=qz.1234.xk.9876.wj.qp.zm.5678", f"/docs?q={MARKER}", id="lowercase-serial-groups"),
        pytest.param("/files/chapter.2024.section.2025.html", "/files/chapter.2024.section.2025.html", id="chapter-years"),
        pytest.param("/files/XML-HTTP-REQUEST-API.html", "/files/XML-HTTP-REQUEST-API.html", id="acronym-stem-filename"),
        pytest.param("/p/QZX-KMW-JVB-NDF-GTY", f"/p/{MARKER}", id="fragmented-acronym-stack"),
        pytest.param("/p%3Bdraft%20notes", "/p%3Bdraft%20notes", id="encoded-matrix-space-flag"),
        pytest.param("/p;draft%20notes", "/p;draft%20notes", id="literal-matrix-space-flag"),
        pytest.param("/p%3Bdraft%3D", "/p%3Bdraft%3D", id="encoded-matrix-empty-assignment"),
        pytest.param("/p;draft=", "/p;draft=", id="literal-matrix-empty-assignment"),
        pytest.param("/p;draft%3D", f"/p;draft={MARKER}", id="literal-matrix-encoded-empty"),
        pytest.param("/p%3Blang%3D", "/p%3Blang%3D", id="encoded-matrix-empty-public"),
        pytest.param("/p;lang%3D", "/p;lang%3D", id="literal-matrix-empty-public"),
        pytest.param("/p;flag%25252520x", f"/p;{MARKER}", id="literal-matrix-flag-residual"),
        pytest.param("/p;draft:paris", f"/p;{MARKER}", id="matrix-colon-assignment"),
        pytest.param("/p%3Bdraft%3Aparis", f"/{MARKER}", id="encoded-matrix-colon-assignment"),
        pytest.param("/guide%3FKx7Pq9Mb4Rt6", f"/{MARKER}", id="encoded-query-opaque-tail"),
        pytest.param("/guide%23Kx7Pq9Mb4Rt6", f"/{MARKER}", id="encoded-fragment-opaque-tail"),
        pytest.param("/guide%3Fdraft%3Aparis", f"/{MARKER}", id="encoded-query-colon-assignment"),
        pytest.param("/guide%23draft%3Aparis", f"/{MARKER}", id="encoded-fragment-colon-assignment"),
        pytest.param("/p/QZX.KMW.JVB.NDF.GTY", f"/p/{MARKER}", id="dotted-fragmented-stack"),
        pytest.param("/files/css.html.xml.http.js", "/files/css.html.xml.http.js", id="tech-dotted-filename"),
        pytest.param("/files/Getting.Started.With.The.Guide.html", "/files/Getting.Started.With.The.Guide.html", id="title-case-dotted-filename"),
        pytest.param("/p/QZX.KMW.JVB.NDF.GTY.html", f"/p/{MARKER}", id="fragmented-stack-html-suffix"),
        pytest.param("/docs?q=QZX.KMW.JVB.NDF.GTY.html", f"/docs?q={MARKER}", id="fragmented-stack-html-query"),
    ],
)
def test_residual_classes_in_url_positions(suffix, expected):
    exported, rendered = _exported_url(HOST + suffix)
    assert exported == HOST + expected
    assert FAKE not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/returns-2024/annual-report-2024",
        "/method?q=annual-report-2024",
        "/method?q=annualreport2025final",
        "/reset/ANNUALREPORT2025",
        "/reset/WINTER2025COLLECTION",
        "/reset/summer2025sale2025x",
        "/reset/ABCDEFGHIJKLMNOP",
        "/reset/zxqvkj9w8er7ty6ui5",
        "/reset/AB12CD34",
        "/releases/1.2.3/notes",
        "/releases/v1.2.3.4.5.6/notes",
        "/files/report-2024.pdf",
        "/files/annual-report-2024.pdf",
        "/mirror/example.test/guide",
        "/method/~sam/returns-2024",
        "/reset/report!2024",
        "/files/annual%20report",
        f"/method/{_encode_rounds('paris', 2)}",
        f"/method?q={_encode_rounds('paris', 1)}",
        f"/reset/{NUMERIC_19}",
        f"/method?q={NUMERIC_19}",
        f"/method?state={UPPER_DIGIT_20}",
        f"/method?hash={LOWER_RANDOM_24}",
        "/method/ｐａｒｉｓ",
        "/v1/users/2025-01-03",
        "/reset/20250103T120000Z",
        "/10.1234/abcd.2024.001",
        "/files/annual.report.2025",
        "/files/ANNUAL.REPORT.2025",
    ],
    ids=[
        "slugs", "slug-query", "word-concat-query", "upper-word-year",
        "upper-word-year-word", "lower-word-digits", "alphabet",
        "lower-random-19-residual", "short-upper-id", "version",
        "version-many-dots", "filename", "filename-slug", "domain-segment",
        "tilde-user", "bang-short", "encoded-space-slug", "encoded-2x-paris",
        "encoded-1x-paris-query", "numeric-19-path", "numeric-19-query",
        "state-exempt", "hash-exempt", "fullwidth-benign-path", "date",
        "timestamp-compact", "doi-path",
        "dotted-slug-lower", "dotted-slug-upper",
    ],
)
def test_benign_boundaries_keep_original_spelling(suffix):
    exported, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize(
    "value,expected",
    [
        pytest.param(
            "//example.test:443?Ab3Cd5Ef7Gh9Jk2", f"//example.test:443?{MARKER}", id="protocol-relative-query"
        ),
        pytest.param(
            "//example.test:443#Ab3Cd5Ef7Gh9Jk2", f"//example.test:443#{MARKER}", id="protocol-relative-fragment"
        ),
        pytest.param(
            "//example.test:443/method?q=paris", "//example.test:443/method?q=paris", id="protocol-relative-benign"
        ),
        pytest.param(
            "urn:example:guide%20notes;XKQPZMWJVBNDFGTY", MARKER, id="opaque-matrix-flag"
        ),
        pytest.param(
            "urn:example:guide%20notes;draft", "urn:example:guide%20notes;draft", id="opaque-matrix-benign"
        ),
        pytest.param(
            "urn:example:guide%20notes,XKQPZMWJVBNDFGTY", MARKER, id="opaque-comma-flag"
        ),
        pytest.param(
            "//example.test:Ab3Cd5Ef7Gh9Jk2Lm4No6Pq8Rs0%40example.test?lang=en",
            "//redacted@example.test?lang=en",
            id="protocol-relative-encoded-userinfo",
        ),
        pytest.param(
            "//example.test:XK7P2M9Q4R8T5W1Z3B6N/method", MARKER, id="protocol-relative-token-port"
        ),
        pytest.param(
            "//example.test:12345678901234567890/p?lang=en", MARKER, id="protocol-relative-port-range"
        ),
        pytest.param(
            "//example.test:/docs?lang=en", "//example.test:/docs?lang=en", id="protocol-relative-empty-port"
        ),
        pytest.param(
            "https://XKQPZMWJVBNDFGTY%25252540example.test/docs?lang=en",
            MARKER,
            id="web-deep-encoded-userinfo",
        ),
        pytest.param(
            "urn:notes%EF%BC%9DXKQPZMWJVBNDFGTY", MARKER, id="opaque-fullwidth-equals"
        ),
        pytest.param(
            "https://example.test:XKQPZMWJVBNDFGTY/docs?lang=en", MARKER, id="web-token-port"
        ),
        pytest.param(
            "https://example.test:12345678901234567890/docs?lang=en", MARKER, id="web-port-range"
        ),
        pytest.param(
            "https://user@XKQPZMWJVBNDFGTY%40example.test/docs?lang=en",
            "https://redacted@example.test/docs?lang=en",
            id="web-mixed-userinfo",
        ),
        pytest.param(
            "https://XKQPZMWJVBNDFGTY.example.test/docs?lang=en",
            "https://redacted.example.test/docs?lang=en",
            id="web-host-label",
        ),
        pytest.param(
            "//XKQPZMWJVBNDFGTY.example.test/docs?lang=en",
            "//redacted.example.test/docs?lang=en",
            id="protocol-relative-host-label",
        ),
        pytest.param("//[XKQPZMWJVBNDFGTY]/docs?lang=en", MARKER, id="protocol-relative-bracket-host"),
        pytest.param("XKQPZMWJVBNDFGTY:guide", MARKER, id="opaque-scheme-name"),
        pytest.param(
            "//example.test:²/docs?lang=en", MARKER, id="protocol-relative-superscript-port"
        ),
        pytest.param(
            "https://user%40example.test%3AXKQPZMWJVBNDFGTY/docs", MARKER, id="web-decoded-port"
        ),
        pytest.param(
            "https://example.test:000000000000000000000443/docs", MARKER, id="web-zero-padded-port"
        ),
        pytest.param(
            "//host.example:000000000000000000000443/docs?lang=en",
            MARKER,
            id="protocol-relative-zero-padded-port",
        ),
        pytest.param(
            "https://[fe80::1%25XKQPZMWJVBNDFGTY]/docs", MARKER, id="web-ipv6-scope"
        ),
        pytest.param("//[fe80::1%25XKQPZMWJVBNDFGTY]/docs", MARKER, id="protocol-relative-ipv6-scope"),
        pytest.param(
            "https://[fe80::1%25eth0]/docs?lang=en",
            "https://[fe80::1%25eth0]/docs?lang=en",
            id="web-ipv6-scope-benign",
        ),
        pytest.param(
            "https://XKQPZMWJVBNDFGTY=x.example.test/doc",
            "https://redacted.example.test/doc",
            id="web-host-label-equals",
        ),
        pytest.param(
            "https://XKQP\u200bZMWJ\u200bVBND\u200bFGTY.example.test/docs",
            "https://redacted.example.test/docs",
            id="web-host-label-zwsp",
        ),
        pytest.param(
            "https://example.test./docs?lang=en",
            "https://example.test./docs?lang=en",
            id="web-trailing-dot",
        ),
        pytest.param(
            "https://annual-report-2024.example.test/docs?lang=en",
            "https://annual-report-2024.example.test/docs?lang=en",
            id="web-word-shaped-label",
        ),
        pytest.param(
            "//example.test:" + "9" * 4301 + "/docs", MARKER, id="protocol-relative-oversized-port"
        ),
        pytest.param(
            "https://example.test:00443/docs?lang=en",
            "https://example.test:00443/docs?lang=en",
            id="web-short-zero-padded-port",
        ),
        pytest.param(
            "https://XKQP%5AZMWJVBNDFGTY.example.test/docs",
            "https://redacted.example.test/docs",
            id="web-host-label-encoded",
        ),
        pytest.param("https://[fe80::1%25]/docs", MARKER, id="web-empty-zone"),
        pytest.param("//[127.0.0.1]/docs?lang=en", MARKER, id="protocol-relative-bracket-ipv4"),
        pytest.param(
            "https://[v1.fe80]/docs?lang=en",
            "https://[v1.fe80]/docs?lang=en",
            id="web-ipvfuture",
        ),
        pytest.param(
            "https://[v1.XKQPZMWJVBNDFGTY]/docs", MARKER, id="web-ipvfuture-shaped"
        ),
        pytest.param(
            "https://XKQPZMWJ=VBNDFGTY.example.test/docs",
            "https://redacted.example.test/docs",
            id="web-host-label-equals-split",
        ),
        pytest.param(
            "https://XKQPZMWJ%3DVBNDFGTY.example.test/docs",
            "https://redacted.example.test/docs",
            id="web-host-label-encoded-equals-split",
        ),
        pytest.param(
            "https://[v12345678901234567890.fe80]/docs", MARKER, id="web-ipvfuture-version"
        ),
        pytest.param(
            "https://example.test%3A99999/docs", MARKER, id="web-encoded-colon-port"
        ),
        pytest.param(
            "https://example.test%3A443/docs?lang=en",
            "https://example.test%3A443/docs?lang=en",
            id="web-encoded-colon-valid-port",
        ),
        pytest.param(
            "https://example.test%3A65536:443/guide", MARKER, id="web-double-colon-port"
        ),
        pytest.param(
            "//example.test%3A443/guide?lang=en",
            "//example.test%3A443/guide?lang=en",
            id="protocol-relative-encoded-colon-port",
        ),
        pytest.param(
            "Kx7Pq9Mb4Rt6.example.test/docs?lang=en",
            "redacted.example.test/docs?lang=en",
            id="scheme-less-host-label",
        ),
        pytest.param(
            "https://Kx7Pq9Mb4Rt6.example.test/docs?lang=en",
            "https://redacted.example.test/docs?lang=en",
            id="web-mixed-host-label",
        ),
        pytest.param(
            "Kx7Pq9Mb4Rt6%2Eexample.test/docs?lang=en",
            "redacted.test/docs?lang=en",
            id="scheme-less-host-encoded-dot",
        ),
        pytest.param(
            "//example.test%3A443/guide",
            "//example.test%3A443/guide",
            id="protocol-relative-encoded-colon-no-query",
        ),
        pytest.param("home?lang=en", "home?lang=en", id="lone-root-word-query"),
        pytest.param(
            "example.test%2Fguide%3Bdraft%3Dparis?lang=en",
            MARKER,
            id="encoded-host-path-boundary",
        ),
        pytest.param(
            "https://ＸＫＱＰＺＭＷＪ=VBNDFGTY.example.test/docs",
            "https://redacted.example.test/docs",
            id="web-host-label-fullwidth-equals",
        ),
        pytest.param("https://%3A443/guide", MARKER, id="web-empty-decoded-host"),
        pytest.param(
            "https://example.test%2Fguide%3Bdraft%3Dparis/docs",
            MARKER,
            id="web-authority-decoded-matrix",
        ),
        pytest.param(
            "https://guideXKQPZMWJVBNDFGTY.example.test/docs",
            "https://redacted.example.test/docs",
            id="web-host-label-suffix-token",
        ),
        pytest.param(
            "//[fe80::1%25guide12345678901234567890]/docs",
            MARKER,
            id="protocol-relative-zone-numeric-suffix",
        ),
        pytest.param(
            "https://user%25252540@example.test/docs?lang=en",
            MARKER,
            id="web-userinfo-residual-encoding",
        ),
        pytest.param("example%2Etest/guide", MARKER, id="scheme-less-encoded-host-no-params"),
        pytest.param(
            "https://[fe80::1%3bdraft=zk7v9m2p]/docs", MARKER, id="web-zone-matrix"
        ),
        pytest.param(
            "//[fe80::1%25x%3Bdraft%3Dparis]/docs", MARKER, id="protocol-relative-zone-matrix"
        ),
        pytest.param(
            "https://example.test%5Cguide%3Bdraft%3Dparis/docs",
            MARKER,
            id="web-authority-decoded-backslash",
        ),
        pytest.param(
            "https://user:pass%40example.test/guide?lang=en",
            "https://redacted@example.test/guide?lang=en",
            id="web-encoded-userinfo-port-recovery",
        ),
        pytest.param(
            "//[fe80::1%3Bdraft%3Dparis]%40example.test/docs",
            MARKER,
            id="protocol-relative-bracketed-userinfo-recovery",
        ),
        pytest.param(
            "//%5Bfe80::1%3Bdraft%3Dparis%5D%40example.test/docs",
            MARKER,
            id="protocol-relative-encoded-bracket-recovery",
        ),
        pytest.param(
            "https://[v1.a;b]/docs?lang=en",
            "https://[v1.a;b]/docs?lang=en",
            id="web-ipvfuture-semicolon",
        ),
        pytest.param(
            "https://[v1.a;draft=paris]/docs",
            MARKER,
            id="web-ipvfuture-assignment",
        ),
        pytest.param(
            "https://[fe80::1%25draft=zk7v9m2p]/docs",
            MARKER,
            id="web-zone-assignment",
        ),
        pytest.param(
            "https://[fe80::1%25draft%3Azk7v9m2p]/docs",
            MARKER,
            id="web-zone-colon-assignment",
        ),
        pytest.param(
            "https://[v1.a;draft:paris]/docs",
            MARKER,
            id="web-ipvfuture-colon-assignment",
        ),
        pytest.param("urn:guide;draft:paris", MARKER, id="opaque-matrix-colon"),
        pytest.param("urn:guide%3Bdraft%3Aparis", MARKER, id="opaque-encoded-matrix-colon"),
        pytest.param("urn:guide%3Fdraft%3Azk7v9m2p", MARKER, id="opaque-encoded-query-colon"),
        pytest.param("urn:guide%23draft%3Azk7v9m2p", MARKER, id="opaque-encoded-fragment-colon"),
        pytest.param(
            "https://[v1.a:7]/docs?lang=en",
            "https://[v1.a:7]/docs?lang=en",
            id="web-ipvfuture-colon-punctuation",
        ),
        pytest.param(
            "https://[v1.lang=en]/docs?lang=en",
            "https://[v1.lang=en]/docs?lang=en",
            id="web-ipvfuture-first-atom-equals",
        ),
        pytest.param(
            "https://[v1.lang:en]/docs?lang=en",
            "https://[v1.lang:en]/docs?lang=en",
            id="web-ipvfuture-first-atom-colon",
        ),
        pytest.param(
            "https://user%3Bname@[::1]/guide?lang=en",
            "https://redacted@[::1]/guide?lang=en",
            id="web-ipv6-encoded-userinfo-punctuation",
        ),
    ],
)
def test_reference_forms_validate_parameters(value, expected):
    exported, _ = _exported_url(value)
    assert exported == expected


@pytest.mark.parametrize(
    "value",
    [
        "release-notes?XKQPZMWJVBNDFGTY",
        "release-notes#XKQPZMWJVBNDFGTY",
        "release-notes;XKQPZMWJVBNDFGTY",
        "See release-notes?XKQPZMWJVBNDFGTY for details",
        "XKQPZMWJVBNDFGTY?draft",
        "XKQPZMWJVBNDFGTY#draft",
        "XKQPZMWJVBNDFGTY;draft",
        "XKQPZMWJ\tVBNDFGTY?draft",
        "See guide/XKQPZMWJVBNDFGTY today",
        "guide/XKQPZMWJ\tVBNDFGTY",
        "release-notes?XKQPZMWJ\tVBNDFGTY=paris",
        "guide;XKQPZMWJ\tVBNDFGTY=draft",
        "guide?q=paris&XKQPZMWJ\tVBNDFGTY=draft",
        "guide?q=paris#XKQPZMWJ\tVBNDFGTY=draft",
    ],
    ids=[
        "relative-query-flag", "relative-anchor", "relative-matrix-flag", "relative-in-prose",
        "token-head-query", "token-head-anchor", "token-head-matrix", "tab-split-token-head",
        "path-only-in-prose", "path-only-tab-split", "tab-split-query-name", "tab-split-matrix-name",
        "tab-split-later-name", "tab-split-fragment-name",
    ],
)
def test_free_text_relative_flags_are_recognized(value):
    exported, rendered = _exported_url(value, "source_name")
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert MARKER in exported


def test_path_only_reference_masks_segmentwise_in_prose():
    exported, _ = _exported_url(
        "See guide/XKQPZMWJVBNDFGTY today", "source_name"
    )
    assert exported == f"See guide/{MARKER} today"


@pytest.mark.parametrize(
    "value,expected",
    [
        (
            "See guide/notes/XKQPZMWJVBNDFGTY today",
            f"See guide/notes/{MARKER} today",
        ),
        (
            "See guide/notes%20copy/XKQPZMWJVBNDFGTY today",
            f"See guide/notes%20copy/{MARKER} today",
        ),
        (
            "See guide/XKQPZMWJVBNDFGTY. today",
            f"See guide/{MARKER} today",
        ),
    ],
    ids=["three-segment", "encoded-segment", "trailing-punctuation"],
)
def test_path_only_reference_keeps_benign_segments_and_prose(value, expected):
    exported, _ = _exported_url(value, "source_name")
    assert exported == expected


@pytest.mark.parametrize(
    "value",
    [
        "guide/XKQPZMWJVBNDFGTY=paris today",
        "guide/XKQPZMWJVBNDFGTY%3Dparis today",
        "./guide/XKQPZMWJVBNDFGTY today",
        "../guide/XKQPZMWJVBNDFGTY today",
        "%2E%2E/guide/XKQPZMWJVBNDFGTY today",
        "home/guide/XKQPZMWJVBNDFGTY today",
        "guide/XKQPZMWJ\tVBNDFGTY=paris today",
        "guide/XKQPZMWJ\tVBNDFGTY%3Dparis today",
        "..%2Fguide/XKQPZMWJVBNDFGTY today",
        "home%2Fguide/XKQPZMWJVBNDFGTY today",
        "example.test/guide/https%3A%2F%2Fx.test today",
    ],
    ids=[
        "path-assignment-name", "path-encoded-assignment-name", "dot-relative",
        "dotdot-relative", "encoded-dotdot", "root-dir-prefix",
        "tab-split-path-name", "tab-split-path-encoded-name",
        "encoded-slash-dotdot", "encoded-slash-root", "encoded-embedded-scheme",
    ],
)
def test_path_assignment_names_and_local_prefixes_mask(value):
    exported, rendered = _exported_url(value, "source_name")
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert MARKER in exported


def test_methodology_url_trailing_space_fails_closed():
    exported, rendered = _exported_url("guide/notes/XKQPZMWJVBNDFGTY ")
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert exported == MARKER


def test_methodology_url_prose_before_reference_not_glued():
    exported, _ = _exported_url("See example.test/guide?lang=en")
    assert exported == "See example.test/guide?lang=en"


@pytest.mark.parametrize(
    "value",
    ["See\texample.test/guide?lang=en", "See\nexample.test/guide?lang=en"],
    ids=["tab", "newline"],
)
def test_methodology_url_soft_whitespace_prose_not_glued(value):
    exported, _ = _exported_url(value)
    assert exported == value


def test_methodology_url_soft_whitespace_prose_with_masked_value():
    exported, _ = _exported_url("See\texample.test/guide?draft=paris")
    assert exported == f"See\texample.test/guide?draft={MARKER}"


def test_methodology_url_soft_split_rejected_scheme_masks():
    exported, rendered = _exported_url("java\tscript:alert(1)")
    assert exported == MARKER
    assert "alert" not in rendered


def test_methodology_url_wrapped_soft_split_rejected_scheme_masks():
    exported, rendered = _exported_url("(java\tscript:alert(1))")
    assert "alert" not in rendered
    assert MARKER in exported


def test_methodology_url_prose_then_soft_split_reference():
    exported, rendered = _exported_url("See\tguide/XKQPZMWJ\tVBNDFGTY")
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert exported == f"See\tguide/{MARKER}"


def test_methodology_url_tab_split_https_scheme_normalizes():
    exported, _ = _exported_url("ht\ttps://example.test/guide?lang=en")
    assert exported == "https://example.test/guide?lang=en"


def test_methodology_url_prose_before_https_reference():
    exported, _ = _exported_url("See\thttps://example.test/guide?lang=en")
    assert exported == "See\thttps://example.test/guide?lang=en"


def test_methodology_url_tab_split_standalone_reference_masks():
    exported, rendered = _exported_url("XKQPZMWJ\tVBNDFGTY?draft")
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert MARKER in exported


def test_free_text_prose_before_tab_split_https_reference():
    exported, rendered = _exported_url(
        "See\thttps://example.test/guide/XKQPZMWJ\tVBNDFGTY today", "source_name"
    )
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert exported == f"See\thttps://example.test/guide/{MARKER} today"


def test_free_text_two_prose_words_before_tab_split_https_reference():
    exported, rendered = _exported_url(
        "See\tnotes\thttps://example.test/guide/XKQPZMWJ\tVBNDFGTY today",
        "source_name",
    )
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert exported == f"See\tnotes\thttps://example.test/guide/{MARKER} today"


def test_methodology_url_two_prose_words_before_https_reference():
    exported, _ = _exported_url("See\tnotes\thttps://example.test/guide?lang=en")
    assert exported == "See\tnotes\thttps://example.test/guide?lang=en"


def test_methodology_url_consecutive_tabs_before_https_reference():
    exported, _ = _exported_url("See\t\tnotes\thttps://example.test/guide?lang=en")
    assert exported == "See\t\tnotes\thttps://example.test/guide?lang=en"


def test_methodology_url_mixed_whitespace_before_https_reference():
    exported, _ = _exported_url("See\t\tnotes\t https://example.test/guide?lang=en")
    assert exported == "See\t\tnotes\t https://example.test/guide?lang=en"


def test_methodology_url_tab_then_space_prose_before_https_reference():
    exported, _ = _exported_url("See\t notes https://example.test/guide?lang=en")
    assert exported == "See\t notes https://example.test/guide?lang=en"


def test_methodology_url_prose_then_spaced_query_value_masks():
    exported, rendered = _exported_url(
        "See\thttps://example.test/guide?draft= zk7v9m2p"
    )
    assert "zk7v9m2p" not in rendered
    assert MARKER in exported


def test_free_text_many_prose_words_before_tab_split_reference():
    prose = "\t".join(f"word{index}" for index in range(17))
    exported, rendered = _exported_url(
        f"{prose}\thttps://example.test/guide/XKQPZMWJ\tVBNDFGTY today",
        "source_name",
    )
    assert "XKQPZMWJVBNDFGTY" not in rendered
    assert MARKER in exported


def test_free_text_schemeless_matrix_colon_masks():
    exported, rendered = _exported_url("guide;draft:paris today", "source_name")
    assert "paris" not in rendered
    assert MARKER in exported


@pytest.mark.parametrize(
    "url,expected",
    [
        ("/p/guideXKQPZMWJVBNDFGTY", f"/p/{MARKER}"),
        ("/docs?q=guideXKQPZMWJVBNDFGTY", f"/docs?q={MARKER}"),
        ("/docs?q=guide12345678901234567890", f"/docs?q={MARKER}"),
    ],
    ids=["embedded-run-path", "embedded-run-query", "embedded-digit-run-query"],
)
def test_embedded_credential_runs_mask(url, expected):
    exported, _ = _exported_url("https://example.test" + url)
    assert exported == "https://example.test" + expected


@pytest.mark.parametrize(
    "value,expected",
    [
        ("See //example%2Etest/guide today", "See //example%2Etest/guide today"),
        ("See //[::1]/guide today", "See //[::1]/guide today"),
    ],
    ids=["encoded-dot-protocol-relative", "ipv6-protocol-relative"],
)
def test_free_text_protocol_relative_benign_survives(value, expected):
    exported, _ = _exported_url(value, "source_name")
    assert exported == expected
```


## `tests/integration/test_fix_r2_02c_fragmented_stack_bearing.py`
```
"""FIX-R2-02c: fragmented single-case letter stacks (license-key shape)
mask even when a short segment carries a vowel or y.

The FIX-R2-02b confirmation found that hyphenated, dotted and
underscore stacks such as QZA-KMW-JVB-NDF-GTY and
QZAK-MEJV-BNDF-GTYA survived because any segment of three or more
letters containing a vowel (or four or more containing y) bore the
whole stack. A segment now bears word shape only when it is a tech
piece, a year-shaped digit segment, or carries a letter run of
five or more wordlike letters, and the bearing segments must carry
at least a third of the stack's letters and digits. The consonant
cluster bound for wordlike runs tightens from ten to six, with an
acronym-stack exception for runs such as XMLHTTPREQUESTAPI.
Synthetic values only."""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from basismatch.io import _letter_run_is_wordlike, _segment_bears, report_to_json, run_audit

PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
HOST = "https://example.test"
MARKER = "[redacted-path]"


def _exported_url(url: str, field: str = "methodology_url") -> tuple[str, str, dict]:
    returns = (PRESET / "returns.csv").read_text(encoding="utf-8")
    contract = json.loads((PRESET / "contract.json").read_text(encoding="utf-8"))
    contract["series"]["strategy"][field] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report), report


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("QZA-KMW-JVB-NDF-GTY", id="stack-5x3-vowel"),
        pytest.param("QZAK-MEJV-BNDF-GTYA", id="stack-4x4"),
        pytest.param("QZAK-MEJV-BNDF-GTYA-XKQW-PLMK", id="stack-6x4"),
        pytest.param("QZX-KMW-JVB-NDF-GTYA", id="stack-5x3-y4"),
        pytest.param("QZXK-MWJV-BNDF-GTYX", id="stack-y-only-4x4"),
        pytest.param("QZA-KMW-JVB-NDF-GTY-XKQ-PLM", id="stack-7x3-vowel"),
        pytest.param("qza-kmw-jvb-ndf-gtya-xkq", id="stack-lower-20"),
        pytest.param("QZA.KMW.JVB.NDF.GTY", id="stack-dotted-vowel"),
        pytest.param("QZAK.MEJV.BNDF.GTYA", id="stack-dotted-4x4"),
        pytest.param("QZAK.MEJV.BNDF.GTYA.XKQW.PLMK", id="stack-dotted-6x4"),
        pytest.param("qza.kmw.jvb.ndf.gtya.xkq.plm", id="stack-lower-dotted-22"),
        pytest.param("QZA_KMW_JVB_NDF_GTY", id="stack-underscore"),
        pytest.param("QZAK_MEJV_BNDF_GTYA", id="stack-underscore-4x4"),
        pytest.param("qza_kmw_jvb_ndf_gtya_xkq", id="stack-lower-underscore-20"),
        pytest.param("REPORT-QZX-KMW-JVB-NDF-GTY", id="mixed-share-below-third"),
        pytest.param("REPORT.QZX.KMW.JVB.NDF.GTY", id="mixed-share-below-third-dotted"),
        pytest.param("MEJA-KOWA-JVBA-NDFA", id="all-vowel-4seg"),
        pytest.param("QZ9-KM8-JV7-ND6-GT5", id="digit-serial-segments"),
        pytest.param("QZA.KMW.JVB.NDF.GTY.html", id="stack-html-suffix"),
        pytest.param("Qza-Kmw-Jvb-Ndf-Gty-Xkq-Plm-Wbn", id="title-case-8seg"),
        pytest.param("QZXKMWAMEJVBNDFGTY", id="cluster6-unsegmented"),
        pytest.param("QZAKMEJVBNDFGTYA", id="cluster8-unsegmented"),
        pytest.param("QZAKMEJVBNDF2025", id="cluster8-letters-year"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_fragmented_stacks_are_redacted(prefix, token):
    exported, rendered, _ = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/api/XML-HTTP-REQUEST-API",
        "/api/XMLHTTPREQUESTAPI",
        "/files/XML-HTTP-REQUEST-API.html",
        "/files/html.css.xml.http.reference.html",
        "/returns-2024/annual-report-2024",
        "/method?q=annual-report-2024",
        "/files/chapter.2024.section.2025.html",
        "/docs/rfc9110.section.15.5.1.1.1.1.1",
        "/files/getting.started.en.gb.guide.html",
        "/method/~sam/returns-2024",
        "/files/how-to-read-the-report.html",
        "/files/css.html.xml.http.js",
        "/files/xml.http.requests.documentation.html",
        "/files/Getting.Started.With.The.Guide.html",
        "/p/REPORT-QZX-KMW-JVB-NDF",
        "/p/strengths-rhythm-schwarzenegger",
        "/p/STRENGTHSRHYTHM",
        "/p/SCHWARZENEGGER2025",
        "/reset/ANNUALREPORT2025",
        "/p/qza-kmw-jvb",
        "/p/qza-kmw-jvb-ndf-gty",
        "/p/qza.kmw.jvb.ndf.gtya.xkq",
        "/p/MEJAVBNODFGTYAXKQW",
        "/p/mejavbnodfgtyaxkqwpa",
        "/p/VOKAZEBUXOQIWAKEMZ42",
        "/p/Qza-Kmw-Jvb-Ndf-Gty",
    ],
    ids=[
        "acronym-slug", "acronym-concat", "acronym-stem-file",
        "dotted-acronym-file", "slugs", "slug-query", "chapter-years",
        "rfc-sections", "locale-file", "tilde-user",
        "hyphenated-filename", "tech-dotted", "dotted-words",
        "title-dotted", "mixed-share-exactly-third", "strengths-slug",
        "strengths-concat", "schwarzenegger-year", "word-year",
        "short-slug", "lower-stack-below-threshold",
        "lower-dotted-19-residual", "vowel-letters-residual",
        "vowel-letters-residual-lower", "pronounceable-residual",
        "title-case-stack-residual",
    ],
)
def test_benign_stacks_keep_original_spelling(suffix):
    exported, _, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize(
    "segment,bears",
    [
        ("QZA", False),
        ("MEJV", False),
        ("GTYA", False),
        ("GTY", False),
        ("REQUEST", True),
        ("report", True),
        ("returns", True),
        ("http", True),
        ("XML", True),
        ("2024", True),
        ("rfc9110", True),
        ("x86", True),
        ("QZ9", False),
        ("v2", False),
        ("oauth", True),
        ("strengths", True),
        ("rhythm", True),
        ("schwarzenegger", True),
    ],
)
def test_segment_bearing(segment, bears):
    assert _segment_bears(segment) is bears


@pytest.mark.parametrize(
    "run,wordlike",
    [
        ("strengths", True),
        ("rhythm", True),
        ("schwarzenegger", True),
        ("XMLHTTPREQUESTAPI", True),
        ("XMLHTTPREQUEST", True),
        ("QZXKMWAMEJVBNDFGTY", False),
        ("QZAKMEJVBNDFGTYA", False),
        ("MEJAVBNODFGTYAXKQW", True),
        ("ANNUALREPORT", True),
    ],
)
def test_letter_run_wordlike_cluster_bound(run, wordlike):
    assert _letter_run_is_wordlike(run) is wordlike


def test_stack_masking_does_not_change_verdict():
    _, _, benign = _exported_url(f"{HOST}/returns-2024/annual-report-2024")
    _, _, stacked = _exported_url(f"{HOST}/reset/QZAK-MEJV-BNDF-GTYA-XKQW-PLMK")
    assert stacked["verdict"] == benign["verdict"]
    assert stacked["cumulative"] == benign["cumulative"]
    assert stacked["reconciliation"] == benign["reconciliation"]
```


## `tests/integration/test_fix_r2_02d_bearing_narrowing.py`
```
"""FIX-R2-02d: narrow digit-bearing and generalize the dotted
bearing-share check, closing the two bearing-rule holes the
FIX-R2-02c confirmation reproduced.

Digit-bearing was too broad: any segment with at most four digits
and a digit run of two or more bore a stack, so license-key serial
groups such as AB12-CD34-EF56-GH78 and QZ99-KM88-JV77-ND66 survived.
A pure digit segment now bears only when it is a true year (four
digits, 1900-2099); a letter-plus-digit segment bears on digits
only when its letter part is a technology piece or a lowercase
identifier shape (one letter run and one digit run of two to four
digits: a single letter as in x86, or at least three letters with
a digit run of at least three as in rfc9110 and sha256), with
every digit run at most four digits. Serial groups such as AB12,
QZ99, 1234, 5678 and QZ9 do not bear. A letter run of five or
more wordlike letters still bears on its own (report2024,
section2025).

Dotted bearing was too narrow: the bearing-share check ran only
when every piece was a short pure-letter piece, so one long word
or digit piece exempted a whole fragment stack
(QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html,
QZA.KMW.JVB.NDF.2024.GTYA). The check now applies to every
separator stack of three or more pieces totalling at least
sixteen letters and digits, as well as to all-short stacks as
before, with a trailing filename extension not bearing the stack.

The acronym-stack exception tightens: technology pieces must
cover at least half of a run (was a third), so
XMLQZAKMHTTPEJVBNAPIQZAKM masks while XMLHTTPREQUESTAPI, whose
tech pieces cover ten of seventeen letters, survives. Synthetic
values only."""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from basismatch.io import _letter_run_is_wordlike, _segment_bears, report_to_json, run_audit

PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
HOST = "https://example.test"
MARKER = "[redacted-path]"


def _exported_url(url: str, field: str = "methodology_url") -> tuple[str, str, dict]:
    returns = (PRESET / "returns.csv").read_text(encoding="utf-8")
    contract = json.loads((PRESET / "contract.json").read_text(encoding="utf-8"))
    contract["series"]["strategy"][field] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report), report


@pytest.mark.parametrize(
    "token",
    [
        # Digit-bearing serial groups (02c confirmation section 2a).
        pytest.param("AB12-CD34-EF56-GH78", id="license-2x2-groups"),
        pytest.param("AB12-CD34-EF56-GH78-IJ90", id="license-2x2-groups-5"),
        pytest.param("QZ12-KM34-JV56-ND78", id="license-2x2-variant"),
        pytest.param("QZ99-KM88-JV77-ND66", id="license-high-digits"),
        pytest.param("ab12-cd34-ef56-gh78-ij90", id="license-lower-5-groups"),
        pytest.param("AB12.CD34.EF56.GH78", id="license-dotted"),
        pytest.param("QZX-1234-KMW-5678-JVB-NDF", id="non-year-digit-segments"),
        pytest.param("QZX-9999-KMW-8888-JVB-NDF", id="non-year-9999-segments"),
        pytest.param("1234-5678-ABCD-EFGH", id="digit-led-groups"),
        # Dotted bearing escape (02c confirmation section 2b).
        pytest.param(
            "QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html",
            id="dotted-word-piece-exemption",
        ),
        pytest.param(
            "QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.ZXQW.reference.html",
            id="dotted-word-piece-exemption-long",
        ),
        pytest.param("QZA.KMW.JVB.NDF.2024.GTYA", id="dotted-year-piece-exemption"),
        pytest.param("QZA.KMW.JVB.NDF.1234.GTYA", id="dotted-digit-piece-exemption"),
        # Hyphen twins of the dotted escapes keep masking.
        pytest.param(
            "QZA-KMW-JVB-NDF-GTYA-XKQW-PLMK-REFERENCE", id="hyphen-word-twin"
        ),
        pytest.param("QZA-KMW-JVB-NDF-2024-GTYA", id="hyphen-year-twin"),
        # Acronym-stack tightening (02c confirmation section 2c).
        pytest.param("XMLQZAKMHTTPEJVBNAPIQZAKM", id="acronym-fake-chunks"),
        pytest.param("XMLQZAKMHTTPEJVBN", id="acronym-fake-chunks-short"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_serial_and_dotted_escape_stacks_are_redacted(prefix, token):
    exported, rendered, _ = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/returns-2024/annual-report-2024",
        "/method?q=annual-report-2024",
        "/files/chapter.2024.section.2025.html",
        "/docs/rfc9110.section.15.5.1.1.1.1.1",
        "/files/html.css.xml.http.reference.html",
        "/files/getting.started.en.gb.guide.html",
        "/files/chapter.100.section.200.html",
        "/files/annual-report2024.html",
        "/files/section2025-notes.html",
        "/releases/1.2.3",
        "/files/version.1.2.3.html",
        "/p/2025-01-03",
        "/files/2025-01-03-report.html",
        "/api/XMLHTTPREQUESTAPI",
        "/api/XMLHTTPREQUEST",
        "/api/XML-HTTP-REQUEST-API",
        # Disclosed literal-retention envelope: bearing share at or
        # above a third survives by design (KNOWN_LIMITATIONS).
        "/p/REPORT-ANNUAL-QZX-KMW-JVB-NDF-GTY-XKQW",
        "/p/QZX-2024-KMW-2025-JVB-NDF",
        "/p/HTML-HTTP-QZX-KMW-JVB",
        "/p/QZA.KMW.JVB.NDF.2024.2025.GTYA",
    ],
    ids=[
        "slugs", "slug-query", "chapter-years", "rfc-sections",
        "dotted-acronym-file", "locale-file", "chapter-numbers",
        "word-year-file", "section-year-file", "version", "version-file",
        "date", "date-file", "acronym-concat", "acronym-concat-no-api",
        "acronym-slug", "two-words-envelope", "two-years-envelope",
        "two-tech-envelope", "dotted-two-years-envelope",
    ],
)
def test_benign_stacks_keep_original_spelling(suffix):
    exported, _, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize(
    "segment,bears",
    [
        # Serial groups and non-year digit segments do not bear.
        ("AB12", False),
        ("CD34", False),
        ("QZ99", False),
        ("ab12", False),
        ("QZ9", False),
        ("1234", False),
        ("5678", False),
        ("9999", False),
        ("99", False),
        ("15", False),
        ("100", False),
        ("1899", False),
        ("2100", False),
        ("AB1234", False),
        ("v2", False),
        # True years bear.
        ("2024", True),
        ("1900", True),
        ("2099", True),
        # Word-plus-year and wordlike runs bear.
        ("report2024", True),
        ("section2025", True),
        ("REPORT2024", True),
        # Technology letter parts bear with digit runs up to four.
        ("api2024", True),
        ("xml2024", True),
        ("api20245", False),
        # Lowercase identifier shapes bear (rfc9110, sha256, x86).
        ("rfc9110", True),
        ("sha256", True),
        ("x86", True),
        ("h264", True),
    ],
)
def test_segment_bearing_narrowed(segment, bears):
    assert _segment_bears(segment) is bears


@pytest.mark.parametrize(
    "run,wordlike",
    [
        ("XMLHTTPREQUESTAPI", True),
        ("XMLHTTPREQUEST", True),
        ("XMLQZAKMHTTPEJVBNAPIQZAKM", False),
        ("XMLQZAKMHTTPEJVBN", False),
    ],
)
def test_acronym_stack_tech_coverage(run, wordlike):
    assert _letter_run_is_wordlike(run) is wordlike


def test_serial_stack_masking_does_not_change_verdict():
    _, _, benign = _exported_url(f"{HOST}/returns-2024/annual-report-2024")
    _, _, stacked = _exported_url(f"{HOST}/reset/AB12-CD34-EF56-GH78")
    assert stacked["verdict"] == benign["verdict"]
    assert stacked["cumulative"] == benign["cumulative"]
    assert stacked["reconciliation"] == benign["reconciliation"]
```


## `tests/integration/test_io.py` (lines 1–51)
```
"""Exercise the file import, audit, and export entry points on synthetic data."""

import csv
import json
import re
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from basismatch.audit import audit_bundle, normalize_pair
from basismatch.models import parse_contract_json, parse_returns_csv
from basismatch.io import (
    build_report,
    input_sha256,
    load_bundle,
    report_to_json,
    returns_to_csv_text,
    run_audit,
)
from basismatch.validation import UnknownMetadataError

REPO = Path(__file__).resolve().parents[2]
TOLERANCE = Decimal("1e-10")
NORMALIZED_FIELDS = (
    "strategy_return", "benchmark_return", "strategy_cumulative",
    "benchmark_cumulative", "active_spread",
)
_R04_URL = "https://example.org/home/guide"
_R04_PATHS = [
    pytest.param("source:/home/SECRET/x.csv", id="source-prefix"),
    pytest.param("/home/Private Data/End SECRET", id="posix-extensionless"),
    pytest.param("/home/Private (SECRET)/data.csv", id="posix-directory"),
    pytest.param(r"C:\Private Data (Q1)\End SECRET", id="drive"),
    pytest.param(r"\\server\Private Share\(SECRET) final.csv", id="unc-directory"),
    pytest.param("~/Private (Q1)/End SECRET", id="home"),
    pytest.param('"/home/Private (Q1)/End SECRET"', id="quoted"),
    pytest.param("/home/Private Data/Report.v2 (SECRET)", id="posix-suffix"),
    pytest.param("~/O'Brien (SECRET)/data.csv", id="apostrophe"),
    pytest.param(r"\\server\Private Share\Report.v2 SECRET", id="unc-suffix"),
    pytest.param(r"C:SECRET\data.csv", id="drive-relative-backslash"),
    pytest.param("c:Users/Sam/SECRET.csv", id="drive-relative-slash"),
    pytest.param("~sam/SECRET/data.csv", id="named-home"),
    pytest.param("../SECRET/data.csv", id="parent-relative"),
    pytest.param("../../SECRET", id="multi-parent-relative"),
    pytest.param("./SECRET/data.csv", id="current-directory-relative"),
    pytest.param(r"\home\SECRET\data.csv", id="backslash-absolute"),
    pytest.param(r"C:/Users\SECRET", id="mixed-separators"),
```
