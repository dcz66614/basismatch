# Review Pack 11

## `tests/integration/test_fix_r1_04_url_credentials.py`
```
"""FIX-R1-04: credential-named URL parameters must not reach the report.

GPT final review R1 (P2) showed that a methodology_url such as
``https://example.test/method?access_token=<value>&file=/home/sam/secret.csv``
had its path-like query value masked while the access_token value was
exported verbatim. These tests pin the credential-parameter redaction
that closes that leak. All token values here are fake placeholders.
"""

import json
from pathlib import Path

import pytest

from basismatch.io import build_report, load_bundle, report_to_json, run_audit

REPO = Path(__file__).resolve().parents[2]
FAKE = "Zx9Qw8Er7Ty6Ui5"
MARKER = "[redacted-path]"


def _read_preset(preset: str) -> tuple[str, str]:
    directory = REPO / "examples" / preset
    return (
        (directory / "returns.csv").read_text(encoding="utf-8"),
        (directory / "contract.json").read_text(encoding="utf-8"),
    )


def _exported_url(url: str) -> tuple[str, str]:
    """Run BM-F with the URL as strategy methodology_url; return (field, report JSON)."""
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["methodology_url"] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"]["methodology_url"], report_to_json(report)


def test_gpt_reproduction_url_redacts_token_and_path_keeps_page():
    url = (
        "https://example.test/method"
        f"?access_token={FAKE}&file=/home/sam/secret.csv&page=2"
    )
    exported, rendered = _exported_url(url)

    assert FAKE not in rendered
    assert "/home/sam" not in rendered
    assert MARKER in rendered
    assert "page=2" in rendered
    assert exported == (
        "https://example.test/method"
        f"?access_token={MARKER}&file={MARKER}&page=2"
    )


CREDENTIAL_NAMES = [
    "token", "access_token", "refresh_token", "id_token", "api_key",
    "apikey", "x-api-key", "password", "passwd", "pwd", "secret",
    "client_secret", "signature", "sig", "authorization", "auth",
    "session", "sessionid", "cookie", "private_key", "credential",
    "credentials",
    # Delimited-segment and spelling variants of the patterns above.
    "user_access_token", "api-key", "authToken", "Access_Token",
    "API-KEY", "access%5Ftoken", "session_id", "clientSecret",
    "privateKey", "aws_signature", "accesstoken", "refreshToken",
]


@pytest.mark.parametrize("name", CREDENTIAL_NAMES)
def test_credential_parameter_values_are_redacted(name):
    exported, rendered = _exported_url(
        f"https://example.test/method?{name}={FAKE}&page=2"
    )

    assert FAKE not in rendered
    assert exported == f"https://example.test/method?{name}={MARKER}&page=2"


# FIX-R1-04c default-deny: only public allowlist names keep values.
# Ordinary names outside the allowlist (author, monkey, signal, ...)
# redact whatever their value shape; substring collisions such as
# signal and authenticator redact in the privacy-safe direction.
PUBLIC_PARAMS = [("page", "2"), ("q", "paris"), ("lang", "en")]
ORDINARY_NAMES = [
    "author", "monkey", "keyboard",
    "secretary", "signal", "authenticator", "tokenizer",
]


@pytest.mark.parametrize(("name", "value"), PUBLIC_PARAMS)
def test_public_parameter_values_are_kept(name, value):
    exported, _ = _exported_url(
        f"https://example.test/method?{name}={value}&page=2"
    )

    assert exported == f"https://example.test/method?{name}={value}&page=2"


@pytest.mark.parametrize("name", ORDINARY_NAMES)
def test_ordinary_parameter_values_are_default_denied(name):
    exported, _ = _exported_url(
        f"https://example.test/method?{name}=visible_value&page=2"
    )

    assert exported == f"https://example.test/method?{name}={MARKER}&page=2"


def test_ordinary_public_parameters_stay_intact():
    # FIX-R1-04c default-deny: file is not a public allowlist name, so
    # its value masks while page and lang stay byte-identical.
    url = "https://example.test/method?page=2&lang=en&file=relative/path"
    exported, _ = _exported_url(url)

    assert exported == "https://example.test/method?page=2&lang=en&file=[redacted-path]"


def test_semicolon_separated_credential_parameter_is_redacted():
    exported, rendered = _exported_url(
        f"https://example.test/method?page=2;access_token={FAKE}"
    )

    assert FAKE not in rendered
    assert exported == f"https://example.test/method?page=2;access_token={MARKER}"


def test_encoded_equals_credential_parameter_is_redacted():
    exported, rendered = _exported_url(
        f"https://example.test/method?access_token%3D{FAKE}&page=2"
    )

    assert FAKE not in rendered
    assert "page=2" in exported


@pytest.mark.parametrize(
    "fragment",
    [
        f"access_token={FAKE}&page=2",
        f"callback?access_token={FAKE}&page=2",
    ],
)
def test_fragment_query_credentials_are_redacted(fragment):
    exported, rendered = _exported_url(f"https://example.test/method#{fragment}")

    assert FAKE not in rendered
    assert "page=2" in exported


def test_plain_fragment_anchor_is_kept():
    url = "https://example.test/method#section"
    exported, _ = _exported_url(url)

    assert exported == url


def test_nested_url_credential_parameter_is_redacted():
    exported, rendered = _exported_url(
        f"https://example.test/x?next=https://example.org/cb?access_token={FAKE}"
    )

    assert FAKE not in rendered
    # FIX-R1-04c default-deny: next is not public, so the whole nested
    # value masks rather than only the inner credential parameter.
    assert exported == f"https://example.test/x?next={MARKER}"


def test_credential_value_that_is_a_url_is_redacted_whole():
    exported, rendered = _exported_url(
        "https://example.test/x?token=https://example.org/guide&page=2"
    )

    assert "example.org/guide" not in exported
    assert exported == f"https://example.test/x?token={MARKER}&page=2"


def test_end_to_end_bundle_report_text_is_free_of_fake_token():
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["methodology_url"] = (
        f"https://example.test/method?api_key={FAKE}"
    )
    _, report, _ = run_audit(returns, json.dumps(contract))

    assert FAKE not in report_to_json(report)


def test_fragment_params_before_question_mark_are_redacted():
    exported, rendered = _exported_url(
        f"https://example.test/method#access_token={FAKE}?page=2"
    )

    assert FAKE not in rendered
    assert "page=2" in exported


def test_fragment_encoded_equals_credential_is_redacted():
    exported, rendered = _exported_url(
        f"https://example.test/method#access_token%3D{FAKE}"
    )

    assert FAKE not in rendered
    assert MARKER in exported


@pytest.mark.parametrize(
    "url",
    [
        f"https://example.test/method?a=1?access_token={FAKE}",
        f"https://example.test/method?a=1%3Faccess_token%3D{FAKE}",
        f"https://example.test/method?q=token%3D{FAKE}",
    ],
)
def test_credential_assignment_smuggled_in_value_is_redacted(url):
    _, rendered = _exported_url(url)

    assert FAKE not in rendered


def test_encoded_nested_url_credential_parameter_is_redacted():
    _, rendered = _exported_url(
        "https://example.test/x?next=https%3A%2F%2Fexample.org%2Fcb"
        f"%3Faccess_token%3D{FAKE}"
    )

    assert FAKE not in rendered


# FIX-R1-04e: structural recognition, whitespace spans, shared decode
# budget, and the export backstop. Recognition is structural (generic
# scheme syntax, ?/# assignment structure, ; matrix structure), never
# a scheme list, and methodology_url validates as one reference in
# full. The backstop masks credential assignments in the sanitized
# output even when they arrive outside recognized URL structure.
FAKE123 = "Zx9Qw8Er7Ty6Ui5"


def _exported_field(value: str, field: str) -> tuple[str, str]:
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"][field] = value
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


@pytest.mark.parametrize(
    "shape",
    [
        f"magnet:?xt=urn:btih:ABC123&token={FAKE123}",
        f"example.test?token={FAKE123}",
        f"example.test#token={FAKE123}",
        f"example.test/guide?token={FAKE123}",
        f"?token={FAKE123}",
        f"#token={FAKE123}",
        f"x?token={FAKE123}",
        f"report;ticket={FAKE123}",
        f"?preview&ticket%3D{FAKE123}",
        f"http:example.test?token={FAKE123}",
        f"sms:+15550100?&body=token={FAKE123}",
        f"javascript:token={FAKE123}",
        f"data:,token={FAKE123}",
        f"vbscript:token={FAKE123}",
        f"tel:token={FAKE123}",
        f"urn:example:token={FAKE123}",
        f"ab:token={FAKE123}",
        f"//example.test/x?token={FAKE123}",
        f"example.test?license_grant={FAKE123}",
    ],
)
@pytest.mark.parametrize("field", ["methodology_url", "label", "source_name"])
def test_04e_structural_recognition_masks_parameter_structure(shape, field):
    _, rendered = _exported_field(shape, field)

    assert FAKE123 not in rendered


def test_04e_recognition_preserves_public_parameters_in_relative_references():
    exported, _ = _exported_field(
        f"example.test/guide?page=2&token={FAKE123}", "methodology_url"
    )

    assert exported == f"example.test/guide?page=2&token={MARKER}"


@pytest.mark.parametrize(
    "shape",
    [
        f"https://example.test/x?tok\ten={FAKE123}",
        f"https://example.test/x?token=\n{FAKE123}",
        f"https://example.test/x?token= {FAKE123}",
        f"https://example.test/x?token ={FAKE123}",
        f"https://example.test/x?token=\u00a0{FAKE123}",
        f"https://example.test/x?tok en={FAKE123}",
        f"example.test?tok\ten={FAKE123}",
    ],
)
@pytest.mark.parametrize("field", ["methodology_url", "label"])
def test_04e_whitespace_split_urls_still_mask(shape, field):
    _, rendered = _exported_field(shape, field)

    assert FAKE123 not in rendered


def test_04e_encoded_peer_promotion_matches_literal_spelling():
    # A decoded & promotes to a peer boundary only at the first view
    # exposing the assignment; deeper peers are inner structure and
    # mask exactly like the literal spelling.
    encoded, _ = _exported_url(
        f"https://example.test/x?q%3Dtag%2526ref%253D{FAKE123}"
    )
    literal, _ = _exported_url(
        f"https://example.test/x?q=tag%26ref%3D{FAKE123}"
    )
    same_view, _ = _exported_url("https://example.test/x?q%3Dtag%26page%3D2")

    assert encoded == f"https://example.test/x?q={MARKER}"
    assert literal == f"https://example.test/x?q={MARKER}"
    assert same_view == "https://example.test/x?q%3Dtag%26page%3D2"


def test_04e_shared_decode_budget_fails_closed():
    # Scalar "AB" spelled %41B: three total decode rounds keep, four
    # mask, in both literal and encoded-assignment spellings.
    kept_encoded, _ = _exported_url("https://example.test/x?q%3D%252541B")
    masked_encoded, _ = _exported_url("https://example.test/x?q%3D%25252541B")
    kept_literal, _ = _exported_url("https://example.test/x?q=%252541B")
    masked_literal, _ = _exported_url("https://example.test/x?q=%25252541B")

    assert kept_encoded == "https://example.test/x?q%3D%252541B"
    assert masked_encoded == f"https://example.test/x?q={MARKER}"
    assert kept_literal == "https://example.test/x?q=%252541B"
    assert masked_literal == f"https://example.test/x?q={MARKER}"


@pytest.mark.parametrize(
    "shape",
    [
        f"tok\u00a0en={FAKE123}",
        f"token = {FAKE123}",
        f"token: {FAKE123}",
        f"Bearer {FAKE123}",
        f'{{"a": {{"token": "{FAKE123}"}}}}',
        f"token%3D{FAKE123}",
        f"tok%65n = {FAKE123}",
    ],
)
def test_04e_backstop_masks_assignments_outside_url_structure(shape):
    # Assignments smuggled past the recognizer (NBSP-split names,
    # prose colon/bearer/JSON forms, encoded names) still mask at
    # the export boundary.
    _, rendered = _exported_field(shape, "label")

    assert FAKE123 not in rendered


def test_04e_backstop_preserves_non_credential_prose_and_residuals():
    score, _ = _exported_field("score = 3", "label")
    bearer_prose, _ = _exported_field("bearer bond fund", "label")
    path, _ = _exported_url(f"https://example.test/reset/{FAKE123}")
    scalar, _ = _exported_url(f"https://example.test/x?q={FAKE123}")

    assert score == "score = 3"
    assert bearer_prose == "bearer bond fund"
    # FIX-R2-02 masks both the credential-shaped path segment and q value.
    assert path == f"https://example.test/reset/{MARKER}"
    assert scalar == f"https://example.test/x?q={MARKER}"


def test_04e_backstop_masks_token_count_prose():
    # "token count" contains the token substring, so the backstop
    # masks the assignment; documented over-redaction.
    exported, _ = _exported_field("token count = 3", "label")

    assert exported == MARKER


def test_04e_url_field_rejects_dangerous_schemes_whole():
    for shape in (f"javascript:token={FAKE123}", "data:;base64,dG9rZW49FAKE"):
        exported, rendered = _exported_field(shape, "methodology_url")
        assert exported == MARKER
        assert FAKE123 not in rendered


def test_04e_encoded_userinfo_is_masked():
    exported, _ = _exported_url(
        "https://user%3AFAKEPASS_123%40example.test/?page=2"
    )

    assert exported == "https://redacted@example.test/?page=2"


# FIX-R1-04f: the export backstop is a fail-closed tolerant assignment
# scanner with coarse masking. The 04e confirmation showed ordinary
# assignment spellings leaking through the backstop parser:
# hyphenated names (X-Api-Key), space-split structured URL values,
# single-quoted mappings, bracket notation, unterminated quotes,
# angle/arrow values, beyond-budget encodings, and wrapped bearer
# values. The scanner now detects assignments in raw,
# whitespace-stripped, decoded and residual-detection views and
# masks the whole containing segment, so masking precision never
# decides whether a value survives.
from basismatch.io import _backstop_dirty, _export_backstop  # noqa: E402


@pytest.mark.parametrize(
    "shape",
    [
        # H: hyphenated and dotted credential names in prose.
        f"access-token={FAKE123}",
        f"api-key={FAKE123}",
        f"X-Api-Key: {FAKE123}",
        f"refresh-token={FAKE123}",
        f"client-secret: {FAKE123}",
        f"see access-token={FAKE123} end",
        f"access-token = {FAKE123}",
        f"api.token={FAKE123}",
        # Q: single-quoted and mixed-quote mappings.
        f"{{'token': '{FAKE123}'}}",
        f'{{"token": \'{FAKE123}\'}}',
        f"{{'token': \"{FAKE123}\"}}",
        f"'token': '{FAKE123}'",
        f"{{'a': 1, 'token': '{FAKE123}'}}",
        f"{{'a': {{'token': '{FAKE123}'}}}}",
        # K: bracket-notation field paths in prose.
        f"user[token]={FAKE123}",
        f"token[0]={FAKE123}",
        f"a[token]={FAKE123}",
        f"token[0] = {FAKE123}",
        f"form[user][token]={FAKE123}",
        # U: unterminated quotes fail closed.
        f'token="{FAKE123}',
        f"token='{FAKE123}",
        f'token="{FAKE123} more text',
        f'{{"token": "{FAKE123}}}',
        # A: angle-bracket and arrow values.
        f"token=<{FAKE123}>",
        f"token=>{FAKE123}",
        f'"token" => "{FAKE123}"',
        f'token=> "{FAKE123}"',
        f"token => {FAKE123}",
        f"token-> {FAKE123}",
        f"token:={FAKE123}",
        # E: encodings beyond the shared three-round budget.
        f"token%2525253D{FAKE123}",
        f"%25252574oken={FAKE123}",
        f"tok%25252565n={FAKE123}",
        f"see token%2525253D{FAKE123} end",
        # T: wrapped bearer values.
        f'Bearer "{FAKE123}"',
        f"Bearer '{FAKE123}'",
        f'Authorization: Bearer "{FAKE123}"',
        f"Bearer ({FAKE123})",
        f"Bearer <{FAKE123}>",
        "Bearer FAKE$TOKEN_VALUE_12345",
        # Literal '=' with a credential-bearing left-hand side.
        f"x%token={FAKE123}",
        f"token$={FAKE123}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04f_backstop_scanner_masks_tolerant_assignment_spellings(shape, field):
    _, rendered = _exported_field(shape, field)

    assert FAKE123 not in rendered
    assert "VALUE_123" not in rendered


@pytest.mark.parametrize(
    "shape",
    [
        # J: space-split structured values inside URL parameters.
        f"https://example.test/x?q=token: {FAKE123}",
        f'https://example.test/x?q={{"token": "{FAKE123}"}}',
        f"https://example.test/x?q={{'token': '{FAKE123}'}}",
        f'https://example.test/x?q={{"license_grant": "{FAKE123}"}}',
        f'https://example.test/x?q={{"token": "{FAKE123}",}}',
        f"https://example.test/x?q={{token: '{FAKE123}'}}",
        f"https://example.test/x?q=Bearer {FAKE123}",
        f"https://example.test/x?q=token%3A%20{FAKE123}",
    ],
)
@pytest.mark.parametrize("field", ["methodology_url", "label"])
def test_04f_space_split_url_values_mask_whole(shape, field):
    _, rendered = _exported_field(shape, field)

    assert FAKE123 not in rendered
    assert "VALUE_123" not in rendered


def test_04f_backstop_preserves_ordinary_prose_and_public_members():
    # Ordinary hyphenated prose carries no assignment structure;
    # public JSON members keep values passing the strict gate.
    for shape in (
        "well-known result",
        "state-of-the-art method",
        "time 10:30",
        "Method: geometric linking",
        '{"page": 2}',
        '{"lang": "en"}',
        "count: 3",
        "q: paris",
    ):
        exported, _ = _exported_field(shape, "label")
        assert exported == shape

    # A public member whose value fails the strict gate masks.
    exported, _ = _exported_field("from:C:value", "label")
    assert exported == MARKER
    exported, rendered = _exported_field(f'{{"page": "{FAKE123}"}}', "label")
    assert FAKE123 not in rendered
    assert exported != f'{{"page": "{FAKE123}"}}'


def test_04f_exported_text_is_backstop_clean_on_every_view():
    # Self-check: after the backstop, no view of the exported text
    # (raw, whitespace-stripped, decoded, residual-detection) may
    # still yield a credential-assignment mask.
    shapes = [
        f"X-Api-Key: {FAKE123}",
        f"{{'token': '{FAKE123}'}}",
        f"user[token]={FAKE123}",
        f'token="{FAKE123}',
        f"token=<{FAKE123}>",
        f"token%2525253D{FAKE123}",
        f'Bearer "{FAKE123}"',
        f'https://example.test/x?q={{"token": "{FAKE123}"}}',
        "score = 3",
        "https://example.test/method?page=2&lang=en",
    ]
    for shape in shapes:
        cleaned = _export_backstop(shape)
        assert FAKE123 not in cleaned
        assert not _backstop_dirty(cleaned)


def test_04f_warnings_and_failure_echo_mask_backstop_spellings():
    returns, text = _read_preset("BM-F")
    result, _, _ = run_audit(returns, text)
    result.warnings = [f"warn X-Api-Key: {FAKE123}"]
    warning_report = build_report(load_bundle(returns, text), result, None)
    assert FAKE123 not in report_to_json(warning_report)

    contract = json.loads(text)
    contract["series"]["strategy"]["label"] = f"user[token]={FAKE123}"
    del contract["target"]["compounding"]
    _, failure_report, _ = run_audit(returns, json.dumps(contract))
    assert failure_report["verdict"] == "INVALID"
    assert FAKE123 not in report_to_json(failure_report)


def test_warnings_and_failure_echo_redact_url_credentials():
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    url = f"https://example.test/method?access_token={FAKE}&page=2"
    contract["series"]["strategy"]["methodology_url"] = url
    raw = json.dumps(contract)

    result, _, _ = run_audit(returns, raw)
    result.warnings = [f"See {url}"]
    warning_report = build_report(load_bundle(returns, raw), result, None)
    assert warning_report["warnings"] == [
        f"See https://example.test/method?access_token={MARKER}&page=2"
    ]

    del contract["target"]["compounding"]
    _, failure_report, _ = run_audit(returns, json.dumps(contract))
    assert failure_report["verdict"] == "INVALID"
    assert FAKE not in report_to_json(failure_report)
    assert (
        failure_report["contracts"]["strategy"]["methodology_url"]
        == f"https://example.test/method?access_token={MARKER}&page=2"
    )
```


## `tests/integration/test_fix_r1_04g_normalization.py`
```
"""FIX-R1-04g: unified normalization scan at the export boundary.

The 04f re-confirmation (commit 4a65cab) closed the original GPT P2
URL scope but showed the backstop claim failing on shape families
W (wrapped names), V (delimiter-start values), E (HTML entities),
I (invisible format characters), B (bare auth schemes), Q
(qualified names), R (residual decode budget) and the Authorization
Digest record, plus tab/newline/semicolon/comma separators,
backticks, markdown emphasis and zero-width splits. 04g replaces
shape enumeration with one normalized detection view (decode until
stable with a stability postcondition, format/presentation
characters stripped to boundaries) and a fail-closed credential-cue
scan: uncertainty after a credential cue masks, never keeps. All
token values here are fake placeholders.
"""

import json
from pathlib import Path

import pytest

from basismatch.io import build_report, load_bundle, report_to_json, run_audit

REPO = Path(__file__).resolve().parents[2]
FAKE = "Zx9Qw8Er7Ty6Ui5"
B64 = "dXNlcjpwYXNzMTIz"
MARKER = "[redacted-path]"


def _read_preset(preset: str) -> tuple[str, str]:
    directory = REPO / "examples" / preset
    return (
        (directory / "returns.csv").read_text(encoding="utf-8"),
        (directory / "contract.json").read_text(encoding="utf-8"),
    )


def _exported_field(value: str, field: str) -> tuple[str, str]:
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"][field] = value
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


def _assert_masked(shape: str, field: str = "label") -> None:
    _, rendered = _exported_field(shape, field)
    assert FAKE not in rendered
    assert "Qw8Er7" not in rendered
    assert B64 not in rendered


# --- Original 04g matrix: separators, markdown, zero-width ---------

@pytest.mark.parametrize(
    "shape",
    [
        f"access_token\t=\t{FAKE}",
        f"access_token\t{FAKE}",
        f"token\t{FAKE}",
        f"token\n=\n{FAKE}",
        f"token:\n{FAKE}",
        f"token\n{FAKE}",
        f"a=1;access_token={FAKE}",
        f"a=1,access_token={FAKE}",
        f"token;{FAKE}",
        f"token,{FAKE}",
        f"token; {FAKE}",
        f"token, {FAKE}",
        f"`access_token={FAKE}`",
        f"`access_token` = {FAKE}",
        f"**access_token**={FAKE}",
        f"*token*={FAKE}",
        f"__api_key__={FAKE}",
        f"ac**cess_token**={FAKE}",
        f"access\u200b_token={FAKE}",
        f"access_token={FAKE[:3]}\ufeff{FAKE[3:]}",
        f"access_token\u200d={FAKE}",
        f"tok\u200den={FAKE}",
        f"token\u200b{FAKE}",
        f"**token** {FAKE}",
        f"`token` {FAKE}",
        f"token {FAKE}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_separator_markdown_zerowidth_shapes_mask(shape, field):
    _assert_masked(shape, field)


# --- Family W: wrapped credential names ----------------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"`token`={FAKE}",
        f"`token`: {FAKE}",
        f"see `token`={FAKE} end",
        f"`api_key`={FAKE}",
        f"**token**={FAKE}",
        f"**api_key**={FAKE}",
        f"\u201ctoken\u201d={FAKE}",
        f"\u2018token\u2019={FAKE}",
        f"(token)={FAKE}",
        f"((token))={FAKE}",
        f"<token>={FAKE}",
        f"<token>: {FAKE}",
        f'["token"]={FAKE}',
        f"['token']={FAKE}",
        f"{{token}}={FAKE}",
        f"**_token_**={FAKE}",
        f"`access_token`=`{FAKE}`",
        f"**access_token**=**{FAKE}**",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_w_wrapped_names_mask(shape, field):
    _assert_masked(shape, field)


# --- Family V: delimiter-start values fail closed ------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"token=&{FAKE}",
        f"token=,{FAKE}",
        f"token=;{FAKE}",
        f"token=}}{FAKE}",
        f"token=]{FAKE}",
        f"token: &{FAKE}",
        f"token: ,{FAKE}",
        f"token: ;{FAKE}",
        f"token=, {FAKE}",
        f"token=; {FAKE}",
        f"token: &a {FAKE}",
        f"token=&{FAKE}&page=2",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_v_delimiter_start_values_mask(shape, field):
    _assert_masked(shape, field)


def test_04g_v_proven_empty_boundary_is_kept():
    # A delimiter followed by a proven public assignment boundary
    # proves the credential value empty; nothing leaks either way.
    exported, rendered = _exported_field("token=&page=2", "label")
    assert FAKE not in rendered
    assert exported == "token=&page=2"


# --- Family E: HTML entities ---------------------------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"token&equals;{FAKE}",
        f"token&colon;{FAKE}",
        f"&quot;token&quot;:{FAKE}",
        f"&apos;token&apos;:{FAKE}",
        f"token&Tab;{FAKE}",
        f"token&NewLine;{FAKE}",
        f"token&#61;{FAKE}",
        f"&#116;oken={FAKE}",
        f"token&#x3D;{FAKE}",
        f"&quot;token&quot;=&quot;{FAKE}&quot;",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_e_html_entities_mask(shape, field):
    _assert_masked(shape, field)


# --- Family I: invisible format characters --------------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"token\u200f={FAKE}",
        f"token\u200e={FAKE}",
        f"token\u2066={FAKE}",
        f"token\u2060={FAKE}",
        f"tok\u2060en={FAKE}",
        f"tok\u00aden={FAKE}",
        f"token\ufe0f={FAKE}",
        f"token\u180e={FAKE}",
        f"token\u034f={FAKE}",
        f"tok\u034fen={FAKE}",
        f"toke\u0301n={FAKE}",
        f"token\u0301={FAKE}",
        f"Bearer\u200f{FAKE}",
        f"Bearer\u2060{FAKE}",
        f"Bearer\u00ad{FAKE}",
        f"token\U000e0100={FAKE}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_i_invisible_format_chars_mask(shape, field):
    _assert_masked(shape, field)


# --- Family B: bare auth schemes ------------------------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"Basic {FAKE}",
        f"basic {FAKE}",
        f"Basic {B64}",
        f"Basic: {FAKE}",
        f'Basic "{FAKE}"',
        f"Basic [{FAKE}]",
        f"Digest {FAKE}",
        f"Digest response={FAKE}",
        f"Negotiate {FAKE}",
        f"NTLM {FAKE}",
        f"Token {FAKE}",
        f"ApiKey {FAKE}",
        f"Bearer {FAKE}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_b_bare_auth_schemes_mask(shape, field):
    _assert_masked(shape, field)


# --- Family Q: qualified credential names ---------------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"token (prod) = {FAKE}",
        f"token (prod): {FAKE}",
        f"token (prod api) = {FAKE}",
        f"the token (prod) = {FAKE}",
        f"token {{prod}} = {FAKE}",
        f"token <prod> = {FAKE}",
        f"token, prod = {FAKE}",
        f"token, prod: {FAKE}",
        f"token [prod] = {FAKE}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_q_qualified_names_mask(shape, field):
    _assert_masked(shape, field)


# --- Family R: residual decode budget -------------------------------

def _enc_sep(rounds: int) -> str:
    text = "="
    for _ in range(rounds):
        text = text.replace("%", "%25").replace("=", "%3D")
    return text


@pytest.mark.parametrize("rounds", [10, 11, 12, 15, 25])
def test_04g_r_deep_encoded_separator_masks(rounds):
    _assert_masked(f"token{_enc_sep(rounds)}{FAKE}")


def test_04g_r_unstable_decode_fails_closed():
    # Encoding deeper than any reasonable round cap must mask the
    # whole field rather than exiting on iteration count.
    _assert_masked(f"token{_enc_sep(120)}{FAKE}")


# --- Authorization Digest record -------------------------------------

@pytest.mark.parametrize("field", ["label", "source_name", "methodology_url"])
def test_04g_digest_record_response_masks(field):
    shape = f'Authorization: Digest username="u", response="{FAKE}"'
    _assert_masked(shape, field)


def test_04g_digest_record_in_warnings_and_failure_echo():
    returns, text = _read_preset("BM-F")
    shape = f'Authorization: Digest username="u", response="{FAKE}"'
    result, _, _ = run_audit(returns, text)
    result.warnings = [f"warn {shape}"]
    warning_report = build_report(load_bundle(returns, text), result, None)
    assert FAKE not in report_to_json(warning_report)

    contract = json.loads(text)
    contract["series"]["strategy"]["label"] = shape
    del contract["target"]["compounding"]
    _, failure_report, _ = run_audit(returns, json.dumps(contract))
    assert failure_report["verdict"] == "INVALID"
    assert FAKE not in report_to_json(failure_report)


# --- Across surfaces: warnings and failure echo ----------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"**token**={FAKE}",
        f"`token`={FAKE}",
        f"token=,{FAKE}",
        f"token&equals;{FAKE}",
        f"token\u200f={FAKE}",
        f"Basic {B64}",
        f"token (prod) = {FAKE}",
        f"access_token\t{FAKE}",
    ],
)
def test_04g_warnings_and_failure_echo_mask(shape):
    returns, text = _read_preset("BM-F")
    result, _, _ = run_audit(returns, text)
    result.warnings = [f"warn {shape}"]
    warning_report = build_report(load_bundle(returns, text), result, None)
    assert FAKE not in report_to_json(warning_report)
    assert B64 not in report_to_json(warning_report)

    contract = json.loads(text)
    contract["series"]["strategy"]["label"] = shape
    del contract["target"]["compounding"]
    _, failure_report, _ = run_audit(returns, json.dumps(contract))
    assert failure_report["verdict"] == "INVALID"
    assert FAKE not in report_to_json(failure_report)
    assert B64 not in report_to_json(failure_report)


# --- Encodings split by presentation characters ----------------------

@pytest.mark.parametrize(
    "shape",
    [
        f"token&equa\u200bls;{FAKE}",
        f"token&equa ls;{FAKE}",
        f"token&equa**ls;{FAKE}",
        f"token%3\u200bD{FAKE}",
        f"tok/**/en={FAKE}",
        f"tok\x01en={FAKE}",
        f"token - {FAKE}",
        f"token= - {FAKE}",
        f"token={FAKE}",
        f"ｔｏｋｅｎ={FAKE}",
        f"𝐭𝐨𝐤𝐞𝐧={FAKE}",
        f"token％3D{FAKE}",
        f'Authorization: Digest username="u"; response="{FAKE}"',
        f'Authorization: Digest username="u",\n response="{FAKE}"',
        f'[["token","{FAKE}"]]',
        f"token|{FAKE}",
        f"token~{FAKE}",
        f"token@{FAKE}",
        f"={FAKE}",
        f"{FAKE}",
        f"[token](x)={FAKE}",
        f"token→{FAKE}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_split_encodings_and_bare_operands_mask(shape, field):
    _assert_masked(shape, field)


@pytest.mark.parametrize(
    "shape",
    [
        f"Bas\u200bic {B64}",
        f"Ba**sic** {B64}",
        f"Bas&#105;c {B64}",
        f"Basic (prod) {B64}",
        f"Bearer (prod) {FAKE}",
        f"token%E2%80%8B={FAKE}",
        f"token&#8203;={FAKE}",
        f"token%26%2361%3B{FAKE}",
        f"tok&Tab;en={FAKE}",
        f"token&#61{FAKE}",
        f"access\u00a0token={FAKE}",
        f"token = = {FAKE}",
        f"token=[redacted-path] {FAKE}",
        f"\\u0074oken={FAKE}",
        f'Authorization: Digest username="u", realm="r", nonce="n", '
        f'uri="/x", response="{FAKE}"',
        f"token={FAKE}&page=2&secret={FAKE}",
    ],
)
@pytest.mark.parametrize("field", ["label", "source_name"])
def test_04g_split_schemes_and_composed_encodings_mask(shape, field):
    _assert_masked(shape, field)


# --- Preservation: benign text stays byte-for-byte -------------------

KEEP_SHAPES = [
    "score = 3",
    "time 10:30",
    "bearer bond fund",
    "Method: geometric linking",
    "well-known",
    "state-of-the-art",
    '{"page": 2}',
    '{"lang": "en"}',
    "q: paris",
    "Ratio 3:1 linking",
    "version 1.2: notes",
    "a,b,c",
    "| page | 2 |",
    "q=paris",
    "page=2",
    '{"state": "xyz"}',
    "ratio 1/2",
    "see data:b",
    "don't: worry",
    "color=red",
    "10:30-11:45",
    "**Status**: OK",
    "my token is valid",
    "signal strength improved",
]


@pytest.mark.parametrize("shape", KEEP_SHAPES)
def test_04g_benign_text_is_preserved(shape):
    exported, _ = _exported_field(shape, "label")
    assert exported == shape


@pytest.mark.parametrize(
    "url",
    [
        "https://example.test/method?page=2&lang=en&q=paris&sort=desc",
        "https://example.test/method?page=2&per_page=50&lang=en"
        "&dataset=returns-2024&year=2024&state=xyz&hash=abc123"
        "&code_challenge=abc-DEF_123&client_id=app1&keyword=returns"
        "&utm_source=newsletter",
        "https://example.test/method?q=paris#section",
        "https://example.test/method?country_code=GB&currency_code=GBP"
        "&language_code=en",
    ],
)
def test_04g_benign_urls_are_preserved(url):
    exported, _ = _exported_field(url, "methodology_url")
    assert exported == url


# --- Documented residuals behave as documented ------------------------

def test_04g_url_residuals_narrowed_and_prose_residual_retained():
    path, _ = _exported_field(
        f"https://example.test/reset/{FAKE}", "methodology_url"
    )
    scalar, _ = _exported_field(
        f"https://example.test/x?q={FAKE}", "methodology_url"
    )
    prose_residual, _ = _exported_field(f"license_grant={FAKE}", "label")

    # FIX-R2-02 masks credential-shaped path segments and q values.
    assert path == f"https://example.test/reset/{MARKER}"
    assert scalar == f"https://example.test/x?q={MARKER}"
    assert prose_residual == f"license_grant={FAKE}"


# --- Self-check: exported text is clean on the normalized view -------

def test_04g_exported_text_is_clean_on_normalized_view():
    from basismatch.io import _backstop_dirty, _export_backstop

    shapes = [
        f"`token`={FAKE}",
        f"**token**={FAKE}",
        f"token=,{FAKE}",
        f"token: &a {FAKE}",
        f"token&equals;{FAKE}",
        f"token\u200f={FAKE}",
        f"Basic {B64}",
        f"token (prod) = {FAKE}",
        f"token{_enc_sep(11)}{FAKE}",
        f'Authorization: Digest username="u", response="{FAKE}"',
        f"access_token\t{FAKE}",
        "score = 3",
        "**Status**: OK",
        "https://example.test/method?page=2&lang=en",
    ]
    for shape in shapes:
        cleaned = _export_backstop(shape)
        assert FAKE not in cleaned
        assert B64 not in cleaned
        assert not _backstop_dirty(cleaned)
```
