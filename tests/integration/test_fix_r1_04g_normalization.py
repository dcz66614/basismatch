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
