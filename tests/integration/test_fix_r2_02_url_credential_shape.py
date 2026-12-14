"""FIX-R2-02 report export coverage using synthetic token values only."""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from basismatch.io import report_to_json, run_audit

PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
HOST = "https://example.test"
MARKER = "[redacted-path]"
FAKE = "FAKE_TOKEN_VALUE_123"
MIXED_15 = "Zx9Qw8Er7Ty6Ui5"
MIXED_16 = MIXED_15 + "A"
HEX_NAME = "abcdef0123456789abcdef01"
NAME_HOST = "https://x.test"


def _exported_url(url: str, field: str = "methodology_url") -> tuple[str, str]:
    returns = (PRESET / "returns.csv").read_text(encoding="utf-8")
    contract = json.loads((PRESET / "contract.json").read_text(encoding="utf-8"))
    contract["series"]["strategy"][field] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report)


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(FAKE, id="review-placeholder"),
        pytest.param(MIXED_15, id="mixed-15"),
        pytest.param("Ab3Cd5Ef7Gh9Jk2", id="mixed-15-rearranged"),
        pytest.param("AbcDefGhi123456", id="mixed-15-three-uppercase"),
        pytest.param("ABCdefghi123456", id="mixed-15-uppercase-prefix"),
        pytest.param(MIXED_16, id="mixed-16"),
        pytest.param("A" + "b" * 18 + "1", id="mixed-20"),
        pytest.param("abcdef0123456789abcdef01", id="hex-24"),
        pytest.param("z" * 31 + "1", id="lower-digit-32"),
        pytest.param("Zx9Qw8-Er7Ty6Ui5", id="hyphenated"),
        pytest.param("Ab" * 12, id="alternating-case-24"),
        pytest.param("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.Abc123", id="dotted"),
        pytest.param("FAKE%5FTOKEN%5FVALUE%5F123", id="encoded"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_credential_shape_is_redacted(prefix, token):
    exported, rendered = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "template,token,expected,field",
    [
        pytest.param("example.test/reset/{}", FAKE, None, "methodology_url", id="scheme-less"),
        pytest.param(f"See {HOST}/reset/{{}} for methodology.", FAKE, None, "label", id="free-text-url"),
        pytest.param("See example.test/reset/{}", FAKE, None, "label", id="free-text-scheme-less"),
        pytest.param(f"See {HOST}/reset/{{}}.", FAKE, None, "label", id="free-text-final-period"),
        pytest.param(
            f"{HOST}/method;{{}}", "Ab" * 12, f"{HOST}/method;{MARKER}", "methodology_url", id="bare-matrix"
        ),
        pytest.param(
            f"{HOST}/method#{{}}", "Ab" * 12, f"{HOST}/method#{MARKER}", "methodology_url", id="case-fragment"
        ),
        pytest.param(
            f"{HOST}/method#{{}}", FAKE, f"{HOST}/method#{MARKER}", "methodology_url", id="fragment"
        ),
        pytest.param(
            f"{HOST}/method%3B{{}}", FAKE, f"{HOST}/{MARKER}", "methodology_url", id="encoded-matrix"
        ),
        pytest.param(
            f"{HOST}/reset/{{}}",
            "Ab1" * 5 + "%2F" + "Cd2" * 5,
            f"{HOST}/reset/{MARKER}",
            "methodology_url",
            id="encoded-token-slash",
        ),
        pytest.param("custom:guide/{}", MIXED_15, MARKER, "methodology_url", id="opaque-scheme-path"),
        pytest.param("custom:{}", "Ab" * 12, MARKER, "methodology_url", id="opaque-scheme-token"),
    ],
)
def test_credential_shape_in_reference_forms(template, token, expected, field):
    exported, rendered = _exported_url(template.format(token), field)
    assert MARKER in exported
    if expected is not None:
        assert exported == expected
    assert token not in rendered
    for part in unquote(token).split("/"):
        assert part not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/method?q=paris",
        "/v1/users/2025-01-03",
        "/returns-2024/annual-report-2025/NYSE_CLOSE",
        "/method?q=Summer2025Sale",
        "/method?q=correcthorsebatterystaple",
        "/reset/token1234",
        "/method?q=token1234",
        f"/method?hash={MIXED_15}&state={MIXED_15}",
        f"/method?code_challenge={'Zx9Qw8Er7Ty6Ui5-' * 2 + 'Ab1' * 3 + 'aB'}",
    ],
    ids=["paris", "date", "slugs", "season", "lowercase", "short-path", "short-query", "hash-state", "pkce-43"],
)
def test_public_values_and_path_segments_keep_original_spelling(suffix):
    exported, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize("separator", ["\n", "\t", "\r"], ids=["lf", "tab", "cr"])
def test_credential_shape_in_soft_whitespace_joined_path(separator):
    exported, rendered = _exported_url(f"password https://x.test/{separator}{MIXED_15}", "label")
    assert MARKER in exported
    assert MIXED_15 not in rendered


def test_unindented_newline_outside_reference_preserves_operand():
    label = f"password https://x.test/ correct\n{MIXED_15}"
    exported, _ = _exported_url(label, "label")
    assert exported == label


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("ABcdefghij12345", id="two-uppercase"),
        pytest.param("BasisMatch2025x", id="mixed-case-title"),
        pytest.param("Password2025xyz", id="one-uppercase"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_mixed_15_below_shape_threshold_keeps_original_spelling(prefix, token):
    value = prefix + token
    exported, _ = _exported_url(value)
    assert exported == value


@pytest.mark.parametrize(
    "suffix, expected",
    [
        pytest.param(f"/method?q={FAKE}.", f"/method?q={MARKER}", id="query-period"),
        pytest.param(f"/reset/{FAKE}.", f"/reset/{MARKER}", id="path-period"),
        pytest.param(f"/reset/{FAKE};lang=en", f"/reset/{MARKER};lang=en", id="path-matrix"),
    ],
)
def test_credential_shape_before_url_punctuation(suffix, expected):
    exported, rendered = _exported_url(HOST + suffix)
    assert exported == HOST + expected
    assert FAKE not in rendered


def test_credential_shape_before_comma_in_prose():
    exported, rendered = _exported_url(f"See {HOST}/reset/{FAKE}, details", "label")
    assert MARKER in exported
    assert FAKE not in rendered


@pytest.mark.parametrize(
    "suffix",
    ["/method?q=paris.", "/method?q=...", "/method.", "/method,"],
    ids=["query-period", "query-only-periods", "path-period", "path-comma"],
)
def test_benign_url_punctuation_keeps_original_spelling(suffix):
    value = HOST + suffix
    exported, _ = _exported_url(value)
    assert exported == value


@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param(f"{NAME_HOST}/?{HEX_NAME}", f"{NAME_HOST}/?{MARKER}", id="bare-flag"),
        pytest.param(f"{NAME_HOST}/?{HEX_NAME}=paris", f"{NAME_HOST}/?{MARKER}", id="pair-name"),
        pytest.param(f"{NAME_HOST}/?{HEX_NAME}%3Dparis", f"{NAME_HOST}/?{MARKER}", id="encoded-pair-name"),
        pytest.param(
            f"{NAME_HOST}/?page%3D2%26{HEX_NAME}%3Dparis",
            f"{NAME_HOST}/?{MARKER}",
            id="encoded-peer-name",
        ),
        pytest.param(f"{NAME_HOST}/#{HEX_NAME}", f"{NAME_HOST}/#{MARKER}", id="fragment"),
        pytest.param(f"{HEX_NAME}?page=2", MARKER, id="relative-path"),
    ],
)
def test_credential_shaped_name_masks_whole(value, expected):
    exported, rendered = _exported_url(value)
    assert exported == expected
    assert HEX_NAME not in rendered


@pytest.mark.parametrize("suffix", ["/?section", "/method?page=2"], ids=["short-flag", "public-pair"])
def test_benign_url_names_keep_original_spelling(suffix):
    value = NAME_HOST + suffix
    exported, _ = _exported_url(value)
    assert exported == value


@pytest.mark.parametrize("length", [12, 13, 14])
def test_short_pair_name_is_retained_with_value_redacted(length):
    name = MIXED_15[:length]
    exported, _ = _exported_url(f"{NAME_HOST}/?{name}=paris")
    assert exported == f"{NAME_HOST}/?{name}={MARKER}"
