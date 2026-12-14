"""In-memory import and deterministic export for BasisMatch audits.

The v1 input digest for a validated bundle hashes canonical returns CSV,
one LF separator, and canonical contract JSON, encoded in UTF-8. The CSV
uses nine columns, LF line endings, and Decimal strings that retain their
scale. The compact JSON uses aliases and the frozen pre-R-09 schema field
order, includes null fields (exclude_none=False), and encodes Decimals as
strings. Inputs that cannot form a bundle are hashed as supplied.
"""

import csv
import json
import re
import unicodedata
from ipaddress import IPv6Address, ip_address
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
from html.entities import html5 as _HTML5_ENTITIES
from io import StringIO
from itertools import chain
from typing import Literal
from urllib.parse import unquote, unquote_plus, urlsplit

from pydantic import TypeAdapter, ValidationError

import basismatch

from .audit import audit_bundle, normalize_pair
from .decimal_math import geometric_cumulative, quantize_for_report
from .dividends import _max_reconstruction_error
from .models import (
    AuditBundle,
    AuditResult,
    AuditTarget,
    ContractDifference,
    ContractFile,
    NormalizedRow,
    ReturnRow,
    SeriesContract,
    SeriesInput,
    check_date_uniqueness_and_order,
    contract_validation_issues,
    date_set_differences,
    decode_contract_json,
    format_contract_issues,
    parse_returns_csv,
    validate_contract_wire,
)
from .validation import UnknownMetadataError, validate_series_size

_MAX_FILE_BYTES = 5 * 1024 * 1024
_RETURN_COLUMNS = (
    "date", "series_id", "period_return", "price_return", "gross_dividend_yield",
    "withholding_tax_rate", "fx_rate_start", "fx_rate_end", "fee_drag",
)
_DIGEST_CONTRACT_FIELDS = ("schema", "frequency", "date_semantics", "calendar_policy", "base_currency")
_DIGEST_TARGET_FIELDS = ("return_basis", "fee_basis", "compounding")
_DIGEST_SERIES_FIELDS = (
    "label", "return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff",
    "source_name", "fx_fixing", "methodology_url",
)
_NORMALIZED_COLUMNS = (
    "date", "strategy_return", "benchmark_return", "strategy_cumulative",
    "benchmark_cumulative", "active_spread",
)
_TOKEN_SEPARATORS = re.compile(r"(\s+)")
_COMPOSITE_SEPARATORS = re.compile(r"([,;])")
_TOKEN_WRAPPERS = {"'": "'", '"': '"', "(": ")", "[": "]", "{": "}", "<": ">"}
_LEADING_WRAPPERS = "".join(_TOKEN_WRAPPERS)
_REDACTED_PATH = "[redacted-path]"
_WEB_URL_PREFIX = re.compile(r"https?://", re.IGNORECASE | re.ASCII)
_URL_PARAMETER_SEPARATORS = re.compile(r"([&;])")
_FRAGMENT_SEPARATORS = re.compile(r"(\?)")
_ALPHANUMERIC_RUN = re.compile(r"[^\W_]+")
# FIX-R1-04c: URL parameter redaction is default-deny. Every parameter
# value (query, fragment, or matrix) is redacted unless its name is on
# the small public allowlist below. Two confirmation rounds showed
# that enumerating credential names loses to the next convention
# (key/code, then sessid/xsrf/totp/sign and concatenated forms), so the
# default is inverted: an unseen parameter name is safe because it is
# redacted, not because it was listed.
#
# FIX-R1-04d: the guarantee is mechanism-level, not list-level.
# (1) Bounded-round percent-decoding first: query/fragment/matrix text
# is decoded up to _MAX_DECODE_ROUNDS rounds (stopping when stable)
# and every match -- names, assignments, bearer checks -- runs on the
# decoded views, so literal "=", encoded "%3D", double-encoded
# "%253D", colon and JSON forms share one assignment-validation path
# with no blind keep for encoded forms.
# (2) Allowlist admission is EXACT: the fully decoded name, lowercased,
# must equal an allowlist entry character for character. Digit
# stripping and segmentation (see _joined_parameter_name) apply only
# to credential detection, never to admission, so q2, state2, hash2,
# q_, q%20, keyword2 and code_challenge2 are not public names.
# (3) Strict passthrough gate: an allowlisted parameter keeps its
# value only when the fully decoded value matches
# ^[A-Za-z0-9._-]{1,64}$ and no decode level introduces a separator
# (=, &, ;, ?, :, #, /, quotes, braces, whitespace). Any assignment
# structure inside an allowlisted value -- at any position, in equals,
# colon or JSON form -- redacts the whole value; there is no recursive
# inner-allowlist passthrough. Base64 padding ("=") therefore
# redacts; unpadded base64url passes the charset.
# (4) Ambiguous keys fail closed: a decoded name containing "=" or
# other assignment structure, a name failing the conservative shape
# ^[A-Za-z0-9._~-]{1,64}$, or an opaque token-like name (see
# _is_opaque_name) masks the whole pair, name included. Bare flags
# with opaque names are replaced by the marker; ordinary short flags
# and empty values carry nothing and are preserved.
# Credential detection still runs by substring (see
# _CREDENTIAL_SUBSTRINGS) as defense in depth behind the gate: any
# inner assignment whose name contains a credential substring masks
# its enclosing value. Evaluation order is allowlist first: an exact
# allowlisted name passes the name check even when it contains a
# credential substring (code_challenge, *_code locale names, key_id,
# keyword); every other name is redacted whatever its value shape.
#
# FIX-R1-04e: recognition is structural and field-aware, matching the
# mechanism-level validation above. (1) The methodology_url field is
# validated as one URL reference in full, whatever its scheme form
# (scheme-opaque, scheme-less, relative). In free text a token gets
# URL/parameter treatment when it carries generic scheme syntax
# (^[A-Za-z][A-Za-z0-9+.-]*: with scheme length >= 2; a one-letter
# scheme is a drive prefix), starts with ? or #, contains ?/# with
# assignment structure or a host-like head, or carries ;name=value
# matrix structure -- recognition is never a scheme list. Only
# http/https hierarchical URLs preserve authority and path structure;
# other schemes with // fail closed whole, while opaque schemes and
# relative references preserve structure with validated parameters.
# (2) URL spans are established before whitespace splitting: TAB/LF/CR
# (plus VT/FF) inside a URL-candidate span are removed WHATWG-style
# before validation, and adjacent tokens merge when the boundary falls
# inside assignment structure (left token ends with = or a credential
# name fragment, or right token starts with = or a parameter
# delimiter); a merged span that validates clean keeps its original
# spelling and separators. (3) One decode budget (_MAX_DECODE_ROUNDS)
# is threaded through the whole validation of an atom: encoded atoms
# validate at the first view exposing assignment structure, decoded
# &/; peers promote only when present at that same view and every
# peer passes under the remaining budget, and residual % after the
# budget fails closed. (4) An export-boundary backstop scans the
# sanitized output for credential-assignment patterns (name=value,
# name:value, JSON members, opaque bearer values) across raw,
# whitespace-stripped and decoded views and masks any match, so an
# assignment that reaches the exporter through any path is still
# masked; assignment-free prose, path segments without assignment
# structure, and allowlisted plain scalars are outside its scope.
#
# FIX-R1-04g: the backstop is a unified normalization scan. Text is
# decoded until stable (percent, HTML-entity, JSON-escape and NFKC
# rounds interleaved, in a plain pipeline and a prestrip pipeline
# that first deletes whitespace/format/presentation characters so
# split encodings still decode); failure to reach stability within
# the round cap masks the whole field. Span-mapped views turn
# format characters (Unicode Cf/Mn/Me) and presentation characters
# (markdown emphasis, backticks, wrapping quotes/brackets) into
# boundaries or delete them, so detection runs on one normalized
# operand grammar instead of enumerated shapes. The assignment
# scanner recovers delimiter-start and punctuation-only values
# (only a proven boundary reads as empty), auth-scheme scans cover
# Bearer/Basic/Digest/Negotiate/NTLM/Token/ApiKey and consume whole
# authorization records, and a credential-cue scan masks operands
# after tab/newline/semicolon/comma/presentation separators and
# opaque bare operands, so "no mask" after a credential cue is
# never read as safe. FIX-R2-02 masks credential-shaped path segments
# and non-exempt public scalars. FIX-R2-02b extends the shape check
# to single-case and random lowercase tokens that are not word-shaped,
# numeric card/IBAN-shaped tokens, separator-joined tokens at
# any separator count, and NFKC-foldable spellings, and makes path
# segments fail closed on residual percent-encoding. Residuals
# include short tokens below the shape thresholds, word-shaped
# single-case tokens, lowercase words and hyphenated slugs, exempt
# public identifiers, integrity values and state, substring-free
# prose names, and plain-spaced cue pairs with ordinary-word operands.
_MAX_DECODE_ROUNDS = 3
# Public identifiers, integrity digests, PKCE challenges and OAuth state
# are exempt from the credential-shape check and still use the strict gate.
_PUBLIC_CREDENTIAL_SHAPE_EXEMPTIONS = frozenset({
    "code_challenge", "codechallenge", "client_id", "clientid",
    "key_id", "keyid", "kid", "hash", "checksum", "digest", "etag",
    "fingerprint", "thumbprint", "state",
})
# Exact public names (lowercase spellings). Joined spellings such as
# "clientid" are separate exact entries; no normalization widens
# admission beyond the spellings listed here.
_PUBLIC_PARAMETER_NAMES = frozenset({
    # pagination and sorting
    "page", "per_page", "perpage", "limit", "offset", "sort", "order", "dir",
    # search and presentation
    "q", "query", "search", "keyword", "lang", "language", "locale",
    "format", "output", "version", "type", "category", "section",
    "tab", "view", "mode", "dataset", "table", "figure", "appendix",
    "ref", "source",
    # campaign attribution
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utmsource", "utmmedium", "utmcampaign", "utmterm", "utmcontent",
    # locale codes (ordinary report fields, not redeemable codes)
    "country_code", "currency_code", "language_code", "locale_code",
    "countrycode", "currencycode", "languagecode", "localecode",
    # dates
    "year", "month", "day", "date", "from", "to", "start", "end",
}) | _PUBLIC_CREDENTIAL_SHAPE_EXEMPTIONS
# Allowlisted names whose values must look numeric on every decode
# view; a token-like value under page= or year= is not a page or a
# year. Exact spellings, matching _PUBLIC_PARAMETER_NAMES.
_NUMERIC_PUBLIC_PARAMETERS = frozenset({
    "page", "per_page", "perpage", "limit", "offset", "year", "month", "day",
})
_NAME_SHAPE = re.compile(r"[A-Za-z0-9._~-]{1,64}")
_PUBLIC_VALUE_SHAPE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_BEARER_TEXT = re.compile(r"(?i)\bbearer\s+\S")
# Separators whose appearance at any decode level marks assignment
# structure inside a value or name.
_ASSIGNMENT_SEPARATORS = "=&;?#:\"'{}[]<>\\/| \t\r\n"
_INNER_ASSIGNMENT_NAME = re.compile(r"([A-Za-z0-9][A-Za-z0-9._~-]*)\s*[:=]")
_JSON_MEMBER_NAME = re.compile(r'"([^"\\]{1,128})"\s*:')
_NUMERIC_VALUE = re.compile(r"[0-9][0-9.,:+\-]*")
# Credential substrings matched against the normalized (joined, lowered,
# digit-stripped) parameter name. Substring semantics are deliberate:
# collisions such as signal or design redact too, in the privacy-safe
# direction; the allowlist above is what preserves ordinary parameters.
_CREDENTIAL_SUBSTRINGS = (
    "token", "secret", "key", "auth", "session", "sign", "password",
    "passwd", "pwd", "credential", "sig", "bearer", "jwt", "otp",
    "pin", "ticket", "csrf", "xsrf", "sessid", "sid", "nonce", "saml",
    "hmac", "verifier", "code", "cvv", "cvc", "totp", "hotp", "mfa",
    "2fa", "cred", "antiforgery", "magic", "invite", "cookie", "pass",
    "assertion", "sso", "hdnea", "hdnts", "mac", "viewstate",
    "eventvalidation", "wresult", "cfid", "reset", "unsubscribe",
    "confirm", "activat", "verify", "optout", "remember",
)
# Allowlisted names that contain a credential substring (on the joined
# form used for credential detection); the exact allowlist check runs
# first, so these pass while every other *_code/*_key masks.
_CREDENTIAL_NAME_EXCEPTIONS = frozenset({
    "codechallenge", "countrycode", "currencycode", "languagecode",
    "localecode", "keyid", "keyword",
})
_PATH_SEPARATORS = re.compile(r"([;/])")
_BRACED_PATH_SUFFIX = re.compile(r"\$\{[^}]+\}\S")
_ENCODED_PATH_SEPARATOR = re.compile(r"%2f|%5c", re.IGNORECASE)
# FIX-R1-04e structural recognition. Hard separators split report text
# into spans; soft whitespace (TAB/LF/CR/VT/FF) may sit inside a URL
# span and is removed WHATWG-style before validation. A scheme is
# generic URI syntax; a one-letter scheme is a drive prefix, not a URL.
_HARD_SEPARATORS = re.compile(r"([^\S\t\n\r\v\f]+)")
_SOFT_SEPARATORS = re.compile(r"([\t\n\r\v\f]+)")
_SOFT_WHITESPACE = re.compile(r"[\t\n\r\v\f]")
_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):", re.ASCII)
_DRIVE_PREFIX = re.compile(r"[A-Za-z]:", re.ASCII)
_HOST_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?")
# Schemes rejected whole at the URL-field boundary: a methodology_url
# carrying one of these is malformed input, not a reference to preserve.
_URL_FIELD_REJECTED_SCHEMES = frozenset({"javascript", "vbscript", "data"})
# FIX-R1-04g backstop constants for stable decoding, presentation
# boundaries, delimiter recovery, and authorization and operand scans.
_ZERO_WIDTH = "\u200b\u200c\u200d\ufeff"
_FORMAT_EXTRA = "\u00ad\u034f\u061c\u180e"
_MARKDOWN_CHARS = "`*~"
_CURLY_QUOTES = {
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
}
_NAME_PUNCT = "._-~%$[]+"
_TWO_CHAR_SEPARATORS = ("=>", "->", ":=")
_BARE_VALUE_DELIMITERS = frozenset(",;&?#}])>\"'<")
_EMPTY_VALUE_DELIMITERS = frozenset(",;&?#}])")
_AUTH_SCHEME_WORDS = frozenset({
    "bearer", "basic", "digest", "negotiate", "ntlm", "token", "apikey", "api-key",
})
_SCHEME_WORD = re.compile(
    r"(?<![A-Za-z0-9._~-])(bearer|basic|digest|negotiate|ntlm|token|apikey|api-key)"
    r"(?![A-Za-z0-9._~-])",
    re.IGNORECASE,
)
_MAX_NORMALIZE_ROUNDS = 100
_ENTITY_RE = re.compile(r"&(#\d+;?|#[xX][0-9a-fA-F]+;?|[A-Za-z][A-Za-z0-9]+;)")
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_MARKUP_START = re.compile(r"<!--|<\?|<!|<\s*(?:/\s*)?[A-Za-z]")
_NAME_GLUE_KEEP = '._-~%$=:;,&?#/"\'()[]{}<>+@'
_TIGHT_GAP_RE = re.compile(r"[\s/\\&?;#,\u200b\u200c\u200d\ufeff]")
_PEER_GAP_RE = re.compile(r"[&?#/,;\\]")
_SPACE_GAP_RE = re.compile(r"\s|[\u200b\u200c\u200d\ufeff]")
_CREDENTIAL_PATTERN = re.compile("|".join(sorted(_CREDENTIAL_SUBSTRINGS, key=len, reverse=True)))
_CREDENTIAL_OCCURRENCE = re.compile(f"(?=({_CREDENTIAL_PATTERN.pattern}))")
_MAX_EXCEPTION_LENGTH = max(map(len, _CREDENTIAL_NAME_EXCEPTIONS))
_MAX_CREDENTIAL_LENGTH = max(map(len, _CREDENTIAL_SUBSTRINGS))
_PUBLIC_NORMALIZED_NAMES = frozenset(
    re.sub(r"[^a-z0-9]", "", name) for name in _PUBLIC_PARAMETER_NAMES
)
_CREDENTIAL_SUFFIXES = frozenset(
    substring[index:]
    for substring in _CREDENTIAL_SUBSTRINGS
    for index in range(len(substring))
)
_NAME_SUFFIXES = _CREDENTIAL_SUFFIXES | frozenset(
    name[index:] for name in _PUBLIC_NORMALIZED_NAMES for index in range(len(name))
)
_MAX_NAME_TARGET_LENGTH = max(
    map(len, (*_CREDENTIAL_SUBSTRINGS, *_PUBLIC_NORMALIZED_NAMES))
)
_MARKER_TAIL = re.compile(r"[.,;:!?)\]]*")
_NUMERIC_RATIO = re.compile(r"\$?\d+(?:/\d+)+")
_FULL_IPV6 = re.compile(r"(?<![0-9a-f])(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}(?![0-9a-f])", re.I)
_WORD_PAIR = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9_-]{0,15})/([A-Za-z0-9][A-Za-z0-9_-]{0,15})"
)
_ROOT_DIRS = frozenset({
    "home", "users", "user", "var", "tmp", "etc", "usr", "opt", "root",
    "private", "mnt", "media", "srv", "data", "bin", "lib", "dev", "proc",
    "sys", "boot", "windows", "system32", "appdata", "documents", "desktop",
    "downloads",
})


_SERIES_METADATA = ("return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff", "source_name")
_KEY_METADATA = {
    ("base_currency",),
    ("target", "return_basis"),
    ("target", "fee_basis"),
    *(
        ("series", side, name)
        for side in ("strategy", "benchmark")
        for name in _SERIES_METADATA
    ),
}


@dataclass
class _Intake:
    rows: list[ReturnRow] = field(default_factory=list)
    raw_contract: object = None
    contract: ContractFile | None = None


def _check_file_text(filename: str, contents: str) -> None:
    try:
        size = len(contents.encode("utf-8"))
    except UnicodeEncodeError:
        pass
    else:
        if size > _MAX_FILE_BYTES:
            raise ValueError(f"{filename} exceeds the 5 MiB limit")
        return
    raise ValueError(f"{filename} must be UTF-8 text") from None


def _read_rows(text: str, intake: _Intake) -> None:
    _check_file_text("returns.csv", text)
    diagnostic = None
    try:
        intake.rows = parse_returns_csv(text)
    except ValueError as exc:
        diagnostic = f"returns.csv: {exc}"
    else:
        try:
            check_date_uniqueness_and_order(intake.rows)
        except ValueError as exc:
            diagnostic = f"returns.csv (date): {exc}"
    if diagnostic is not None:
        raise ValueError(diagnostic) from None
    counts = Counter(row.series_id for row in intake.rows)
    for side in ("strategy", "benchmark"):
        validate_series_size(counts[side], side)


def _read_contract(text: str, intake: _Intake) -> None:
    _check_file_text("contract.json", text)
    intake.raw_contract = decode_contract_json(text)
    # RR3-01: Empty and whitespace-only key declarations carry no information.
    # The wire schema rejects them as declarations. For R-05 intake, treat them
    # as absent so the existing missing-metadata path yields UNKNOWN while
    # malformed structure and values still take priority as INVALID.
    for *parents, name in _KEY_METADATA:
        parent = _as_object(intake.raw_contract)
        for key in parents:
            parent = _as_object(parent.get(key))
        value = parent.get(name)
        if isinstance(value, str) and not value.strip():
            del parent[name]

    try:
        intake.contract = validate_contract_wire(intake.raw_contract)
    except ValidationError as exc:
        issues = contract_validation_issues(exc)
    else:
        return

    malformed = []
    missing = []
    for location, error_type in issues:
        if error_type == "missing" and location in _KEY_METADATA:
            missing.append(".".join(location))
        else:
            malformed.append((location, error_type))
    if malformed:
        raise ValueError(format_contract_issues(malformed)) from None
    fields = tuple(sorted(missing))
    raise UnknownMetadataError(
        f"contract.json: missing metadata: {', '.join(fields)}", fields=fields
    ) from None


def _load_bundle(returns_csv_text: str, contract_json_text: str, intake: _Intake) -> AuditBundle:
    csv_error = None
    try:
        _read_rows(returns_csv_text, intake)
    except ValueError as exc:
        csv_error = exc
    try:
        _read_contract(contract_json_text, intake)
    except ValueError:
        if csv_error is None:
            raise
    if csv_error is not None:
        raise csv_error from None
    assert intake.contract is not None
    return AuditBundle(contract=intake.contract, returns=intake.rows)


def load_bundle(returns_csv_text: str, contract_json_text: str) -> AuditBundle:
    """Load complete inputs, raising for malformed inputs or missing key metadata."""
    return _load_bundle(returns_csv_text, contract_json_text, _Intake())


def input_sha256(returns_csv_text: str, contract_json_text: str) -> str:
    """Hash the two UTF-8 texts with a single LF separator."""
    # Preserve a deterministic digest for invalid text containing lone surrogates.
    digest = sha256(returns_csv_text.encode("utf-8", "surrogatepass"))
    digest.update(b"\n")
    digest.update(contract_json_text.encode("utf-8", "surrogatepass"))
    return digest.hexdigest()


def _csv_text(columns: tuple[str, ...], values: Iterable[Iterable[object]]) -> str:
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(values)
    return buffer.getvalue()


def returns_to_csv_text(rows: Iterable[ReturnRow]) -> str:
    """Serialize all return columns in contract order with empty optional cells."""
    return _csv_text(
        _RETURN_COLUMNS, ((getattr(row, column) for column in _RETURN_COLUMNS) for row in rows)
    )


def _canonical_contract_json(contract: ContractFile) -> str:
    data = contract.model_dump(by_alias=True, mode="json", exclude_none=False, exclude={"series"})
    canonical = {name: data[name] for name in _DIGEST_CONTRACT_FIELDS}
    canonical["target"] = {name: data["target"][name] for name in _DIGEST_TARGET_FIELDS}
    series = {}
    for side in ("strategy", "benchmark"):
        source = getattr(contract.series, side)
        fields = {name: getattr(source, name) for name in _DIGEST_SERIES_FIELDS}
        reported = source.reported_cumulative_return
        fields["reported_cumulative_return"] = str(reported) if reported is not None else None
        fields["reported_cumulative_method"] = source.reported_cumulative_method
        series[side] = fields
    canonical["series"] = series
    return json.dumps(canonical, ensure_ascii=False, separators=(",", ":"))


def normalized_to_csv_text(rows: list[NormalizedRow]) -> str:
    """Serialize normalized curves using the same decimal format as the report."""
    return _csv_text(
        _NORMALIZED_COLUMNS,
        (
            [row.date.isoformat(), *(
                quantize_for_report(getattr(row, column)) for column in _NORMALIZED_COLUMNS[1:]
            )]
            for row in rows
        ),
    )


def _reconstruction_error(strategy: SeriesInput, benchmark: SeriesInput) -> str | None:
    error = _max_reconstruction_error(strategy, benchmark)
    return quantize_for_report(error) if error is not None else None


def _unicode_class(predicate) -> str:
    """Regex character-class body for every code point matching predicate."""
    ranges: list[tuple[int, int]] = []
    start = previous = -1
    for codepoint in range(0x110000):
        if predicate(chr(codepoint)):
            if start < 0:
                start = previous = codepoint
            elif codepoint == previous + 1:
                previous = codepoint
            else:
                ranges.append((start, previous))
                start = previous = codepoint
    if start >= 0:
        ranges.append((start, previous))
    return "".join(
        re.escape(chr(low)) if low == high else f"{re.escape(chr(low))}-{re.escape(chr(high))}"
        for low, high in ranges
    )


_CAMEL_BOUNDARY = re.compile(
    f"(?<=[{_unicode_class(str.islower)}{_unicode_class(str.isdigit)}])"
    f"(?=[{_unicode_class(str.isupper)}])"
    f"|(?<=[{_unicode_class(str.isupper)}])"
    f"(?=[{_unicode_class(str.isupper)}][{_unicode_class(str.islower)}])"
)


def _parameter_segments(decoded_name: str) -> list[str]:
    segments = []
    for word in _ALPHANUMERIC_RUN.findall(decoded_name):
        segments.extend(_CAMEL_BOUNDARY.split(word))
    # Digit-suffixed aliases (token2, access_token2, LtpaToken2) match
    # their base name once trailing digits are stripped per segment.
    lowered = [segment.lower() for segment in segments]
    return [segment.rstrip("0123456789") or segment for segment in lowered]


def _joined_parameter_name(decoded_name: str) -> str:
    """Normalize a parameter name for credential detection only.

    Segments are camel-split, lowered and stripped of trailing digits
    (token2, LtpaToken2), then joined, so access_token, access-token,
    AccessToken and accesstoken all normalize to accesstoken. This
    normalization never widens allowlist admission (FIX-R1-04d):
    admission is exact (see _is_public_parameter).
    """
    return "".join(_parameter_segments(decoded_name))


def _decode_views(
    text: str, budget: int = _MAX_DECODE_ROUNDS, *, plus_as_space: bool = True
) -> list[str]:
    """Percent-decode views of text, bounded rounds, stopping when stable.

    View 0 is the text as written; each later view applies one
    percent-decoding round. Path checks can keep literal plus signs.
    Literal, encoded and double-encoded forms share one validation path. The
    budget is shared across a whole atom validation (FIX-R1-04e):
    branches never restart it.
    """
    decode = unquote_plus if plus_as_space else unquote
    views = [text]
    for _ in range(budget):
        decoded = decode(views[-1])
        if decoded == views[-1]:
            break
        views.append(decoded)
    return views


def _residual_encoding(views: list[str], budget: int) -> bool:
    """True when the budget ran out but another decode would still change text."""
    return len(views) == budget + 1 and unquote_plus(views[-1]) != views[-1]


def _path_residual_encoding(text: str) -> bool:
    """True when a path atom still carries encodings after the budget.

    Path decoding keeps literal plus signs, so the residual test uses
    unquote. FIX-R2-02b: path segments fail closed on residual
    encoding exactly like allowlisted values, matching the data
    contract's promise that deeper encodings mask rather than survive.
    """
    views = _decode_views(text, _MAX_DECODE_ROUNDS, plus_as_space=False)
    return len(views) == _MAX_DECODE_ROUNDS + 1 and unquote(views[-1]) != views[-1]


@lru_cache(maxsize=8192)
def _fully_decoded(
    text: str, budget: int = _MAX_DECODE_ROUNDS, *, plus_as_space: bool = True
) -> str:
    return _decode_views(text, budget, plus_as_space=plus_as_space)[-1]


def _is_public_parameter(decoded_name: str) -> bool:
    """Exact allowlist admission (FIX-R1-04d).

    The fully decoded name, lowercased, must equal an allowlist entry
    character for character. Digit stripping and segmentation never
    apply here, so q2, state2, q_ and q%20 are not public names.
    """
    return _fully_decoded(decoded_name).lower() in _PUBLIC_PARAMETER_NAMES


def _is_credential_parameter(decoded_name: str) -> bool:
    """Substring credential detection on the normalized name.

    Defense in depth for inner assignments; parameter values
    themselves are default-deny and need no credential match to
    redact. Allowlisted exceptions (code_challenge and friends) are
    not credentials here either.
    """
    joined = _joined_parameter_name(_fully_decoded(decoded_name))
    if joined in _CREDENTIAL_NAME_EXCEPTIONS:
        return False
    return any(substring in joined for substring in _CREDENTIAL_SUBSTRINGS)


def _is_opaque_name(decoded_name: str, *, bare: bool = False) -> bool:
    """True when a name itself looks like an opaque secret value.

    Name-position rule (FIX-R1-04d): length >= 16 with a digit and a
    separator or mixed case, or length >= 32 alphanumeric with a
    digit; bare flags and bare fragments additionally mask at
    length >= 12 with upper+lower+digit. Ordinary credential names
    (csrfmiddlewaretoken, verification_token, accessToken2) and short
    anchors (section, Chapter1) are not opaque; FAKE_TOKEN_VALUE_123
    and long hex/base64 tokens are.
    """
    name = decoded_name
    if len(name) < 12:
        return False
    has_upper = any(ch.isupper() for ch in name)
    has_lower = any(ch.islower() for ch in name)
    has_digit = any(ch.isdigit() for ch in name)
    if not has_digit:
        return False
    if len(name) >= 32:
        return True
    if bare and has_upper and has_lower:
        return True
    if len(name) >= 16 and (
        (has_upper and has_lower) or "_" in name or "-" in name or "." in name
    ):
        return True
    return False


# FIX-R2-02b: the shape check judges a token piece by piece and
# again joined. Every character outside [A-Za-z0-9_-] is a piece
# boundary -- the RFC 3986 sub-delimiters, "~", "@", ":", "%",
# backslash, and any other decoded punctuation or whitespace -- so
# one "~", "!", "@" or decoded space inside a segment no longer
# disables the check, and dotted license-shaped tokens mask at any
# dot count. ASCII "=" is the one exception: it is assignment
# structure, and assignment-shaped text must reach the assignment
# validation (which keeps a clean name) rather than mask whole
# through the shape check, so "=" makes the check return False. An
# NFKC-folded equals sign (such as the fullwidth form) is not
# assignment structure to any parser, so it stays a boundary.
_SHAPE_VOWELS = frozenset("aeiouAEIOU")
_LETTER_OR_DIGIT_RUN = re.compile(r"[A-Za-z]+|[0-9]+")


# Short technology words that read as words in dotted and
# hyphenated filenames (css.html.xml.http.js) even though they
# carry no vowel.
_TECH_PIECES = frozenset({
    "api", "bin", "cdn", "cfg", "cli", "cpu", "css", "csv", "dll", "dns",
    "doc", "docx", "exe", "ftp", "gif", "gpu", "gui", "htm", "html",
    "http", "https", "ini", "jpg", "jpeg", "js", "json", "lib", "log",
    "md", "pdf", "php", "png", "ppt", "pptx", "ram", "rss", "sdk",
    "sql", "src", "ssh", "ssl", "svg", "tcp", "tls", "tmp", "txt",
    "udp", "url", "usb", "www", "xls", "xlsx", "xml",
})


def _chunk_is_wordlike(chunk: str) -> bool:
    """Strict wordlike test for one chunk of an acronym stack.

    A vowel (or a short y-only run such as "rhythm"), no consonant
    cluster of six or more (y breaks a cluster, as in "rhythm"),
    and no vowel run of four or more. English words rarely carry
    six consonants in a row ("strengths" carries five).
    """
    vowels = consonants = vowel_run = 0
    has_y = False
    for char in chunk:
        if char in _SHAPE_VOWELS:
            vowels += 1
            vowel_run += 1
            consonants = 0
            if vowel_run >= 4:
                return False
        elif char in "yY":
            has_y = True
            consonants = 0
            vowel_run = 0
        else:
            consonants += 1
            vowel_run = 0
            if consonants >= 6:
                return False
    return bool(vowels) or (has_y and len(chunk) <= 7)


def _is_acronym_stack(run: str) -> bool:
    """True when a run segments into tech pieces and wordlike words.

    Acronym stacks such as XMLHTTPREQUESTAPI carry a consonant
    cluster no single word would (XMLHTTPR), so the cluster bound
    alone would mask them. A run that segments completely into
    technology pieces (XML, HTTP, API) and wordlike words of five
    or more letters (REQUEST), with the tech pieces covering at
    least half of the letters, reads as an acronym stack rather
    than random text: XMLHTTPREQUESTAPI is borne by its tech
    pieces (ten of seventeen letters), while
    XMLQZAKMHTTPEJVBNAPIQZAKM, whose tech pieces cover only ten
    of twenty-five letters and whose remaining chunks are random,
    masks. The dynamic program tries piece lengths of at most
    sixteen, so the check stays linear in the run length.
    """
    lowered = run.lower()
    length = len(lowered)
    # best[i] is the most tech-piece letters covering lowered[:i],
    # or -1 when no segmentation reaches i.
    best = [-1] * (length + 1)
    best[0] = 0
    for start in range(length):
        if best[start] < 0:
            continue
        for end in range(start + 2, min(length, start + 16) + 1):
            piece = lowered[start:end]
            if piece in _TECH_PIECES:
                tech = best[start] + (end - start)
            elif end - start >= 5 and _chunk_is_wordlike(piece):
                tech = best[start]
            else:
                continue
            if tech > best[end]:
                best[end] = tech
    return best[length] * 2 >= length


def _letter_run_is_wordlike(run: str) -> bool:
    """True when one letter run reads like part of a word.

    Runs under four letters always pass. Longer runs need a vowel
    (a short y-only run such as "rhythm" also passes) and must not
    carry a consonant cluster of six or more or a vowel run of
    four or more, which random strings produce and words rarely
    do; a run whose only failure is the cluster bound still
    passes when it segments as an acronym stack (see
    _is_acronym_stack), which keeps XMLHTTPREQUEST wordlike.
    """
    if len(run) < 4:
        return True
    vowels = consonants = vowel_run = max_cluster = 0
    has_y = False
    for char in run:
        if char in _SHAPE_VOWELS:
            vowels += 1
            vowel_run += 1
            consonants = 0
            if vowel_run >= 4:
                return False
        elif char in "yY":
            has_y = True
            consonants = 0
            vowel_run = 0
        else:
            consonants += 1
            vowel_run = 0
            max_cluster = max(max_cluster, consonants)
    if max_cluster >= 6:
        return _is_acronym_stack(run)
    return bool(vowels) or (has_y and len(run) <= 7)


def _segment_bears(segment: str) -> bool:
    """True when a slug segment genuinely bears word shape.

    A segment bears a stack only when it is a technology piece
    (http, xml, api), it carries a letter run of five or more
    letters that reads as a word (report2024, section2025), or
    its digits bear: a pure digit segment bears only when it is
    a true year (four digits, 1900-2099), and a letter-plus-digit
    segment bears on digits only when its letter part is a
    technology piece (api2024) or a lowercase identifier shape
    (one letter run and one digit run of two to four digits: a
    single letter as in x86, or at least three letters with a
    digit run of at least three as in rfc9110 and sha256), with
    every digit run at most four digits. Serial groups such as
    AB12, QZ99, 1234, 5678 and QZ9 do not bear, so license-key
    groups such as AB12-CD34-EF56-GH78 mask. A vowel or y inside
    a segment of four or fewer letters does not bear either: QZA,
    MEJV and GTYA are random fragments, not words, so
    QZA-KMW-JVB-NDF-GTY and QZAK-MEJV-BNDF-GTYA are fragmented
    tokens even though short segments carry vowels.
    """
    if segment.lower() in _TECH_PIECES:
        return True
    runs = _LETTER_OR_DIGIT_RUN.findall(segment)
    digits = [run for run in runs if run.isdigit()]
    letters = [run for run in runs if run.isalpha()]
    if any(
        len(run) >= 5 and _letter_run_is_wordlike(run) for run in letters
    ):
        return True
    if not digits:
        return False
    if not letters:
        return (
            len(digits) == 1
            and len(digits[0]) == 4
            and 1900 <= int(digits[0]) <= 2099
        )
    if any(len(run) > 4 for run in digits):
        return False
    if any(run.lower() in _TECH_PIECES for run in letters):
        return True
    if len(letters) == 1 and len(digits) == 1:
        letter_run, digit_run = letters[0], digits[0]
        return letter_run.islower() and 2 <= len(digit_run) <= 4 and (
            len(letter_run) == 1
            or (len(letter_run) >= 3 and len(digit_run) >= 3)
        )
    return False


def _segment_weight(segment: str) -> int:
    """Letters plus digits in one segment (its share weight)."""
    return sum(len(run) for run in _LETTER_OR_DIGIT_RUN.findall(segment))


def _segment_is_wordlike(segment: str) -> bool:
    """True when one hyphen/underscore segment reads as a word or date.

    Digit segments are year-like only up to four digits, and short
    pure-letter segments need a vowel or y, so alternating serial
    groups such as QZ-123456-XK do not read as words.
    """
    runs = _LETTER_OR_DIGIT_RUN.findall(segment)
    if not runs:
        return True
    if len(runs) == 1:
        run = runs[0]
        if run.isdigit():
            return len(run) <= 4
        if len(run) <= 2:
            # Two-letter uppercase segments need a vowel or y
            # (serial groups); lowercase two-letter segments are
            # locale codes.
            return not run.isupper() or any(
                char in _SHAPE_VOWELS or char in "yY" for char in run
            )
        if len(run) <= 6:
            # Short pure-letter segments are acronyms (XML, HTTP).
            return True
        return _letter_run_is_wordlike(run)
    if len(runs) > 2:
        return False
    letters = [run for run in runs if run.isalpha()]
    digits = [run for run in runs if run.isdigit()]
    return (
        len(letters) == 1
        and len(digits) == 1
        and len(digits[0]) <= 4
        and _letter_run_is_wordlike(letters[0])
    )


def _is_word_shaped(text: str) -> bool:
    """True when a single-case token reads as words, not random text.

    Hyphen/underscore slugs whose segments are all wordlike (words,
    years, word+year segments) are word-shaped. Otherwise the token
    is word-shaped when letters and digits alternate at most three
    times and every letter run is wordlike; random single-case
    tokens interleave letters and digits or carry vowel-less runs.
    """
    segments = [segment for segment in re.split(r"[-_]", text) if segment]
    if len(segments) >= 2 and all(_segment_is_wordlike(segment) for segment in segments):
        # Word shape is borne by genuinely wordlike segments only
        # (see _segment_bears): a tech piece, a true year segment,
        # a lowercase identifier shape, or a letter run of five or
        # more wordlike letters. The bearing segments must also
        # carry at least a third of the slug's letters and digits.
        # Below that
        # share the slug is a fragmented token with a word glued
        # on, not a word slug: REPORT-QZX-KMW-JVB-NDF carries
        # REPORT as exactly a third and survives, while
        # REPORT-QZX-KMW-JVB-NDF-GTY and QZA-KMW-JVB-NDF-GTY mask.
        # XML-HTTP-REQUEST-API is borne by REQUEST and its tech
        # pieces, and annual-report-2024 by its words and year.
        total = sum(_segment_weight(segment) for segment in segments)
        bearing = sum(
            _segment_weight(segment)
            for segment in segments
            if _segment_bears(segment)
        )
        return total > 0 and bearing * 3 >= total
    runs = _LETTER_OR_DIGIT_RUN.findall(text)
    if len(runs) - 1 >= 4:
        return False
    return all(_letter_run_is_wordlike(run) for run in runs if run.isalpha())


def _is_digit_only_shaped(text: str) -> bool:
    """True for numeric text (card/IBAN/serial-shaped).

    At least 20 digits with at most three letters, or at least 18
    digits with at most two letters in a token of 20 or more
    characters. Word-plus-number identifiers with more letters stay
    word-shaped territory and are judged by the other rules.
    """
    digits = letters = 0
    for char in text:
        if "0" <= char <= "9":
            digits += 1
        elif "A" <= char <= "Z" or "a" <= char <= "z":
            letters += 1
        elif char not in "_-":
            return False
    return (digits >= 20 and letters <= 3) or (
        digits >= 18 and letters <= 2 and len(text) >= 20
    )


def _credential_shape_core(
    text: str,
    *,
    allow_underscore_rule: bool,
    word_shaped: bool | None = None,
    include_mixed15: bool = True,
) -> bool:
    """Character-count rules for one separator-free token.

    The mixed-case, hex, underscore and case-transition rules are
    FIX-R2-02's. FIX-R2-02b adds: numeric tokens (at least 20
    digits with at most three letters, or at least 18 digits with
    at most two letters in 20 or more characters); single-case
    tokens that are not word-shaped (uppercase from 16 characters,
    lowercase from 20, each with at least three letters), which
    cover the classic uppercase-alphanumeric and random lowercase
    key shapes while word-shaped slugs and word+year tokens
    survive.
    """
    upper = lower = digits = transitions = 0
    all_hex = True
    has_underscore = False
    previous_case = None
    for char in text:
        if "A" <= char <= "Z":
            upper += 1
            case = "upper"
        elif "a" <= char <= "z":
            lower += 1
            case = "lower"
        else:
            case = None
            if "0" <= char <= "9":
                digits += 1
            elif char == "_":
                has_underscore = True
            elif char != "-":
                return False
        if case is not None and previous_case is not None and case != previous_case:
            transitions += 1
        previous_case = case
        all_hex = all_hex and char in _HEX_DIGITS

    length = len(text)
    letters = upper + lower
    if (digits >= 20 and letters <= 3) or (
        digits >= 18 and letters <= 2 and length >= 20
    ):
        return True
    # A credential-shaped same-class run embedded in a larger
    # token (a word prefix glued to an uppercase run, a long digit
    # run after a word) counts on its own, unless the caller has
    # already judged the separator pieces word-shaped (dotted
    # filenames join into one long run mechanically).
    for run in re.findall(r"[A-Z]+|[a-z]+|[0-9]+", text) if not word_shaped else ():
        if run.isdigit():
            if len(run) >= 20:
                return True
        elif len(run) >= (16 if run.isupper() else 20) and not _is_word_shaped(run):
            return True
    if (
        (length >= 16 and upper >= 2 and lower >= 2 and digits >= 2)
        or (length >= 20 and upper and lower and digits)
        or (allow_underscore_rule and length >= 16 and digits and upper and has_underscore)
        or (length >= 24 and all_hex and digits and letters)
        or (length >= 32 and digits and letters)
        or (length >= 24 and not digits and transitions >= 8 and not word_shaped)
        or (
            include_mixed15
            and allow_underscore_rule
            and length >= 15
            and upper >= 3
            and lower >= 3
            and digits >= 3
        )
    ):
        return True
    return _single_case_shaped(text, upper, lower, digits, word_shaped=word_shaped)


def _single_case_shaped(
    text: str, upper: int, lower: int, digits: int, *, word_shaped: bool | None = None
) -> bool:
    """Single-case rules: non-word-shaped uppercase from 16 chars
    and lowercase from 20 chars, each with at least three letters.
    Word-shaped tokens survive."""
    letters = upper + lower
    if letters < 3 or (upper and lower):
        return False
    if len(text) < (16 if upper else 20):
        return False
    if word_shaped is None:
        word_shaped = _is_word_shaped(text)
    return not word_shaped


def _joined_is_word_shaped(pieces: list[str], joined: str) -> bool:
    """Word-shape for separator-joined pieces.

    Every piece must read as words on its own (so dotted filenames
    such as html.css.xml.http stay word-shaped even though joining
    them creates a long consonant run; short pure-letter pieces
    such as http or xlsx count as words, digit pieces count only
    up to four digits, and a two-letter uppercase pure-letter piece
    needs a vowel or y, while lowercase two-letter pieces are
    locale codes and short words), and the joined form must not
    interleave letters and digits more than three times when a
    pure digit piece has four digits or the pure digit pieces
    total twelve or more digits (short version-style digit groups
    such as rfc9110.section.15.5.1.1.1.1.1 and chapter numbers such
    as chapter.100.section.200 stay word-shaped).
    """
    total_digits = 0
    longest_digit_piece = 0
    for piece in pieces:
        if not piece:
            continue
        if piece.isdigit():
            if len(piece) > 4:
                return False
            total_digits += len(piece)
            # Year-shaped pieces (1900-2099) do not trigger the
            # alternation cap on their own: chapter.2024.section.2025
            # is a filename, while the twelve-digit total still
            # catches serial groupings built from years.
            if not (len(piece) == 4 and piece[:2] in ("19", "20")):
                longest_digit_piece = max(longest_digit_piece, len(piece))
            continue
        if piece.isalpha() and len(piece) <= 6:
            if (
                len(piece) <= 2
                and piece.isupper()
                and not any(char in _SHAPE_VOWELS or char in "yY" for char in piece)
            ):
                return False
            continue
        if not _is_word_shaped(piece):
            return False
    # A separator stack is a fragmented token, not a dotted
    # filename, unless genuinely wordlike pieces (see
    # _segment_bears: a tech piece, a true year, a lowercase
    # identifier shape, or a run of five or more wordlike
    # letters; a vowel or y in a piece of four or fewer letters
    # does not bear) carry at least a third of the stack's
    # letters and digits. The bearing-share check applies to
    # every stack of three or more pieces totalling at least
    # sixteen letters and digits, and to all-short pure-letter
    # stacks of any size, so one long word or digit piece cannot
    # exempt a fragment stack: QZA.KMW.JVB.NDF.GTY carries
    # nothing and masks, QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html
    # is borne only by reference (nine of thirty-three) and
    # masks, and QZA.KMW.JVB.NDF.2024.GTYA is borne only by its
    # year (four of twenty) and masks, while
    # html.css.xml.http.reference.html is borne by reference and
    # its tech pieces. Version-style stacks below sixteen letters
    # and digits (1.2.3) stay exempt.
    nonempty = [piece for piece in pieces if piece]
    if nonempty and (
        all(piece.isalpha() and len(piece) <= 6 for piece in nonempty)
        or (
            len(nonempty) >= 3
            and sum(_segment_weight(piece) for piece in nonempty) >= 16
        )
    ):
        # A trailing filename extension does not bear the stack:
        # QZA.KMW.JVB.NDF.GTY.html is still a fragmented token.
        bearing_pieces = (
            nonempty[:-1]
            if len(nonempty) >= 3 and nonempty[-1].lower() in _TECH_PIECES
            else nonempty
        )
        total = sum(_segment_weight(piece) for piece in bearing_pieces)
        bearing = sum(
            _segment_weight(piece)
            for piece in bearing_pieces
            if _segment_bears(piece)
        )
        if bearing * 3 < total:
            return False
    kinds = [
        "L" if run.isalpha() else "D" for run in _LETTER_OR_DIGIT_RUN.findall(joined)
    ]
    transitions = sum(1 for before, after in zip(kinds, kinds[1:]) if before != after)
    return transitions <= 3 or (longest_digit_piece < 4 and total_digits < 12)


def _is_credential_shaped(text: str, *, include_mixed15: bool = True) -> bool:
    """Check the character counts of a decoded token.

    NFKC folding runs first, so fullwidth and mathematical
    alphanumeric spellings judge like their ASCII forms in every
    position (FIX-R2-02b). Separator-bearing tokens mask when any
    piece is credential-shaped, when the joined pieces are numeric
    or single-case shaped (a single-case token split by one dot
    masks like its unseparated spelling), when the joined pieces
    meet the underscore rule (an uppercase underscore token split by
    one separator still masks, as its unseparated spelling does),
    or when at least 24 joined characters meet a core rule; the
    15-character mixed rule applies only without separators, as
    before.
    """
    text = text.rstrip(".")
    if len(text) < 12 and text.isascii():
        return False
    pieces: list[str] = []
    current: list[str] = []
    separators = 0
    folded_length = 0
    for char in text:
        if char == "=":
            return False
        # Fold per character so an NFKC-folded equals sign stays a
        # boundary instead of suppressing the check like ASCII "=".
        folded = char if char.isascii() else unicodedata.normalize("NFKC", char)
        for folded_char in folded:
            folded_length += 1
            if (
                "A" <= folded_char <= "Z"
                or "a" <= folded_char <= "z"
                or "0" <= folded_char <= "9"
                or folded_char in "_-"
            ):
                current.append(folded_char)
            else:
                separators += 1
                pieces.append("".join(current))
                current = []
    if folded_length < 12:
        return False
    if not separators:
        text = "".join(current)
    if not separators:
        return _credential_shape_core(
            text, allow_underscore_rule=True, include_mixed15=include_mixed15
        )
    pieces.append("".join(current))
    if any(
        len(piece) >= 12
        and _credential_shape_core(
            piece, allow_underscore_rule=True, include_mixed15=include_mixed15
        )
        for piece in pieces
    ):
        return True
    joined = "".join(pieces)
    if _is_digit_only_shaped(joined):
        return True
    upper = sum("A" <= char <= "Z" for char in joined)
    lower = sum("a" <= char <= "z" for char in joined)
    digits = sum("0" <= char <= "9" for char in joined)
    joined_word_shaped = _joined_is_word_shaped(pieces, joined)
    if _single_case_shaped(
        joined, upper, lower, digits, word_shaped=joined_word_shaped
    ):
        return True
    if (
        len(joined) >= 16
        and "_" in joined
        and any("A" <= char <= "Z" for char in joined)
        and any("0" <= char <= "9" for char in joined)
    ):
        return True
    nonempty = [piece for piece in pieces if piece]
    if (
        len(nonempty) >= 2
        and all(len(piece) <= 6 for piece in nonempty)
        and len(joined) >= 15
        and (
            _credential_shape_core(
                joined,
                allow_underscore_rule=True,
                word_shaped=joined_word_shaped,
                include_mixed15=include_mixed15,
            )
            or (
                # A fragmented stack whose joined form is not
                # word-shaped masks from 15 uppercase letters (one
                # below the unseparated uppercase threshold) or 20
                # lowercase letters: the fragmentation itself is
                # the random shape, and a trailing filename
                # extension does not dilute it.
                not joined_word_shaped
                and (upper >= 15 or lower >= 20)
            )
        )
    ):
        # License-style fragmentation: many short pieces whose joined
        # form is credential-shaped mask even below 24 joined chars.
        return True
    if len(joined) < 24:
        return False
    return _credential_shape_core(
        joined, allow_underscore_rule=False, word_shaped=joined_word_shaped
    )


def _path_has_credential_shape(decoded: str) -> bool:
    """Check a path atom and any additional segments exposed by decoding."""
    if not decoded.isascii():
        # Compatibility characters can expand a segment past the
        # length guard (the ffi ligature becomes three letters), so
        # the guard measures the NFKC-folded length. The shape check
        # folds per character itself, so the text stays unfolded
        # here (a folded "=" must not suppress the check).
        if len(unicodedata.normalize("NFKC", decoded)) < 15:
            return False
        decoded = "".join(char for char in decoded if not _is_format_char(char))
    elif len(decoded) < 15:
        return False
    # Ignore prose punctuation for classification while preserving the raw path.
    body = decoded.rstrip(".,;:!?")
    if _is_credential_shaped(body):
        return True
    return "/" in body and any(
        _is_credential_shaped(part.rstrip(".,;:!?")) for part in body.split("/")
    )


def _contains_inner_assignment(text: str, budget: int = _MAX_DECODE_ROUNDS) -> bool:
    """True when any decode view carries assignment structure anywhere.

    Scans every position (not just the first partition): equals and
    colon assignments, JSON members at any nesting or member order,
    bearer prose on every view, and the InfluxDB u/p pair. Any inner
    assignment counts -- there is no inner-allowlist passthrough --
    and a credential-substring inner name counts even if a future
    shape slipped past the separator scan. Residual encoding after
    the shared budget counts as structure (fail closed, FIX-R1-04e).
    """
    views = _decode_views(text, budget)
    if _residual_encoding(views, budget):
        return True
    for view in views:
        if _BEARER_TEXT.search(view):
            return True
        if _JSON_MEMBER_NAME.search(view):
            return True
        if _INNER_ASSIGNMENT_NAME.search(view):
            # Any inner assignment counts, credential-named or not:
            # there is no inner-allowlist passthrough. The u/p pair
            # is covered by the same rule (each half is an inner
            # assignment).
            return True
    return False


def _value_is_clean_public(
    value: str, exact_name: str, budget: int = _MAX_DECODE_ROUNDS
) -> bool:
    """Strict passthrough gate for an allowlisted value (FIX-R1-04d).

    The fully decoded value must match ^[A-Za-z0-9._-]{1,64}$, no
    decode level may introduce a separator, bearer/inner-assignment
    checks run on every view, numeric names must stay numeric, and
    the value must not be path-like. Credential-shaped values also
    mask unless their public names are exempt from that check.
    The decode budget is the atom's shared remaining budget
    (FIX-R1-04e): residual % after it fails closed.
    """
    if not value:
        return True
    views = _decode_views(value, budget)
    if _residual_encoding(views, budget):
        return False
    fully = views[-1]
    for view in views:
        if _BEARER_TEXT.search(view):
            return False
    for view in views[1:]:
        if any(sep in view for sep in _ASSIGNMENT_SEPARATORS):
            return False
    if any(sep in value for sep in "=&;?#:\"'{}[]<>\\/| \t\r\n"):
        return False
    if _contains_inner_assignment(value, budget):
        return False
    if not _PUBLIC_VALUE_SHAPE.fullmatch(fully):
        return False
    if exact_name in _NUMERIC_PUBLIC_PARAMETERS and not _NUMERIC_VALUE.fullmatch(fully):
        return False
    if exact_name not in _PUBLIC_CREDENTIAL_SHAPE_EXEMPTIONS and _is_credential_shaped(fully):
        return False
    if _is_path_like_url_value(fully):
        return False
    return True


def _sanitize_parameter_value(
    decoded_name: str, value: str, depth: int, budget: int = _MAX_DECODE_ROUNDS
) -> str | None:
    """Apply default-deny plus the strict gate to one parameter value.

    Only exact allowlisted public names keep their value, and then
    only when _value_is_clean_public passes on every decode view
    under the shared budget. Numeric public names (page, year, ...)
    additionally require a numeric-looking fully decoded value.
    """
    if not value:
        return value
    exact = _fully_decoded(decoded_name, budget).lower()
    if exact not in _PUBLIC_PARAMETER_NAMES:
        return _REDACTED_PATH
    if not _value_is_clean_public(value, exact, budget):
        return _REDACTED_PATH
    return value


def _encoded_assignment_redaction(decoded_name: str) -> str | None:
    """Validate an assignment hidden behind an encoded equals sign.

    Compatibility shim on an already-decoded atom: returns the
    redacted replacement, or None to keep the atom as written (every
    recovered assignment is exact-public with a clean value, or no
    assignment is present). There is no blind keep for public bases:
    the recovered right-hand side passes the same checks as a literal
    pair (FIX-R1-04d).
    """
    fully = _fully_decoded(decoded_name)
    if "=" not in fully:
        return None
    sanitized = _sanitize_atom(fully, 0)
    if sanitized == fully:
        return None
    return sanitized


def _sanitize_atom(atom: str, depth: int, budget: int = _MAX_DECODE_ROUNDS) -> str | None:
    """Validate one query/fragment/matrix atom on its decoded views.

    One assignment-validation path for literal "=", encoded "%3D",
    double-encoded "%253D", colon and JSON forms. Returns the atom as
    written when clean (original spelling preserved), a
    name=[redacted-path] pair when only the value must mask, the bare
    marker when the whole pair including the name must mask, or None
    for structural ambiguity the caller fails closed on.

    FIX-R1-04e: the atom validates at the first decode view exposing
    "=" under one shared budget. Decoded &/; peers promote to peer
    boundaries only when present at that same view and every peer
    passes under the remaining budget; a peer delimiter that appears
    only at a deeper view is inner structure inside the right-hand
    side and masks it, exactly like the literal spelling. Residual %
    after the budget fails closed.
    """
    if not atom:
        return atom
    views = _decode_views(atom, budget)
    expose = next((index for index, view in enumerate(views) if "=" in view), None)
    if expose == 0:
        raw_name, equals, raw_value = atom.partition("=")
        if "://" in raw_name:
            return None
        name_views = _decode_views(raw_name, budget)
        if _residual_encoding(name_views, budget):
            return _REDACTED_PATH
        decoded_name = name_views[-1]
        if "://" in decoded_name:
            return None
        if any(sep in decoded_name for sep in _ASSIGNMENT_SEPARATORS):
            return _REDACTED_PATH
        if not _NAME_SHAPE.fullmatch(decoded_name):
            return _REDACTED_PATH
        exact = decoded_name.lower()
        if exact not in _PUBLIC_PARAMETER_NAMES and (
            _is_opaque_name(decoded_name) or _is_credential_shaped(decoded_name)
        ):
            return _REDACTED_PATH
        sanitized = _sanitize_parameter_value(decoded_name, raw_value, depth, budget)
        if sanitized is None:
            return None
        return raw_name + equals + sanitized
    if expose is not None:
        # Encoded assignment(s): validate the peers visible at the
        # first exposing view, each under the remaining budget. Keep
        # the original encoded spelling only when every peer is clean.
        remaining = budget - expose
        first_base = None
        for sub in re.split(r"[&;]", views[expose]):
            base, sub_equals, rhs = sub.partition("=")
            if first_base is None:
                first_base = base
            if not sub_equals:
                first_base = None
                break
            base_views = _decode_views(base, remaining)
            if _residual_encoding(base_views, remaining):
                first_base = None
                break
            decoded_base = base_views[-1]
            if any(sep in decoded_base for sep in _ASSIGNMENT_SEPARATORS):
                first_base = None
                break
            exact = decoded_base.lower()
            if (
                not _NAME_SHAPE.fullmatch(decoded_base)
                or _is_opaque_name(decoded_base)
                or (exact not in _PUBLIC_PARAMETER_NAMES and _is_credential_shaped(decoded_base))
            ):
                first_base = None
                break
            if exact not in _PUBLIC_PARAMETER_NAMES:
                break
            if rhs and not _value_is_clean_public(rhs, exact, remaining):
                break
        else:
            return atom
        if first_base and _NAME_SHAPE.fullmatch(first_base) and not _is_opaque_name(first_base):
            return first_base + "=" + _REDACTED_PATH
        return _REDACTED_PATH
    # Bare flag / name-only atom: no separate value, but the name
    # itself must not carry a secret or assignment structure. A
    # scheme in a bare atom is composite-URL ambiguity: fail closed.
    if _residual_encoding(views, budget):
        return _REDACTED_PATH
    decoded_atom = views[-1]
    if "://" in atom or "://" in decoded_atom:
        return None
    if any(sep in decoded_atom for sep in _ASSIGNMENT_SEPARATORS):
        return _REDACTED_PATH
    if not _NAME_SHAPE.fullmatch(decoded_atom):
        return _REDACTED_PATH
    if _is_opaque_name(decoded_atom, bare=True) or _is_credential_shaped(decoded_atom):
        return _REDACTED_PATH
    return atom


def _sanitize_url_parameters(query: str, depth: int) -> str | None:
    parameters = _URL_PARAMETER_SEPARATORS.split(query)
    for index in range(0, len(parameters), 2):
        sanitized = _sanitize_atom(parameters[index], depth)
        if sanitized is None:
            return None
        parameters[index] = sanitized
    return "".join(parameters)


def _credential_colon_name(text: str) -> bool:
    """True when text carries a colon assignment with a credential name."""
    return ":" in text and any(
        _is_credential_parameter(match.group(1))
        for match in re.finditer(r"([A-Za-z0-9][A-Za-z0-9._~-]*):", text)
    )


def _sanitize_path_segment(atom: str, depth: int) -> str | None:
    """Validate one path segment for assignment structure on decoded views.

    Equals assignments go through _sanitize_atom. A segment whose
    decoded form carries ; matrix structure or a credential colon
    assignment (``x%3Bticket%3A...``, ``token:...``) masks whole when
    any recovered sub-assignment is not clean; clean decoded matrix
    structure (``x%3Blang%3Den``) keeps its original spelling.
    Bare segments also mask when their decoded text is credential-shaped.
    A segment whose decoding has not stabilized within the shared
    budget masks whole (FIX-R2-02b), so encodings deeper than three
    rounds fail closed in path position like they do in values.
    """
    if _path_residual_encoding(atom):
        return _REDACTED_PATH
    decoded = _fully_decoded(atom, plus_as_space=False)
    if ";" in decoded:
        # Decoded matrix structure (only reachable through encoding;
        # literal ";" splits earlier). The ";" promotes to a matrix
        # boundary only when it appears no later than the first
        # decode view exposing "=", matching the shared-budget peer
        # rule for atoms; a ";" exposed only deeper is inner
        # structure inside an assignment value and the atom path
        # decides. At the boundary, judge the whole segment's shape
        # first so a token split by an encoded ";" still masks,
        # then validate each recovered sub-atom exactly like a
        # literal matrix atom, bare flags included.
        views = _decode_views(atom, plus_as_space=False)
        expose_eq = next((i for i, view in enumerate(views) if "=" in view), None)
        expose_semi = next((i for i, view in enumerate(views) if ";" in view), None)
        if expose_eq is None or expose_semi == expose_eq:
            if _path_has_credential_shape(decoded):
                return _REDACTED_PATH
            # Split at the boundary view, not the fully decoded
            # text: a ";" exposed only deeper stays inside the
            # sub-atom it belongs to and cannot promote a deeper
            # suffix into a new (possibly exempt) parameter.
            remaining = _MAX_DECODE_ROUNDS - expose_semi
            for sub in views[expose_semi].split(";"):
                decoded_sub = _fully_decoded(sub, remaining, plus_as_space=False)
                if "=" in decoded_sub or ":" in decoded_sub:
                    if _sanitize_atom(sub, depth, remaining) != sub:
                        return _REDACTED_PATH
                elif (
                    _credential_colon_name(decoded_sub)
                    or _is_opaque_name(decoded_sub, bare=True)
                    or _path_has_credential_shape(decoded_sub)
                ):
                    # Bare recovered flags get the bare-segment
                    # checks (the shape check judges pieces across
                    # decoded spaces), matching the literal spelling.
                    return _REDACTED_PATH
            return atom
    if "=" in decoded:
        return _sanitize_atom(atom, depth)
    if "?" in decoded or "#" in decoded:
        # An encoded query or fragment boundary inside a segment:
        # the tail gets the bare-tail checks (opaque names use the
        # lower bare threshold), matching recognition on decoded
        # views.
        tail = re.split(r"[?#]", decoded, maxsplit=1)[1]
        tail_name = tail.partition("=")[0]
        if tail and (
            _is_opaque_name(tail, bare=True)
            or _is_credential_shaped(tail)
            or _is_opaque_name(tail_name, bare=True)
            or _is_credential_shaped(tail_name)
            or (":" in tail and _sanitize_atom(tail, depth) != tail)
        ):
            return _REDACTED_PATH
    if _credential_colon_name(decoded) or _path_has_credential_shape(decoded):
        return _REDACTED_PATH
    return atom


def _sanitize_url_path(path: str, depth: int) -> str | None:
    """Apply parameter redaction to ;-separated matrix parameters in a path.

    Matrix parameters (``/app/page;jsessionid=...``) and assignment-shaped
    path segments (``/method/access_token=...``) get the same
    validation as query parameters on their decoded views, including
    encoded assignments (FIX-R1-04e: decoded ; and credential colon
    structure counts too). Bare credential-shaped segments mask, and
    allowlisted matrix parameters such as ``;lang=en`` keep clean values.
    """
    fully = _fully_decoded(path)
    segments = path.split("/")
    # NFKC can expand a short raw path past the shape threshold
    # (ligatures), so the length shortcut measures the folded path.
    folded_length = len(path) if path.isascii() else len(unicodedata.normalize("NFKC", path))
    if (
        "=" not in fully and ";" not in fully
        and "?" not in fully and "#" not in fully
        and not _credential_colon_name(fully)
        and not any(_path_residual_encoding(segment) for segment in segments if "%" in segment)
        and (
            folded_length < 15
            or not any(
                _path_has_credential_shape(
                    _fully_decoded(segment, plus_as_space=False) if "%" in segment else segment
                )
                for segment in segments
            )
        )
    ):
        return path
    parts = _PATH_SEPARATORS.split(path)
    for index in range(0, len(parts), 2):
        atom = parts[index]
        if not atom:
            continue
        separator = parts[index - 1] if index else ""
        if separator == ";":
            decoded = _fully_decoded(atom, plus_as_space=False)
            if "=" not in decoded and ":" not in decoded:
                # Bare matrix flags get the bare-segment checks,
                # matching flags recovered from encoded boundaries;
                # residual encoding past the budget masks whole.
                sanitized = (
                    _REDACTED_PATH
                    if (
                        _path_residual_encoding(atom)
                        or _credential_colon_name(decoded)
                        or _is_opaque_name(decoded, bare=True)
                        or _path_has_credential_shape(decoded)
                    )
                    else atom
                )
            else:
                sanitized = (
                    _REDACTED_PATH if _path_has_credential_shape(decoded) else _sanitize_atom(atom, depth)
                )
        else:
            sanitized = _sanitize_path_segment(atom, depth)
        if sanitized is None:
            return None
        parts[index] = sanitized
    return "".join(parts)


def _host_label_is_credential_shaped(label: str) -> bool:
    """True when a host label carries credential-shaped text.

    Judged on the format-stripped label and on its pieces, so an
    equals sign or zero-width characters inside a label cannot
    suppress the check. Word-shaped labels (annual-report-2024)
    survive even when the opacity rule alone would flag them.
    """
    decoded = _fully_decoded(label, plus_as_space=False)
    cleaned = unicodedata.normalize(
        "NFKC", "".join(char for char in decoded if not _is_format_char(char))
    )
    if _is_credential_shaped(cleaned):
        return True
    if _is_opaque_name(cleaned, bare=True) and not _is_word_shaped(cleaned):
        return True
    pieces = [piece for piece in re.split(r"[^A-Za-z0-9_-]+", cleaned) if piece]
    if any(
        _is_credential_shaped(piece)
        or (_is_opaque_name(piece, bare=True) and not _is_word_shaped(piece))
        for piece in pieces
    ):
        return True
    # The joined pieces count too: an equals sign splitting a
    # token into two sub-threshold halves cannot hide the whole.
    joined = "".join(pieces)
    if _is_credential_shaped(joined) or (
        _is_opaque_name(joined, bare=True) and not _is_word_shaped(joined)
    ):
        return True
    # A credential-shaped run embedded in a larger label (a word
    # prefix glued to a token, digits trailing a word in a zone
    # identifier) counts as well.
    return any(
        _is_credential_shaped(run)
        for run in re.findall(r"[A-Z]+|[a-z]+|[0-9]+", joined)
    )


def _port_is_valid(port: str) -> bool:
    """Empty, or at most five ASCII digits forming a port <= 65535.

    The length bound rejects zero-padded and oversized spellings
    before int() sees them (a several-thousand-digit port would
    otherwise raise past Python's conversion limit).
    """
    return port == "" or (
        len(port) <= 5 and port.isascii() and port.isdigit() and int(port) <= 65535
    )


def _sanitize_authority_host(authority: str, depth: int) -> str | None:
    """Validate an authority's host part; None fails closed.

    Bracketed hosts must be IP literals (a scope identifier must
    not be credential-shaped), ports must be canonical, and
    credential-shaped host labels mask to "redacted" at every
    depth; nested redirect hosts (depth > 0) additionally redact
    subdomain prefixes. A trailing DNS dot survives.
    """
    if authority.startswith("["):
        closing = authority.find("]")
        if closing == -1:
            return None
        inside = authority[1:closing]
        if re.fullmatch(r"v[0-9A-Fa-f]+\.[A-Za-z0-9\-._~!$&'()*+,;=:]+", inside):
            # IPvFuture literal: version and suffix are free text
            # and get the host-label shape check as a whole; a
            # decoded structural character other than ";" (which
            # the grammar allows) fails closed, and assignment
            # text in the suffix validates like matrix text.
            decoded_inside = _fully_decoded(inside, plus_as_space=False)
            if any(char in decoded_inside for char in "/?#\\"):
                return None
            if _host_label_is_credential_shaped(inside):
                return None
            suffix = decoded_inside.split(".", 1)[1]
            for sub_index, sub in enumerate(suffix.split(";")):
                if "=" in sub and _sanitize_atom(sub, depth) != sub:
                    return None
                if ":" in sub:
                    # A colon in the first suffix atom is ordinary
                    # IPvFuture punctuation unless its name is
                    # credential-shaped; after a semicolon it is
                    # matrix assignment syntax.
                    colon_name = sub.partition(":")[0]
                    if (
                        sub_index
                        or _is_credential_parameter(colon_name)
                        or _is_opaque_name(colon_name, bare=True)
                        or _is_credential_shaped(colon_name)
                    ) and _sanitize_atom(sub, depth) != sub:
                        return None
            port_part = authority[closing + 1:]
            if port_part and (
                not port_part.startswith(":") or not _port_is_valid(port_part[1:])
            ):
                return None
            return authority
        address, scope_mark, scope = inside.partition("%")
        if scope_mark:
            # Zone identifiers arrive percent-encoded (%25eth0) in
            # URLs; judge the fully decoded scope text, and reject
            # an empty zone.
            scope = (
                scope[2:]
                if scope.startswith("25")
                else _fully_decoded("%" + scope, plus_as_space=False)
            )
            scope = _fully_decoded(scope, plus_as_space=False)
            if (
                not scope
                or any(char in scope for char in "/;?#\\")
                or _host_label_is_credential_shaped(scope)
                or (
                    ("=" in scope or ":" in scope)
                    and _sanitize_atom(scope, depth) != scope
                )
            ):
                return None
        try:
            parsed_address = ip_address(address)
        except ValueError:
            return None
        if not isinstance(parsed_address, IPv6Address):
            # Brackets carry IPv6 literals only; a bracketed IPv4
            # address is malformed URL syntax.
            return None
        port_part = authority[closing + 1:]
        if port_part:
            if not port_part.startswith(":") or not _port_is_valid(port_part[1:]):
                return None
        return authority
    if any(
        char in _fully_decoded(authority, plus_as_space=False) for char in "/;?#\\"
    ):
        # Decoded structural characters inside an authority expose
        # path or matrix text that host checks alone cannot judge.
        return None
    host, colon, port = authority.partition(":")
    if colon and not _port_is_valid(port):
        return None
    # A percent-encoded colon exposes a port the raw spelling
    # hides; the decoded authority may carry at most one colon,
    # and its port must validate the same way.
    decoded_authority = _fully_decoded(authority, plus_as_space=False)
    if decoded_authority.count(":") > 1:
        return None
    decoded_host, decoded_colon, decoded_port = decoded_authority.rpartition(":")
    if decoded_colon and (not decoded_host or not _port_is_valid(decoded_port)):
        return None
    trailing_dot = host.endswith(".")
    labels = host.rstrip(".").split(".")
    if depth and len(labels) > 2 and not labels[-1].isdigit():
        # Nested redirect hosts can echo private identifiers in subdomains.
        labels = ["redacted", *labels[-2:]]
    else:
        labels = [
            "redacted" if _host_label_is_credential_shaped(label) else label
            for label in labels
        ]
    return ".".join(labels) + ("." if trailing_dot else "") + (colon + port if colon else "")


def _preserve_web_url(token: str, depth: int = 0) -> str | None:
    url = token
    wrappers = 0
    opening = url[:1]
    while opening in _TOKEN_WRAPPERS and url.endswith(_TOKEN_WRAPPERS[opening]):
        url = url[1:-1]
        wrappers += 1
        opening = url[:1]

    prefix = _WEB_URL_PREFIX.match(url)
    if prefix is None:
        return None
    # Slice the original URL to keep the spelling and delimiters of parameters
    # that survive inspection, including repeated keys and empty values.
    before_fragment, hash_mark, fragment = url.partition("#")
    base, question_mark, query = before_fragment.partition("?")
    authority_start = prefix.end()
    if "\\" in base or "://" in base[authority_start:]:
        return None
    try:
        # Port validation runs in _sanitize_authority_host after
        # encoded-userinfo recovery, so a port-shaped suffix inside
        # encoded userinfo (user:pass%40host) recovers instead of
        # failing as an invalid port.
        parsed = urlsplit(base)
    except ValueError:
        return None
    if not parsed.hostname:
        return None

    _, separator, authority = parsed.netloc.rpartition("@")
    decoded_netloc = _fully_decoded(parsed.netloc, plus_as_space=False)
    if (
        "@" in decoded_netloc
        and "[" in decoded_netloc.split("@")[0]
        and any(char in decoded_netloc for char in "/;?#\\")
    ):
        # A bracketed prefix in userinfo position carrying decoded
        # structural text fails closed before userinfo recovery
        # can discard it; a valid bracketed host after the "@" is
        # judged by the authority host checks instead.
        return None
    if _path_residual_encoding(parsed.netloc):
        # Encodings deeper than the budget in the authority fail
        # closed, like path segments: a fourth round could expose
        # a userinfo delimiter the budget-limited views hide.
        return None
    if "@" in _fully_decoded(authority):
        # Encoded userinfo (user%3Apass%40host, or a second encoded
        # delimiter behind a literal one): the decoded authority
        # carries a userinfo delimiter the raw spelling hides. Mask
        # it like literal userinfo; an empty decoded host fails closed.
        decoded_host = _fully_decoded(authority).rpartition("@")[2]
        if not decoded_host:
            return None
        authority = decoded_host
        separator = "@"
    authority = _sanitize_authority_host(authority, depth)
    if authority is None:
        return None
    if separator:
        authority = "redacted@" + authority
    sanitized_path = _sanitize_url_path(base[authority_start + len(parsed.netloc):], depth)
    if sanitized_path is None:
        return None
    base = base[:authority_start] + authority + sanitized_path

    sanitized_query = _sanitize_url_parameters(query, depth)
    if sanitized_query is None:
        return None
    fragment = _sanitize_fragment(fragment, depth)
    if fragment is None:
        return None
    suffix_start = len(token) - wrappers
    return (
        token[:wrappers] + base + question_mark + sanitized_query
        + hash_mark + fragment + token[suffix_start:]
    )


def _sanitize_fragment(fragment: str, depth: int) -> str | None:
    """Validate a URL fragment: query-style parameters or a bare anchor."""
    if "://" in fragment and _COMPOSITE_SEPARATORS.search(fragment):
        return None
    fully_fragment = _fully_decoded(fragment)
    if _is_path_like_url_value(fully_fragment):
        return _REDACTED_PATH
    if any(sep in fully_fragment for sep in ("=", "&", ";")):
        # Query-style fragment: parameters may sit on either side of a "?"
        # (OAuth callbacks use both "#access_token=..." and "#cb?...").
        # Encoded assignments count too: matching runs on decoded views.
        parts = _FRAGMENT_SEPARATORS.split(fragment)
        for index in range(0, len(parts), 2):
            sanitized_part = _sanitize_url_parameters(parts[index], depth)
            if sanitized_part is None:
                return None
            parts[index] = sanitized_part
        return "".join(parts)
    if fragment and (
        _is_opaque_name(fully_fragment, bare=True)
        or _is_credential_shaped(fully_fragment)
        or not _NAME_SHAPE.fullmatch(fully_fragment)
    ):
        # Name-position secret in a bare fragment (one-click links):
        # ordinary anchors (section, Chapter1) keep; opaque tokens mask.
        return _REDACTED_PATH
    return fragment


def _unwrap_token(token: str) -> tuple[str, int]:
    """Strip matched wrapper pairs; return (core, wrapper_count)."""
    core = token
    wrappers = 0
    opening = core[:1]
    while opening in _TOKEN_WRAPPERS and core.endswith(_TOKEN_WRAPPERS[opening]):
        core = core[1:-1]
        wrappers += 1
        opening = core[:1]
    return core, wrappers


def _is_host_like(segment: str) -> bool:
    """True for a hostname-shaped first path segment (example.test)."""
    if not segment or len(segment) > 253 or "." not in segment:
        return False
    labels = segment.rstrip(".").split(".")
    if len(labels) < 2 or not labels[-1].isalpha() or len(labels[-1]) < 2:
        return False
    return all(_HOST_LABEL.fullmatch(label) for label in labels)


def _is_bare_query(text: str) -> bool:
    head, separator, tail = text.partition("&")
    return bool(separator and "=" in head and "=" in tail and not any(c in head for c in "/:?#"))


def _is_url_recognized(token: str) -> bool:
    """Structural URL/parameter recognition for a free-text token (FIX-R1-04e).

    A token gets URL/parameter treatment when ANY of: generic scheme
    syntax with scheme length >= 2 (a one-letter scheme is a drive
    prefix); it contains ://; it starts with ? or #; it contains ?/#
    with assignment structure, a host-like head, or an opaque or
    credential-shaped bare fragment/query tail; or it carries
    ;name=value matrix structure or a credential-shaped bare matrix
    flag. Matching runs on decoded views so encoded delimiters count.
    """
    core, _ = _unwrap_token(token)
    if not core:
        return False
    scheme = _SCHEME.match(core)
    if scheme is not None and len(scheme.group(1)) >= 2 and core[scheme.end():]:
        return True
    if "://" in core:
        return True
    if core[:1] in ("?", "#"):
        return True
    decoded = _fully_decoded(core)
    if _is_bare_query(decoded):
        return True
    if decoded.startswith("//") and (
        decoded[2:].startswith("[")
        or _is_host_like(decoded[2:].split("/")[0].split(":")[0])
    ):
        return True
    if ";" in decoded:
        matrix_head, _, matrix_tail = decoded.partition(";")
        if (
            "=" in matrix_tail
            or ":" in matrix_tail
            or _is_opaque_name(matrix_tail, bare=True)
            or _is_credential_shaped(matrix_tail)
            or _path_has_credential_shape(matrix_head)
        ):
            return True
    if "/" in decoded:
        # A path-only reference whose segments carry credential
        # shape (guide/XKQP...) is a reference, not prose. The
        # 15-character mixed rule alone does not recognize a
        # path-only token: slash-attached prose pairs such as
        # Basic/<15-char mixed value> stay prose under the cue
        # grammar's documented boundary (FIX-R1-04k).
        for segment in re.split(r"[/;]", decoded):
            if _is_credential_shaped(segment, include_mixed15=False):
                return True
            segment_name, segment_equals, _ = segment.partition("=")
            if segment_equals and (
                _is_credential_shaped(segment_name, include_mixed15=False)
                or _is_opaque_name(segment_name, bare=True)
                or _NAME_SHAPE.fullmatch(segment_name) is None
            ):
                return True
    if "?" in decoded or "#" in decoded:
        if "=" in decoded:
            return True
        head = re.split(r"[?#]", decoded, maxsplit=1)[0]
        if _is_host_like(head.split("/")[0].split(";")[0]):
            return True
        if _path_has_credential_shape(head):
            return True
        tail = re.split(r"[?#]", decoded, maxsplit=1)[1]
        if tail and (
            _is_opaque_name(tail, bare=True)
            or _is_credential_shaped(tail)
            or not _NAME_SHAPE.fullmatch(tail)
        ):
            return True
        if core.startswith("//"):
            return True
    return False


def _sanitize_opaque_path(pathpart: str, depth: int) -> str | None:
    """Validate the opaque part of a non-hierarchical scheme reference."""
    if _path_residual_encoding(pathpart):
        return None
    fully = _fully_decoded(pathpart)
    if "=" in fully:
        parts = re.split(r"([&;,])", pathpart)
        for index in range(0, len(parts), 2):
            atom = parts[index]
            if not atom:
                continue
            sanitized = _sanitize_atom(atom, depth)
            if sanitized is None:
                return None
            parts[index] = sanitized
        return "".join(parts)
    if ";" in fully or "," in fully:
        # Matrix structure without "=" assignments: each recovered
        # sub-atom gets the bare-segment checks, and colon
        # assignments validate through the atom layer, so a
        # credential flag or colon assignment after ";" or ","
        # cannot hide behind a benign first piece.
        for sub_index, sub in enumerate(re.split(r"[;,]", fully)):
            if sub_index and ":" in sub and _sanitize_atom(sub, depth) != sub:
                return None
            if (
                _credential_colon_name(sub)
                or _is_opaque_name(sub, bare=True)
                or _path_has_credential_shape(sub)
            ):
                return None
    if "?" in fully or "#" in fully:
        # Encoded query or fragment boundaries inside an opaque
        # path: the tail gets the bare-tail and assignment checks.
        tail = re.split(r"[?#]", fully, maxsplit=1)[1]
        tail_name = tail.partition("=")[0]
        if tail and (
            _is_opaque_name(tail, bare=True)
            or _is_credential_shaped(tail)
            or _is_opaque_name(tail_name, bare=True)
            or _is_credential_shaped(tail_name)
            or (("=" in tail or ":" in tail) and _sanitize_atom(tail, depth) != tail)
        ):
            return None
    if "@" in fully or _path_has_credential_shape(_fully_decoded(pathpart, plus_as_space=False)):
        return None
    if "/" in fully or "\\" in fully:
        return pathpart if _is_safe_non_url_token(fully) else None
    if _is_opaque_name(fully, bare=True):
        return None
    return pathpart


def _sanitize_reference_path(
    pathpart: str, *, scheme_present: bool, depth: int, url_field: bool = False
) -> str | None:
    """Validate the path part of a scheme-less or relative reference."""
    if scheme_present:
        return _sanitize_opaque_path(pathpart, depth)
    if not pathpart:
        return pathpart
    if "\\" in pathpart or _DRIVE_PREFIX.match(pathpart):
        return None
    path_only = pathpart.split(";")[0]
    if path_only:
        segments = path_only.split("/")
        if segments[0] == "" or path_only.startswith("~"):
            return None
        decoded_path = _fully_decoded(pathpart, plus_as_space=False)
        if "://" in decoded_path:
            # An embedded scheme inside a scheme-less path (a
            # slash-attached scheme word such as Basic/https://...,
            # including percent-encoded spellings) fails closed
            # whole, as before.
            return None
        decoded_segments = _fully_decoded(path_only, plus_as_space=False).split("/")
        if len(decoded_segments) > 1 and (
            decoded_segments[0] in (".", "..")
            or decoded_segments[0].lower() in _ROOT_DIRS
            or _BRACED_PATH_SUFFIX.search(path_only)
        ):
            # Local-path shapes (./..., ../..., home/..., etc/...,
            # braced suffixes, including percent-encoded separators)
            # fail closed whole; a lone segment such as home with a
            # query is a relative reference, not a local path. Other
            # multi-segment relative paths sanitize segment by
            # segment below.
            return None
        decoded_first_segment = _fully_decoded(segments[0], plus_as_space=False)
        if (
            _is_host_like(segments[0]) or _is_host_like(decoded_segments[0])
        ) and "/" not in decoded_first_segment and ";" not in decoded_first_segment:
            # Web path: the host segment gets the authority host
            # checks (credential-shaped labels mask), then the path
            # is preserved with validated matrix/assignment
            # segments. The bare-host-path fail-closed rule (no
            # parameter structure at all) is applied by the caller.
            sanitized_host = _sanitize_authority_host(segments[0], depth)
            if sanitized_host is None:
                return None
            rest = pathpart[len(segments[0]):]
            sanitized_rest = _sanitize_url_path(rest, depth) if rest else ""
            if sanitized_rest is None:
                return None
            return sanitized_host + sanitized_rest
        if url_field and not _is_safe_non_url_token(path_only):
            # The methodology_url field validates as one reference:
            # relative paths beyond a plain word pair fail closed
            # there, as before; free text masks segment by segment.
            return None
        if _path_residual_encoding(path_only):
            return None
        fully_only = _fully_decoded(path_only)
        if _path_has_credential_shape(fully_only) or (
            "=" not in fully_only and _is_opaque_name(fully_only, bare=True)
        ):
            if "/" not in path_only:
                return None
            # Multi-segment paths mask segment by segment, keeping
            # benign segments and the surrounding prose intact.
            return _sanitize_url_path(pathpart, depth)
    return _sanitize_url_path(pathpart, depth)


def _sanitize_reference(token: str, *, url_field: bool = False) -> str | None:
    """Validate a structurally recognized URL reference (FIX-R1-04e).

    http/https hierarchical URLs keep the _preserve_web_url path.
    Other schemes with // fail closed whole. Opaque schemes and
    scheme-less/relative references preserve structure with every
    query, fragment, matrix and assignment-shaped path segment
    validated by the same default-deny machinery. Returns None for
    fail-closed ambiguity (the caller markers or truncates).
    """
    core, wrappers = _unwrap_token(token)
    if not core:
        return token
    scheme_match = _SCHEME.match(core)
    scheme = None
    rest = core
    scheme_text = ""
    if scheme_match is not None and len(scheme_match.group(1)) >= 2:
        scheme = scheme_match.group(1).lower()
        scheme_text = core[: scheme_match.end()]
        rest = core[scheme_match.end():]
        if _is_credential_shaped(scheme_match.group(1)) or _is_opaque_name(
            scheme_match.group(1), bare=True
        ):
            # The scheme name is copied verbatim; a credential-shaped
            # scheme name fails closed instead of exporting.
            return None
    if scheme in ("http", "https") and rest.startswith("//"):
        return _preserve_web_url(token)
    if scheme is not None and rest.startswith("//"):
        return None
    if url_field and scheme in _URL_FIELD_REJECTED_SCHEMES:
        return None
    if rest.startswith("//"):
        # Protocol-relative reference: authority plus path, validated
        # like a web URL without a scheme. Without parameter
        # structure or a host-like authority it fails closed like a
        # local path (//home/SECRET).
        # The authority ends at the first "/", "?" or "#": with no
        # slash, the query or fragment must not be consumed as part
        # of the authority (which would skip its validation).
        after_authority = rest[2:]
        cut = len(after_authority)
        for delimiter in "/?#":
            index = after_authority.find(delimiter)
            if index != -1:
                cut = min(cut, index)
        authority, tail = after_authority[:cut], after_authority[cut:]
        slash = "/" if tail.startswith("/") else ""
        if slash:
            tail = tail[1:]
        if not authority:
            return None
        _, at, host_authority = authority.rpartition("@")
        decoded_authority = _fully_decoded(authority, plus_as_space=False)
        if (
            "@" in decoded_authority
            and "[" in decoded_authority.split("@")[0]
            and any(char in decoded_authority for char in "/;?#\\")
        ):
            return None
        if _path_residual_encoding(authority):
            return None
        if "@" in _fully_decoded(host_authority):
            # Encoded userinfo (user%3Apass%40host, or a second
            # encoded delimiter behind a literal one): mask it like
            # literal userinfo, matching the web-URL path.
            host_authority = _fully_decoded(host_authority).rpartition("@")[2]
            if not host_authority:
                return None
            at = "@"
        if host_authority.startswith("["):
            closing = host_authority.find("]")
            host = host_authority[: closing + 1] if closing != -1 else ""
            port = host_authority[closing + 1:] if closing != -1 else ":"
            port_ok = port in ("", ":") or (
                port.startswith(":") and _port_is_valid(port[1:])
            )
        else:
            host, colon, port = host_authority.partition(":")
            port_ok = not colon or _port_is_valid(port)
            if not colon:
                # A percent-encoded colon exposes the port; judge
                # host-likeness and the port on the decoded text.
                decoded_host, decoded_colon, decoded_port = _fully_decoded(
                    host_authority, plus_as_space=False
                ).rpartition(":")
                if decoded_colon:
                    host = decoded_host
                    port_ok = _port_is_valid(decoded_port)
        decoded_host = _fully_decoded(host, plus_as_space=False) if "%" in host else host
        if not port_ok or not (
            _is_host_like(host)
            or _is_host_like(decoded_host)
            or host.lower() == "localhost"
            or (host.startswith("[") and host.endswith("]"))
            or re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host)
        ):
            return None
        host_authority = _sanitize_authority_host(host_authority, 0)
        if host_authority is None:
            return None
        authority = ("redacted@" if at else "") + host_authority
        pathpart = slash + tail
        before_fragment, hash_mark, fragment = pathpart.partition("#")
        path_only, question_mark, query = before_fragment.partition("?")
        sanitized_path = _sanitize_url_path(path_only, 0)
        if sanitized_path is None:
            return None
        sanitized_query = _sanitize_url_parameters(query, 0)
        if sanitized_query is None:
            return None
        sanitized_fragment = _sanitize_fragment(fragment, 0)
        if sanitized_fragment is None:
            return None
        return (
            token[:wrappers] + "//" + authority + sanitized_path
            + question_mark + sanitized_query + hash_mark + sanitized_fragment
            + token[len(token) - wrappers:]
        )
    if scheme is None and _is_bare_query(_fully_decoded(rest)):
        query = _sanitize_url_parameters(rest, 0)
        return None if query is None else token[:wrappers] + query + token[len(token) - wrappers:]
    before_fragment, hash_mark, fragment = rest.partition("#")
    pathpart, question_mark, query = before_fragment.partition("?")
    if scheme is not None and not pathpart and not question_mark and not hash_mark:
        # A bare scheme word with empty rest (Fixing:) is prose, not
        # a reference; keep it byte for byte.
        return token
    has_parameters = bool(question_mark or hash_mark or ";" in pathpart)
    first_segment = pathpart.split("/")[0].split(";")[0]
    if scheme is None and (
        _is_host_like(first_segment)
        or _is_host_like(_fully_decoded(first_segment, plus_as_space=False))
    ) and not has_parameters:
        # Bare scheme-less host path (example.org/guide): no parameter
        # structure to validate, fail closed like a local path.
        return None
    sanitized_path = _sanitize_reference_path(
        pathpart, scheme_present=scheme is not None, depth=0, url_field=url_field
    )
    if sanitized_path is None:
        return None
    sanitized_query = _sanitize_url_parameters(query, 0)
    if sanitized_query is None:
        return None
    sanitized_fragment = _sanitize_fragment(fragment, 0)
    if sanitized_fragment is None:
        return None
    return (
        token[:wrappers] + scheme_text + sanitized_path
        + question_mark + sanitized_query + hash_mark + sanitized_fragment
        + token[len(token) - wrappers:]
    )


def _contains_credential_assignment(text: str) -> bool:
    """True when text carries an inner assignment on any decode view.

    Defense in depth behind the strict gate: assignments at any
    position (equals, colon, JSON members in any order, bearer prose
    on every view, the InfluxDB u/p pair) count, whether the inner
    name is a credential substring or simply non-public.
    """
    return _contains_inner_assignment(text)


def _sanitize_url_query_value(
    value: str, depth: int, budget: int = _MAX_DECODE_ROUNDS
) -> str | None:
    """Strict value validation retained for defense in depth.

    A value survives only as a clean public scalar: fully decoded
    ^[A-Za-z0-9._-]{1,64}$ with no separator, bearer text, inner
    assignment or path-like shape on any decode view. Nested URLs
    and every other structured value mask whole -- the strict gate
    has no surgical nested passthrough.
    """
    if not value:
        return value
    if "://" in value and _WEB_URL_PREFIX.match(value) is None:
        return None
    if _contains_inner_assignment(value, budget):
        return _REDACTED_PATH
    fully = _fully_decoded(value, budget)
    if not _PUBLIC_VALUE_SHAPE.fullmatch(fully):
        return _REDACTED_PATH
    if _is_path_like_url_value(fully):
        return _REDACTED_PATH
    return value


def _is_safe_non_url_token(token: str) -> bool:
    if token == _REDACTED_PATH:
        return True
    # Plain-text safety for tokens without URL/parameter structure
    # (FIX-R1-04e: scheme recognition lives in _is_url_recognized;
    # this check keeps the local-path heuristics). Unicode lookalikes
    # U+2044 and U+FF3C count as plain text. Recognize encoded
    # separators and drive prefixes even without a slash.
    if "/" not in token and "\\" not in token:
        return not (
            _BRACED_PATH_SUFFIX.search(token)
            or _ENCODED_PATH_SEPARATOR.search(token)
            or _DRIVE_PREFIX.match(token.lstrip(_LEADING_WRAPPERS))
        )

    if _NUMERIC_RATIO.fullmatch(token):
        return True

    pair = _WORD_PAIR.fullmatch(token)
    return pair is not None and all(word.lower() not in _ROOT_DIRS for word in pair.groups())


def _is_path_like_url_value(value: str) -> bool:
    value = value.lstrip().lstrip(_LEADING_WRAPPERS)
    return value.startswith("~") or not _is_safe_non_url_token(value)


def _sanitize_url_token(token: str, *, url_field: bool = False) -> str | None:
    """Sanitize a structurally recognized URL token, or None if not a URL."""
    if token.count("://") > 1:
        parts = _COMPOSITE_SEPARATORS.split(token)
        found_url = False
        for index in range(0, len(parts), 2):
            part = parts[index]
            url = (
                _sanitize_reference(part, url_field=url_field)
                if _is_url_recognized(part)
                else None
            )
            if url is not None:
                parts[index] = url
                found_url = True
            elif part.count("://") <= 1 and _is_path_like_url_value(part) and "@" not in part:
                parts[index] = _REDACTED_PATH
            else:
                return None
        return "".join(parts) if found_url else None
    if _is_url_recognized(token):
        return _sanitize_reference(token, url_field=url_field)
    return None


def _span_is_reference(stripped: str) -> bool:
    """True when a soft-whitespace-stripped span starts as one reference."""
    core, _ = _unwrap_token(stripped)
    if not core:
        return False
    scheme = _SCHEME.match(core)
    if scheme is not None and len(scheme.group(1)) >= 2:
        # A joined prose word must not invent a hierarchical scheme
        # (see<TAB>https://... joins to seehttps://...): only http(s)
        # and opaque schemes start a joined span.
        rest = core[scheme.end():]
        return scheme.group(1).lower() in ("http", "https") or not rest.startswith("//")
    if core[:1] in ("?", "#", ";") or core.startswith("//"):
        return True
    decoded = _fully_decoded(core)
    head = re.split(r"[?#;]", decoded, maxsplit=1)[0]
    if _is_host_like(head.split("/")[0]):
        return True
    if _path_has_credential_shape(head):
        return True
    for segment in re.split(r"[/;]", head):
        segment_name, segment_equals, _ = segment.partition("=")
        if segment_equals and (
            _is_credential_shaped(segment_name, include_mixed15=False)
            or _is_opaque_name(segment_name, bare=True)
            or _NAME_SHAPE.fullmatch(segment_name) is None
        ):
            return True
    parts = re.split(r"[?#;]", decoded, maxsplit=1)
    if len(parts) > 1 and parts[1]:
        tail = parts[1]
        if _is_opaque_name(tail, bare=True) or _is_credential_shaped(tail):
            return True
        # Every assignment name in the tail counts, not only the
        # first: a later opaque name joins the span too.
        for pair in re.split(r"[&;#]", tail):
            pair_name, pair_equals, _ = pair.partition("=")
            if pair_equals and (
                _is_credential_shaped(pair_name)
                or _is_opaque_name(pair_name, bare=True)
                or _NAME_SHAPE.fullmatch(pair_name) is None
            ):
                return True
    name, equals, _ = decoded.partition("=")
    return bool(equals) and _is_credential_parameter(name)


def _tokenize_report_text(text: str) -> list[list[str]]:
    """Split text into [token, original, separator_before] items.

    Hard separators (space, NBSP, other Unicode spaces) split spans.
    A span containing soft whitespace (TAB/LF/CR/VT/FF) joins into
    one token with the soft whitespace removed when the joined span
    starts as a reference; otherwise its words stay separate tokens
    with their original separators (FIX-R1-04e).
    """
    items: list[list[str]] = []
    spans = _HARD_SEPARATORS.split(text)
    for index in range(0, len(spans), 2):
        span = spans[index]
        separator = spans[index - 1] if index else ""
        if not span or not _SOFT_WHITESPACE.search(span):
            items.append([span, span, separator])
            continue
        stripped = _SOFT_WHITESPACE.sub("", span)
        if _span_is_reference(stripped):
            items.append([stripped, span, separator])
            continue
        sub_parts = _SOFT_SEPARATORS.split(span)
        # Prose words before soft separators must not prevent the
        # reference after them from joining across a later
        # separator (See<TAB>notes<TAB>https://.../XKQP<TAB>ZMWJ...):
        # emit the prose words, then judge the remainder as its own
        # span.
        joined_suffix = None
        stripped_offset = len(sub_parts[0])
        # At most sixty-four leading prose pieces are peeled, and
        # suffixes slice the already-stripped span, keeping the
        # scan linear in span length.
        for start in range(2, min(len(sub_parts), 130), 2):
            suffix_stripped = stripped[stripped_offset:]
            if _span_is_reference(suffix_stripped):
                joined_suffix = (start, "".join(sub_parts[start:]), suffix_stripped)
                break
            stripped_offset += len(sub_parts[start])
        if joined_suffix is not None:
            start, suffix, suffix_stripped = joined_suffix
            for prefix_index in range(0, start, 2):
                prefix_separator = (
                    sub_parts[prefix_index - 1] if prefix_index else separator
                )
                items.append(
                    [sub_parts[prefix_index], sub_parts[prefix_index], prefix_separator]
                )
            items.append([suffix_stripped, suffix, sub_parts[start - 1]])
            continue
        for sub_index in range(0, len(sub_parts), 2):
            sub_separator = sub_parts[sub_index - 1] if sub_index else separator
            items.append([sub_parts[sub_index], sub_parts[sub_index], sub_separator])
    return items


def _is_name_fragment(token: str) -> bool:
    """True when a token ends inside a credential parameter name."""
    core, _ = _unwrap_token(token)
    atom = re.split(r"[?&#;]", _fully_decoded(core))[-1]
    if "=" in atom or not atom:
        return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._~-]*", atom):
        return False
    joined = _joined_parameter_name(atom)
    return bool(joined) and any(
        substring.startswith(joined) or joined.startswith(substring)
        for substring in _CREDENTIAL_SUBSTRINGS
    )


def _structured_open(text: str) -> bool:
    """True when text ends inside an open brace/bracket or quote (FIX-R1-04f)."""
    depth = 0
    quote = ""
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            if char == quote and not _char_escaped(text, index):
                quote = ""
        elif char in "\"'":
            quote = char
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
        index += 1
    return depth > 0 or bool(quote)


def _should_merge(left: str, right: str) -> bool:
    """True when the token boundary falls inside assignment structure."""
    if not left or not right or _REDACTED_PATH in (left, right):
        return False
    left_core, _ = _unwrap_token(left)
    # FIX-R1-04f: colon boundaries and open structured values merge
    # too, so ?q=token: FAKE and ?q={"token": "FAKE"} validate as
    # one span instead of releasing the value half as prose.
    if _is_url_recognized(left) and (
        left_core.endswith(":")
        or right[:1] == ":"
        or ("=" in left_core and _structured_open(left_core))
    ):
        return True
    # FIX-R1-04f: a span ending in an arrow/assignment operator
    # (token => FAKE) merges with its value token; otherwise the
    # operator is consumed as '=' plus a '>' value and the real
    # value token is released as prose.
    if left_core.endswith(("=>", "->", ":=")):
        return True
    if right[:1] in "=&;?#":
        return (
            _is_url_recognized(left)
            or _is_name_fragment(left)
            or left_core.endswith(("=", "?", "&", ";", "#"))
            or "=" in _fully_decoded(left_core)
        )
    if left_core.endswith("=") or re.search(r"%(?:25)*3d$", left_core, re.IGNORECASE):
        return True
    if left_core.endswith(("?", "&", ";", "#")) and _is_url_recognized(left):
        return True
    if _is_name_fragment(left) and "=" in _fully_decoded(right):
        return True
    return False


def _merged_emission(candidate: str, original: str, *, url_field: bool = False) -> str | None:
    """Validate a merged token span; None means do not merge.

    A merged span validating clean keeps its original spelling and
    separators. A recognized reference emits its sanitized form (the
    marker when it fails closed). A bare assignment span masks only
    under a credential name, matching backstop prose semantics.
    """
    if _is_url_recognized(candidate):
        result = _sanitize_reference(candidate, url_field=url_field)
        if result is None:
            return _REDACTED_PATH
        return original if result == candidate else result
    decoded = _fully_decoded(candidate)
    if "=" in decoded:
        name = decoded.partition("=")[0]
        if _is_credential_parameter(name):
            result = _sanitize_atom(candidate, 0)
            return _REDACTED_PATH if result is None else result
        return original
    return None


def _merge_tokens(items: list[list[str]]) -> list[list[str]]:
    """Group token items whose boundaries fall inside assignment structure."""
    groups: list[list[str]] = []
    for token, original, separator in items:
        if groups and token and groups[-1][0] and _should_merge(groups[-1][0], token):
            candidate = groups[-1][0] + token
            joined_original = groups[-1][1] + separator + original
            if _merged_emission(candidate, joined_original) is not None:
                groups[-1][0] = candidate
                groups[-1][1] = joined_original
                groups[-1][3] = "merged"
                continue
        groups.append([token, original, separator, ""])
    return groups


def _redact_local_paths_inner(text: str) -> str:
    """Redact local paths and mask credentials in retained references."""
    groups = _merge_tokens(_tokenize_report_text(text))
    out: list[str] = []
    for index, (token, original, separator, merged) in enumerate(groups):
        if merged:
            emission = _merged_emission(token, original)
            if emission is not None:
                out.append(separator + emission)
                continue
        url = _sanitize_url_token(token)
        if url is not None:
            out.append(separator + (original if url == token else url))
            continue
        public_colon = (
            token.endswith(":") and _backstop_name_public(token[:-1]) is not None
            and index + 1 < len(groups) and bool(groups[index + 1][0])
        )
        if not _is_url_recognized(token) and (public_colon or _is_safe_non_url_token(token)):
            out.append(separator + original)
            continue
        urls = (
            later_url
            for later in groups[index + 1:]
            if (later_url := _sanitize_url_token(later[0])) is not None
        )
        return "".join(out) + separator + " ".join((_REDACTED_PATH, *urls))
    return "".join(out)


def _backstop_value_clean(value: str) -> bool:
    if value == _REDACTED_PATH:
        return True
    if not value.startswith(_REDACTED_PATH):
        return False
    tail = value[len(_REDACTED_PATH):]
    return bool(_MARKER_TAIL.fullmatch(tail))


_ASCII_DIGIT_RE = re.compile(r"[0-9]")
_ASCII_UPPER_RE = re.compile(r"[A-Z]")
_ASCII_LOWER_RE = re.compile(r"[a-z]")


def _bearer_opaque(token: str) -> bool:
    if token.isascii():
        return (
            _ASCII_DIGIT_RE.search(token) is not None
            or (
                _ASCII_UPPER_RE.search(token) is not None
                and _ASCII_LOWER_RE.search(token) is not None
            )
            or "." in token
        )
    return (
        any(ch.isdigit() for ch in token)
        or (any(ch.isupper() for ch in token) and any(ch.islower() for ch in token))
        or "." in token
    )


def _is_backstop_space(char: str) -> bool:
    return char.isspace() or char in _ZERO_WIDTH


def _is_name_char(char: str) -> bool:
    return char.isalnum() or char in _NAME_PUNCT or char in _ZERO_WIDTH


@lru_cache(maxsize=16384)
def _normalized_name(name: str) -> str:
    """Alphanumeric-normalized name: strip non-alphanumerics, lowercase."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


@lru_cache(maxsize=8192)
def _credential_join_hit(normalized: str, prefix: str) -> bool:
    return bool(_CREDENTIAL_PATTERN.search(normalized + prefix))


_UNESCAPE_ESCAPE_RE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))")
_GENERIC_ESCAPE_RE = re.compile(r"\\(.)", re.DOTALL)


def _unescape_name(name: str) -> str:
    """Decode JSON-style escapes in a quoted name (bounded, no evaluation)."""
    if "\\" not in name:
        return name
    # Protect escaped backslashes behind an astral placeholder (escape
    # decoding only produces BMP characters, so it cannot collide),
    # decode \\u/\\x escapes, then resolve generic \\c escapes.
    placeholder = next(
        chr(codepoint) for codepoint in range(0x10000, 0x110000)
        if chr(codepoint) not in name
    )
    protected = name.replace("\\\\", placeholder)
    decoded = _UNESCAPE_ESCAPE_RE.sub(
        lambda match: chr(int(match.group(1) or match.group(2), 16)), protected
    )
    decoded = _GENERIC_ESCAPE_RE.sub(r"\1", decoded)
    return decoded.replace(placeholder, "\\")


def _markup_spans(text: str) -> Iterable[tuple[int, int]]:
    """Find tags, declarations, comments and processing instructions in one pass."""
    last_tag = text.rfind(">")
    last_comment = text.rfind("-->")
    last_instruction = text.rfind("?>")
    cursor = 0
    while opener := _MARKUP_START.search(text, cursor, last_tag + 1):
        cursor = opener.end()
        if opener[0] == "<?":
            if cursor > last_instruction:
                continue
            closer = "?>"
        elif opener[0] == "<!--" and cursor <= last_comment:
            closer = "-->"
        else:
            closer = ">"
        cursor = text.index(closer, cursor) + len(closer)
        yield opener.start(), cursor


_MARKUP_SPAN_RE = re.compile(
    r"<!--(?:.*?(?=-->)-->|[^>]*>)|<\?.*?\?>|(?:<!|<\s*(?:/\s*)?[A-Za-z])[^>]*>",
    re.DOTALL,
)


def _strip_markup(text: str) -> str:
    return _MARKUP_SPAN_RE.sub("", text)


@lru_cache(maxsize=8192)
def _backstop_name_credential(name: str) -> bool:
    """Credential test on the alphanumeric-normalized name (FIX-R1-04f).

    Hyphenated (X-Api-Key), dotted, bracket (user[token]) and quoted
    names normalize to a form the substring test can match; the
    joined-segment test runs alongside as defense in depth.
    """
    if _is_credential_parameter(name):
        return True
    for candidate in {name, _fully_decoded(name)}:
        unescaped = _unescape_name(candidate)
        forms = {candidate, unescaped}
        forms.update(_strip_markup(form) for form in tuple(forms) if "<" in form and ">" in form)
        for form in forms:
            normalized = _normalized_name(form)
            if normalized in _CREDENTIAL_NAME_EXCEPTIONS:
                continue
            if any(substring in normalized for substring in _CREDENTIAL_SUBSTRINGS):
                return True
    return False


@lru_cache(maxsize=8192)
def _backstop_name_public(name: str) -> str | None:
    """Public name for the strict gate, or None (FIX-R1-04f).

    Recognition is exact or segment-joined exact ({pa ge: NV} is
    the public name page split by a space); recognizing more names
    only widens the strict value gate, never an exemption.
    """
    exact = _fully_decoded(_unescape_name(name)).strip().lower()
    if exact in _PUBLIC_PARAMETER_NAMES:
        return exact
    joined = _normalized_name(exact)
    return joined if joined in _PUBLIC_PARAMETER_NAMES else None


def _char_escaped(text: str, index: int) -> bool:
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return backslashes % 2 == 1


def _skip_name_padding(text: str, end: int) -> int:
    while end > 0 and (
        _is_backstop_space(text[end - 1]) or text[end - 1] in _MARKDOWN_CHARS
    ):
        end -= 1
    return end


def _can_cross_name_stop(joined_head: str, joined_len: int, *, glued: bool = False) -> bool:
    """True when collected right-hand segments can still complete a name.

    Structural separators (=, :, brackets, quotes) normally stop the
    leftward name scan. In plain views they are crossed while the join
    is shorter than every target name (a credential substring may sit
    further left, as in a:u:t:h:...:n), and at the bound only with
    suffix evidence: the joined segments form a suffix of a target
    name, or their head can still be completed into a credential
    substring. Glued views delete whitespace, so a short join there
    may be a value glued to the next name (token:apage=2); glued
    crossing always requires suffix evidence, and the plain and
    space-restored views cross unconditionally below the bound, so a
    glued refusal below the bound cannot hide a completable name.
    Refusal at the bound is exhaustion and fails closed in the caller
    (FIX-R1-04i), in glued and plain views alike.
    """
    if not glued and joined_len < _MAX_NAME_TARGET_LENGTH:
        return True
    if joined_len <= _MAX_NAME_TARGET_LENGTH and joined_head in _NAME_SUFFIXES:
        return True
    limit = min(len(joined_head), _MAX_CREDENTIAL_LENGTH - 1)
    return any(joined_head[:index] in _CREDENTIAL_SUFFIXES for index in range(2, limit + 1))


# FIX-R1-04m: the leftward name walk is memoized per (text, glued) at
# segment boundaries, and the credential tests that used to rescan the
# whole collected name per separator are evaluated from composable
# per-piece summaries. Masking output is unchanged; only the cost of
# reaching it drops from quadratic to linear in the segment length.

_P0, _P1, _P2, _P3, _P4, _P5, _P6, _TAG, _COM0, _COM1, _COM2, _PI0, _PI1 = range(13)
_NO_FLAGS = (False, False, False)
_EMPTY_SUMMARY = (0, "", "", False, False)
_MAX_PUBLIC_LENGTH = max(len(name) for name in _PUBLIC_PARAMETER_NAMES)


def _form_summary(normalized: str) -> tuple[int, str, str, bool, bool]:
    """Capped summary of a normalized form: length (capped at 14),
    first 15 chars, last 14 chars, credential-substring presence,
    and "authorization" presence. Lengths up to the longest
    exception (13) stay exact, so exception membership is decidable
    from the summary alone."""
    return (
        min(14, len(normalized)),
        normalized[:15],
        normalized[-14:],
        _CREDENTIAL_PATTERN.search(normalized) is not None,
        "authorization" in normalized,
    )


def _compose_summary(
    left: tuple[int, str, str, bool, bool], right: tuple[int, str, str, bool, bool]
) -> tuple[int, str, str, bool, bool]:
    boundary = left[2] + right[1]
    return (
        min(14, left[0] + right[0]),
        (left[1] + right[1])[:15],
        (left[2] + right[2])[-14:],
        left[3] or right[3] or _CREDENTIAL_PATTERN.search(boundary) is not None,
        left[4] or right[4] or "authorization" in boundary,
    )


def _raw_summary(text: str) -> tuple[int, int, int, int, str, bool]:
    """Capped summary of a raw form for exact public-name membership:
    (total, leading whitespace, trailing whitespace, stripped length,
    stripped prefix, stripped-has-whitespace), lengths capped so a
    stripped length up to the longest public name stays exact."""
    cap = _MAX_PUBLIC_LENGTH + 2
    stripped = text.strip()
    return (
        min(64, len(text)),
        min(64, len(text) - len(text.lstrip())),
        min(64, len(text) - len(text.rstrip())),
        min(cap, len(stripped)),
        stripped[:cap],
        any(char.isspace() for char in stripped),
    )


def _compose_raw(
    left: tuple[int, int, int, int, str, bool],
    right: tuple[int, int, int, int, str, bool],
) -> tuple[int, int, int, int, str, bool]:
    cap = _MAX_PUBLIC_LENGTH + 2
    left_mid, right_mid = left[3] > 0, right[3] > 0
    between = left[2] + right[1]
    if left_mid and right_mid:
        mid_len = min(cap, left[3] + between + right[3])
        mid_prefix = (left[4] + right[4])[:cap] if not between else left[4]
        dirty = left[5] or right[5] or between > 0
    elif left_mid:
        mid_len, mid_prefix, dirty = left[3], left[4], left[5]
    else:
        mid_len, mid_prefix, dirty = right[3], right[4], right[5]
    return (
        min(64, left[0] + right[0]),
        left[1] if left_mid else min(64, left[0] + right[1]),
        right[2] if right_mid else min(64, right[0] + left[2]),
        mid_len,
        mid_prefix,
        dirty,
    )


def _public_from_summaries(
    du_summary: tuple[int, str, str, bool, bool],
    du_raw: tuple[int, int, int, int, str, bool],
) -> str | None:
    """_backstop_name_public(spelling) from D(U(spelling)) summaries."""
    if not du_raw[5] and du_raw[3] <= _MAX_PUBLIC_LENGTH:
        exact = du_raw[4].lower()
        if exact in _PUBLIC_PARAMETER_NAMES:
            return exact
    if du_summary[0] <= _MAX_PUBLIC_LENGTH and du_summary[1] in _PUBLIC_NORMALIZED_NAMES:
        return du_summary[1]
    return None


def _form_hit(summary: tuple[int, str, str, bool]) -> bool:
    return summary[3] and not (
        summary[0] <= _MAX_EXCEPTION_LENGTH
        and summary[1] in _CREDENTIAL_NAME_EXCEPTIONS
    )


@lru_cache(maxsize=16384)
def _piece_normalized_summary(piece: str) -> tuple[int, str, str, bool]:
    return _form_summary(_normalized_name(piece))


@lru_cache(maxsize=16384)
def _piece_icp_summary(piece: str) -> tuple[int, str, str, bool]:
    return _form_summary(_joined_parameter_name(_fully_decoded(piece)))


@lru_cache(maxsize=16384)
def _piece_flags(piece: str) -> tuple[bool, bool, bool]:
    """Suffix-closer availability of a piece: >, -->, ?> presence."""
    return (">" in piece, "-->" in piece, "?>" in piece)


def _or_flags(
    left: tuple[bool, bool, bool], right: tuple[bool, bool, bool]
) -> tuple[bool, bool, bool]:
    return (left[0] or right[0], left[1] or right[1], left[2] or right[2])


def _u_transduce(text: str) -> tuple[str, str]:
    """_unescape_name as a transducer: output plus the trailing partial
    escape ("" when the text ends outside an escape), so pieces compose."""
    out: list[str] = []
    state = 0  # 0 normal, 1 backslash, 2 \u, 3 \x
    hexbuf = ""
    index = 0
    while index < len(text):
        char = text[index]
        if state == 0:
            if char == "\\":
                state = 1
            else:
                out.append(char)
            index += 1
        elif state == 1:
            if char == "u":
                state, hexbuf = 2, ""
            elif char == "x":
                state, hexbuf = 3, ""
            else:
                out.append(char)
                state = 0
            index += 1
        elif state == 2:
            if char in _HEX_DIGITS:
                hexbuf += char
                index += 1
                if len(hexbuf) == 4:
                    out.append(chr(int(hexbuf, 16)))
                    state = 0
            else:
                out.append("u" + hexbuf)
                state = 0
        else:
            if char in _HEX_DIGITS:
                hexbuf += char
                index += 1
                if len(hexbuf) == 2:
                    out.append(chr(int(hexbuf, 16)))
                    state = 0
            else:
                out.append("x" + hexbuf)
                state = 0
    pending = {0: "", 1: "\\", 2: "\\u" + hexbuf, 3: "\\x" + hexbuf}[state]
    return "".join(out), pending


@lru_cache(maxsize=16384)
def _u_step(piece: str, pending: str) -> tuple[str, str]:
    """Unescape one piece given the pending partial escape; returns
    (pending_out, output)."""
    output, pending_out = _u_transduce(pending + piece)
    return pending_out, output


@lru_cache(maxsize=16384)
def _strip_step(
    piece: str, state: int, flags: tuple[bool, bool, bool]
) -> tuple[int, tuple[int, str, str, bool]]:
    """Run the _markup_spans machine over one piece.

    ``flags`` records whether >, --> and ?> occur in the suffix after
    the piece (the rfind bounds of the whole-string scan). Returns the
    outgoing state and the normalized summary of the kept text. Only
    alphanumeric output reaches the summary, so kept non-alphanumeric
    characters (opener fragments) need no recording."""
    last_gt = piece.rfind(">")
    last_cc = piece.rfind("-->")
    last_pc = piece.rfind("?>")
    runs: list[str] = []
    index = 0
    length = len(piece)
    while index < length:
        if state == _TAG:
            close = piece.find(">", index)
            if close == -1:
                index = length
            else:
                index = close + 1
                state = _P0
        elif state == _COM0:
            close = piece.find("-->", index)
            if close == -1:
                if piece.endswith("--", index):
                    state = _COM2
                elif piece.endswith("-", index):
                    state = _COM1
                index = length
            else:
                index = close + 3
                state = _P0
        elif state == _COM1:
            if piece[index] == "-":
                state = _COM2
                index += 1
            else:
                state = _COM0
        elif state == _COM2:
            while index < length and piece[index] == "-":
                index += 1
            if index < length and piece[index] == ">":
                index += 1
                state = _P0
            elif index < length:
                state = _COM0
        elif state == _PI0:
            close = piece.find("?>", index)
            if close == -1:
                state = _PI1 if piece.endswith("?", index) else _PI0
                index = length
            else:
                index = close + 2
                state = _P0
        elif state == _PI1:
            if piece[index] == ">":
                index += 1
                state = _P0
            elif piece[index] == "?":
                index += 1
            else:
                state = _PI0
        elif state == _P0:
            opener = piece.find("<", index)
            if opener == -1:
                runs.append(piece[index:])
                index = length
            else:
                runs.append(piece[index:opener])
                index = opener + 1
                state = _P1
        elif state == _P1:
            char = piece[index]
            if char == "!":
                state = _P2
                index += 1
            elif char == "?":
                state = _PI0 if (last_pc >= index + 1 or flags[2]) else _P0
                index += 1
            elif char.isspace():
                state = _P4
                index += 1
            elif char == "/":
                state = _P5
                index += 1
            elif char.isascii() and char.isalpha():
                if last_gt >= index + 1 or flags[0]:
                    state = _TAG
                else:
                    runs.append(char)
                    state = _P0
                index += 1
            else:
                state = _P0
        elif state in (_P4, _P5, _P6):
            char = piece[index]
            if char.isspace():
                if state == _P5:
                    state = _P6
                index += 1
            elif char == "/" and state == _P4:
                state = _P5
                index += 1
            elif char.isascii() and char.isalpha():
                if last_gt >= index + 1 or flags[0]:
                    state = _TAG
                else:
                    runs.append(char)
                    state = _P0
                index += 1
            else:
                state = _P0
        elif state == _P2:
            if piece[index] == "-":
                state = _P3
                index += 1
            elif last_gt >= index or flags[0]:
                state = _TAG
            else:
                state = _P0
        else:  # _P3
            if piece[index] == "-":
                if last_cc >= index + 1 or flags[1]:
                    state = _COM0
                elif last_gt >= index + 1 or flags[0]:
                    state = _TAG
                else:
                    state = _P0
                index += 1
            elif last_gt >= index or flags[0]:
                state = _TAG
            else:
                state = _P0
    return state, _form_summary(_normalized_name("".join(runs)))


class _PieceCell:
    """One spelling piece (segment, gap, or trailing text) in a chain
    ordered right-to-left: ``next`` holds the pieces to its left."""

    __slots__ = ("text", "is_segment", "next", "memo")

    def __init__(self, text: str, is_segment: bool, next_cell):
        self.text = text
        self.is_segment = is_segment
        self.next = next_cell
        self.memo: dict = {}


def _cell_u(cell: _PieceCell | None, decoded: bool) -> tuple[str, str]:
    """(pending_out, output) of unescaping the chain up to ``cell``;
    ``decoded`` selects the U(D(.)) flow over the U(.) flow."""
    if cell is None:
        return "", ""
    key = "u_decoded" if decoded else "u_plain"
    stack = []
    current = cell
    while current is not None and key not in current.memo:
        stack.append(current)
        current = current.next
    pending = current.memo[key][0] if current is not None else ""
    for entry in reversed(stack):
        piece = _fully_decoded(entry.text) if decoded else entry.text
        pending, output = _u_step(piece, pending)
        entry.memo[key] = (pending, output)
    return cell.memo[key]


def _cell_has_segment(cell: _PieceCell | None) -> bool:
    stack = []
    current = cell
    while current is not None and "has_segment" not in current.memo:
        stack.append(current)
        current = current.next
    found = current.memo["has_segment"] if current is not None else False
    for entry in reversed(stack):
        found = entry.is_segment or found
        entry.memo["has_segment"] = found
    return cell.memo["has_segment"] if cell is not None else False


def _cell_seg_u(cell: _PieceCell | None) -> tuple[str, str]:
    """(pending_out, output) of U(D(joined segments)) up to ``cell``;
    segment pieces carry their joining space except the leftmost."""
    if cell is None:
        return "", ""
    stack = []
    current = cell
    while current is not None and "seg_u" not in current.memo:
        stack.append(current)
        current = current.next
    pending = current.memo["seg_u"][0] if current is not None else ""
    for entry in reversed(stack):
        if entry.is_segment:
            piece = _fully_decoded(entry.text)
            if _cell_has_segment(entry.next):
                piece = " " + piece
            pending, output = _u_step(piece, pending)
        else:
            output = ""
        entry.memo["seg_u"] = (pending, output)
    return cell.memo["seg_u"]


def _eval_spelling(cell: _PieceCell | None):
    """Summaries of every _backstop_name_credential form of the spelling
    text[chain], plus outgoing strip states. Returns
    (sj, su, sd, sud, (n, u, d, ud, du, icp, sj, su, sd, sud), du_raw)."""
    stack = []
    current = (cell, _P0, _P0, _P0, _P0, _NO_FLAGS, _NO_FLAGS, _NO_FLAGS, _NO_FLAGS)
    while True:
        entry, sj, su, sd, sud, fj, fu, fd, fud = current
        if entry is None:
            result = (sj, su, sd, sud, (_EMPTY_SUMMARY,) * 10, _raw_summary(""))
            break
        key = ("spelling", sj, su, sd, sud, fj, fu, fd, fud)
        memo = entry.memo.get(key)
        if memo is not None:
            result = memo
            break
        stack.append((entry, key))
        decoded = _fully_decoded(entry.text)
        current = (
            entry.next,
            sj, su, sd, sud,
            _or_flags(_piece_flags(entry.text), fj),
            _or_flags(_piece_flags(_cell_u(entry, False)[1]), fu),
            _or_flags(_piece_flags(decoded), fd),
            _or_flags(_piece_flags(_cell_u(entry, True)[1]), fud),
        )
    for entry, key in reversed(stack):
        _, sj, su, sd, sud, fj, fu, fd, fud = key
        sj_mid, su_mid, sd_mid, sud_mid, left, left_raw = result
        decoded = _fully_decoded(entry.text)
        sj_out, sj_sum = _strip_step(entry.text, sj_mid, fj)
        su_out, su_sum = _strip_step(_cell_u(entry, False)[1], su_mid, fu)
        sd_out, sd_sum = _strip_step(decoded, sd_mid, fd)
        sud_out, sud_sum = _strip_step(_cell_u(entry, True)[1], sud_mid, fud)
        du_piece = _fully_decoded(_cell_u(entry, False)[1])
        piece = (
            _piece_normalized_summary(entry.text),
            _piece_normalized_summary(_cell_u(entry, False)[1]),
            _piece_normalized_summary(decoded),
            _piece_normalized_summary(_cell_u(entry, True)[1]),
            _piece_normalized_summary(du_piece),
            _piece_icp_summary(entry.text),
            sj_sum, su_sum, sd_sum, sud_sum,
        )
        result = (
            sj_out, su_out, sd_out, sud_out,
            tuple(_compose_summary(a, b) for a, b in zip(left, piece)),
            _compose_raw(left_raw, _raw_summary(du_piece)),
        )
        entry.memo[key] = result
    return result


def _spelling_credential(cell: _PieceCell | None) -> tuple[bool, str | None]:
    """(_backstop_name_credential, _backstop_name_public) of the spelling."""
    sj, su, sd, sud, sums, du_raw = _eval_spelling(cell)
    n_sum, u_sum, d_sum, ud_sum, du_sum, icp_sum, sj_sum, su_sum, sd_sum, sud_sum = sums
    flush = _unescape_name(_cell_u(cell, False)[0])
    if flush:
        u_sum = _compose_summary(u_sum, _piece_normalized_summary(flush))
        _, extra = _strip_step(flush, su, _NO_FLAGS)
        su_sum = _compose_summary(su_sum, extra)
        du_flush = _fully_decoded(flush)
        du_sum = _compose_summary(du_sum, _piece_normalized_summary(du_flush))
        du_raw = _compose_raw(du_raw, _raw_summary(du_flush))
    flush = _unescape_name(_cell_u(cell, True)[0])
    if flush:
        ud_sum = _compose_summary(ud_sum, _piece_normalized_summary(flush))
        _, extra = _strip_step(flush, sud, _NO_FLAGS)
        sud_sum = _compose_summary(sud_sum, extra)
    credential = any(
        _form_hit(summary)
        for summary in (icp_sum, n_sum, u_sum, d_sum, ud_sum, sj_sum, su_sum, sd_sum, sud_sum)
    )
    return credential, _public_from_summaries(du_sum, du_raw)


def _cell_n_summary(cell: _PieceCell | None) -> tuple[int, str, str, bool, bool]:
    """Normalized-spelling summary of the chain (for the authorization flag)."""
    if cell is None:
        return _EMPTY_SUMMARY
    stack = []
    current = cell
    while current is not None and "n_summary" not in current.memo:
        stack.append(current)
        current = current.next
    summary = current.memo["n_summary"] if current is not None else _EMPTY_SUMMARY
    for entry in reversed(stack):
        summary = _compose_summary(summary, _piece_normalized_summary(entry.text))
        entry.memo["n_summary"] = summary
    return cell.memo["n_summary"]


def _eval_segments(cell: _PieceCell | None):
    """Summaries of the _backstop_name_credential forms of the joined
    segment name (segments only, space-joined), plus strip states."""
    stack = []
    current = (cell, _P0, _P0, _NO_FLAGS, _NO_FLAGS)
    while True:
        entry, sd, sud, fd, fud = current
        if entry is None:
            result = (sd, sud, (_EMPTY_SUMMARY,) * 6)
            break
        key = ("segments", sd, sud, fd, fud)
        memo = entry.memo.get(key)
        if memo is not None:
            result = memo
            break
        stack.append((entry, key))
        if entry.is_segment:
            decoded = _fully_decoded(entry.text)
            current = (
                entry.next, sd, sud,
                _or_flags(_piece_flags(decoded), fd),
                _or_flags(_piece_flags(_cell_seg_u(entry)[1]), fud),
            )
        else:
            current = (entry.next, sd, sud, fd, fud)
    for entry, key in reversed(stack):
        _, sd, sud, fd, fud = key
        sd_mid, sud_mid, left = result
        if not entry.is_segment:
            result = (sd_mid, sud_mid, left)
            entry.memo[key] = result
            continue
        decoded = _fully_decoded(entry.text)
        piece_text = " " + decoded if _cell_has_segment(entry.next) else decoded
        sd_out, sd_sum = _strip_step(piece_text, sd_mid, fd)
        sud_out, sud_sum = _strip_step(_cell_seg_u(entry)[1], sud_mid, fud)
        piece = (
            _piece_normalized_summary(entry.text),
            _piece_normalized_summary(decoded),
            _piece_normalized_summary(_cell_seg_u(entry)[1]),
            _piece_icp_summary(entry.text),
            sd_sum, sud_sum,
        )
        result = (
            sd_out, sud_out,
            tuple(_compose_summary(a, b) for a, b in zip(left, piece)),
        )
        entry.memo[key] = result
    return result


def _joined_credential(cell: _PieceCell | None, joined_len_capped: int) -> bool:
    """_backstop_name_credential(" ".join(segments)) after a walk hit.

    A hit means a credential substring already sits in the normalized
    join, so past the longest exception length the answer is True."""
    if joined_len_capped > _MAX_EXCEPTION_LENGTH:
        return True
    _, sud, sums = _eval_segments(cell)
    n_sum, d_sum, ud_sum, icp_sum, sd_sum, sud_sum = sums
    flush = _unescape_name(_cell_seg_u(cell)[0])
    if flush:
        ud_sum = _compose_summary(ud_sum, _piece_normalized_summary(flush))
        _, extra = _strip_step(flush, sud, _NO_FLAGS)
        sud_sum = _compose_summary(sud_sum, extra)
    return any(
        _form_hit(summary)
        for summary in (icp_sum, n_sum, d_sum, ud_sum, sd_sum, sud_sum)
    )


@lru_cache(maxsize=32)
def _name_walk_cache(text: str, glued: bool) -> dict:
    return {}


def _name_walk_step(text, openers, glued, state):
    """One leftward-walk iteration with at least one segment collected.

    Returns ("terminal", outcome) or ("next", gap, segment, state).
    Outcome: (name_start, hit, chain, joined_len_capped, joined_head,
    refused_bound, crossed_stop, tight_split, cursor_final)."""
    (cursor, prefix, joined_head, joined_len, crossed_stop,
     tight_split, peer_gap_seen, refused_bound, chain_len) = state
    before_gap = cursor
    refused_stop = False
    while cursor:
        char = text[cursor - 1]
        if char in ")]}>":
            opener = openers.get(cursor - 1, -1)
            if _can_cross_name_stop(joined_head, joined_len, glued=glued):
                crossed_stop = True
                cursor -= 1
            else:
                refused_stop = True
                cursor = opener if opener >= 0 else cursor - 1
        elif char in "=:{[(\"\'":
            if _can_cross_name_stop(joined_head, joined_len, glued=glued):
                crossed_stop = True
                cursor -= 1
            else:
                refused_stop = True
                break
        elif _is_name_char(char):
            break
        else:
            cursor -= 1
    gap = text[cursor:before_gap]
    peer_gap_seen = peer_gap_seen or _PEER_GAP_RE.search(gap) is not None
    if (
        refused_stop
        and not glued
        and chain_len >= _MAX_NAME_TARGET_LENGTH
        and not peer_gap_seen
    ):
        refused_bound = True
    if cursor == before_gap:
        return "terminal", (
            before_gap, False, None, joined_len, joined_head,
            refused_bound, crossed_stop, tight_split, cursor,
        )
    if _TIGHT_GAP_RE.search(gap):
        tight_split = False
    segment_end = cursor
    while cursor:
        char = text[cursor - 1]
        if char in "[]" or not (char.isalnum() or char in _NAME_PUNCT or char in _ZERO_WIDTH):
            break
        cursor -= 1
    if cursor == segment_end:
        return "terminal", (
            before_gap, False, None, joined_len, joined_head,
            refused_bound, crossed_stop, tight_split, cursor,
        )
    segment = text[cursor:segment_end]
    normalized = _normalized_name(segment)
    if _SPACE_GAP_RE.search(gap):
        chain_len = min(len(normalized), _MAX_NAME_TARGET_LENGTH)
    else:
        chain_len = min(chain_len + len(normalized), _MAX_NAME_TARGET_LENGTH)
    joined_head = (normalized + joined_head)[:_MAX_NAME_TARGET_LENGTH]
    joined_len = min(joined_len + len(normalized), _MAX_NAME_TARGET_LENGTH + 1)
    joined_match = _credential_join_hit(normalized, prefix)
    prefix = (normalized + prefix)[:_MAX_CREDENTIAL_LENGTH - 1]
    if joined_match or (
        joined_len <= _MAX_NAME_TARGET_LENGTH
        and joined_head in _PUBLIC_NORMALIZED_NAMES
    ):
        chain = _PieceCell(gap, False, _PieceCell(segment, True, None))
        return "terminal", (
            cursor, joined_match, chain, joined_len, joined_head,
            refused_bound, crossed_stop, tight_split, cursor,
        )
    return "next", gap, segment, (
        cursor, prefix, joined_head, joined_len, crossed_stop,
        tight_split, peer_gap_seen, refused_bound, chain_len,
    )


def _name_walk_continue(text, openers, glued, state):
    """Memoized walk continuation from a segment-boundary state."""
    cache = _name_walk_cache(text, glued)
    steps = []
    current = state
    while True:
        outcome = cache.get(current)
        if outcome is not None:
            break
        step = _name_walk_step(text, openers, glued, current)
        if step[0] == "terminal":
            outcome = step[1]
            cache[current] = outcome
            break
        steps.append((current, step))
        current = step[3]
    for entry_state, step in reversed(steps):
        _, gap, segment, _ = step
        chain = _PieceCell(gap, False, _PieceCell(segment, True, outcome[2]))
        outcome = (outcome[0], outcome[1], chain, *outcome[3:])
        cache[entry_state] = outcome
    return outcome


def _scan_name_left(
    text: str, separator_start: int, openers: dict[int, int], *, glued: bool = False
) -> tuple[int, str, bool, bool, bool, str | None] | None:
    """Return start, spelling, joined-segment credential flag, the
    spelling's credential flag, its authorization flag, and its
    public name (the _backstop_name_* results for the spelling)."""
    end = _skip_name_padding(text, separator_start)
    if not end:
        return None
    if text[end - 1] in "\"'":
        quote = text[end - 1]
        cursor = end - 2
        while cursor >= 0:
            if text[cursor] == quote and not _char_escaped(text, cursor):
                inner = text[cursor + 1:end - 1]
                credential = _backstop_name_credential(inner)
                public = _backstop_name_public(inner)
                if credential or public is not None:
                    return (
                        cursor, inner, False, credential,
                        _piece_normalized_summary(inner)[4], public,
                    )
                break
            cursor -= 1
        end -= 1
        if not end:
            return None

    cursor = end
    empty_crossings = 0
    qualifier_skipped = False
    while cursor:
        char = text[cursor - 1]
        if char in ")]}>":
            opener = openers.get(cursor - 1, -1)
            if opener >= 0:
                inner = text[opener + 1:cursor - 1]
                credential = _backstop_name_credential(inner)
                public = _backstop_name_public(inner)
                if credential or public is not None:
                    return (
                        opener, inner, False, credential,
                        _piece_normalized_summary(inner)[4], public,
                    )
            qualifier_skipped = qualifier_skipped or opener >= 0
            cursor = opener if opener >= 0 else cursor - 1
        elif char in "=:{[(\"\'":
            if qualifier_skipped or empty_crossings < 2:
                empty_crossings += 1
                cursor -= 1
            else:
                break
        elif _is_name_char(char):
            break
        else:
            cursor -= 1
    segment_end = cursor
    while cursor:
        char = text[cursor - 1]
        if char in "[]" or not (char.isalnum() or char in _NAME_PUNCT or char in _ZERO_WIDTH):
            break
        cursor -= 1
    if cursor == segment_end:
        return None
    segment = text[cursor:segment_end]
    trailing = text[segment_end:end]
    normalized = _normalized_name(segment)
    joined_head = normalized[:_MAX_NAME_TARGET_LENGTH]
    joined_len = min(len(normalized), _MAX_NAME_TARGET_LENGTH + 1)
    joined_match = _credential_join_hit(normalized, "")
    prefix = normalized[:_MAX_CREDENTIAL_LENGTH - 1]
    chain_len = min(len(normalized), _MAX_NAME_TARGET_LENGTH)
    name_start = cursor
    chain = _PieceCell(segment, True, None)
    if trailing:
        chain = _PieceCell(trailing, False, chain)
    if not (
        joined_match
        or _backstop_name_public(segment) is not None
        or (
            joined_len <= _MAX_NAME_TARGET_LENGTH
            and joined_head in _PUBLIC_NORMALIZED_NAMES
        )
    ):
        outcome = _name_walk_continue(
            text, openers, glued,
            (cursor, prefix, joined_head, joined_len, False, True, False, False, chain_len),
        )
        (name_start, joined_match, continuation, joined_len, joined_head,
         refused_bound, crossed_stop, tight_split, cursor) = outcome
        chain = _PieceCell(segment, True, continuation)
        if trailing:
            chain = _PieceCell(trailing, False, chain)
    else:
        refused_bound = crossed_stop = False
        tight_split = True
    joined_credential = joined_match and _joined_credential(chain, joined_len)
    head_summary = None
    if (
        joined_len >= _MAX_NAME_TARGET_LENGTH
        and not joined_credential
        and (refused_bound or (crossed_stop and tight_split))
        and not (
            joined_len <= _MAX_NAME_TARGET_LENGTH
            and joined_head in _PUBLIC_NORMALIZED_NAMES
        )
    ):
        if text[separator_start] == ":" and any(
            match.start() <= separator_start < match.end()
            for match in _FULL_IPV6.finditer(
                text, max(0, separator_start - 39), min(len(text), separator_start + 40)
            )
        ):
            return None
        joined_credential = True
        if refused_bound and cursor and text[cursor - 1] == ":":
            head_end = _skip_name_padding(text, cursor - 1)
            cursor = head_end
            while cursor and _is_name_char(text[cursor - 1]):
                cursor -= 1
            # The spelling grows by the head segment and the gap
            # before the chain; fold both into the summary below.
            head_summary = _compose_summary(
                _piece_normalized_summary(text[cursor:head_end]),
                _piece_normalized_summary(text[head_end:name_start]),
            )
            name_start = cursor
    authorization = _cell_n_summary(chain)[4]
    if head_summary is not None:
        authorization = _compose_summary(head_summary, _cell_n_summary(chain))[4]
    if joined_credential:
        return name_start, text[name_start:end], True, True, authorization, None
    credential, public = _spelling_credential(chain)
    return name_start, text[name_start:end], False, credential, authorization, public


def _name_openers(text: str) -> dict[int, int]:
    """Index matching delimiters once for all leftward name scans."""
    stacks: dict[str, list[int]] = {closer: [] for closer in ")]}>"}
    closers = dict(zip("([{<", ")]}>"))
    openers: dict[int, int] = {}
    for index, char in enumerate(text):
        if char in closers:
            stacks[closers[char]].append(index)
        elif char in stacks and stacks[char]:
            openers[index] = stacks[char].pop()
    return openers


@lru_cache(maxsize=16384)
def _find_closing_quote(text: str, start: int) -> int:
    quote = text[start]
    cursor = start + 1
    while cursor < len(text):
        if text[cursor] == quote and not _char_escaped(text, cursor):
            return cursor
        cursor += 1
    return -1


@lru_cache(maxsize=32)
def _match_cache(text: str) -> dict[int, int]:
    return {}


def _find_matching_close(text: str, start: int) -> int:
    """Index just past the matching closer for text[start], or -1.

    Results memoize per text: a matched nested span is jumped
    over, and an unmatched nested opener (or an unterminated
    quote) proves every enclosing opener unmatched, so nested
    wrapper text stays linear.
    """
    closers = {"{": "}", "[": "]", "(": ")"}
    cache = _match_cache(text)
    if start in cache:
        return cache[start]
    stack = [start]
    cursor = start + 1
    while cursor < len(text):
        char = text[cursor]
        if char in "\"'":
            closing = _find_closing_quote(text, cursor)
            if closing == -1:
                for position in stack:
                    cache[position] = -1
                return -1
            cursor = closing + 1
            continue
        if char in closers:
            matched = cache.get(cursor)
            if matched is not None:
                if matched == -1:
                    for position in stack:
                        cache[position] = -1
                    return -1
                cursor = matched
                continue
            stack.append(cursor)
        elif char == closers[text[stack[-1]]]:
            position = stack.pop()
            cache[position] = cursor + 1
            if not stack:
                return cursor + 1
        cursor += 1
    for position in stack:
        cache[position] = -1
    return -1


def _unterminated_end(text: str, start: int) -> int:
    newline = text.find("\n", start)
    return len(text) if newline == -1 else newline


def _skip_backstop_spaces(text: str, index: int) -> int:
    while index < len(text) and _is_backstop_space(text[index]):
        index += 1
    return index


_OPERATOR_RE = re.compile(r"[=:]|->")


def _assignment_operator_length(text: str, index: int) -> int:
    if text.startswith(_TWO_CHAR_SEPARATORS, index):
        return 2
    return int(index < len(text) and text[index] in "=:")


_NAME_RUN_RE = re.compile(
    r"[0-9A-Za-z._~%$\[\]+\-" + re.escape(_ZERO_WIDTH) + r"]+"
)


def _assignment_name_end(text: str, index: int) -> int:
    if index < len(text) and text[index] in "\"'":
        closing = _find_closing_quote(text, index)
        return closing + 1 if closing >= 0 else index
    match = _NAME_RUN_RE.match(text, index)
    if match is not None:
        index = match.end()
    while index < len(text) and _is_name_char(text[index]):
        index += 1
    return index


def _is_assignment_head(text: str, index: int) -> bool:
    index = _skip_backstop_spaces(text, index)
    end = _assignment_name_end(text, index)
    return end > index and bool(_assignment_operator_length(text, _skip_backstop_spaces(text, end)))


_BARE_RUN_RE = re.compile(
    r"[^\s\x1c-\x1f,;&?#}\])>\"'<" + re.escape(_ZERO_WIDTH) + r"]+"
)


@lru_cache(maxsize=32)
def _bare_cache(text: str) -> dict[int, int]:
    return {}


def _bare_value_end(text: str, index: int) -> int:
    # Every position inside one bare run shares the run end;
    # memoize per text so dense delimiter-free text stays linear.
    cache = _bare_cache(text)
    cached = cache.get(index)
    if cached is not None:
        return cached
    start = index
    match = _BARE_RUN_RE.match(text, index)
    if match is not None:
        index = match.end()
    while (
        index < len(text)
        and not _is_backstop_space(text[index])
        and text[index] not in _BARE_VALUE_DELIMITERS
    ):
        index += 1
    for position in range(start, index):
        cache[position] = index
    return index


def _folded_token_start(text: str, newline_index: int) -> int | None:
    """Find an indented continuation token, allowing intervening blank lines."""
    index = newline_index + 1
    while index < len(text):
        line_start = index
        while index < len(text) and text[index] in " \t":
            index += 1
        if index == len(text):
            break
        if text[index] == "\n":
            index += 1
            continue
        if index > line_start and text[index] not in "}])>#":
            return index
        break
    return None


_AuthSequence = tuple[int, int, bool, bool]


def _auth_sequence(
    text: str, position: int, cache: dict[int, _AuthSequence]
) -> _AuthSequence:
    """Attribute sequence from position: (end, tail_start, any_nonpublic, any_item).

    Items are name=value attributes separated by commas, semicolons,
    or spaces (folded newlines after a separator continue the
    record). A bare item belongs to the sequence only when an
    attribute follows it; a bare item with no following attribute is
    the tail (tail_start >= 0). &, ?, #, structural closers, and
    unfolded newlines end the sequence cleanly (tail_start == -1).
    Results are memoized per item start so dense assignment text
    stays linear: a sequence starting at a later item reuses the
    cached suffix.
    """
    starts: list[int] = []
    index = position
    end = position
    tail = -1
    any_nonpublic = False
    any_item = False
    while True:
        while index < len(text):
            if text[index] in ",;" or (_is_backstop_space(text[index]) and text[index] != "\n"):
                index += 1
                continue
            if text[index] == "\n":
                previous = index - 1
                while previous >= position and text[previous] in " \t":
                    previous -= 1
                if previous >= position and text[previous] in ",;":
                    index += 1
                    continue
                folded = _folded_token_start(text, index)
                if folded is not None:
                    index = folded
                    continue
            break
        if index >= len(text) or text[index] in "}])>#\n&?":
            break
        cached = cache.get(index)
        if cached is not None:
            cached_end, tail, cached_nonpublic, cached_item = cached
            end = max(end, cached_end)
            any_nonpublic = any_nonpublic or cached_nonpublic
            any_item = any_item or cached_item
            break
        starts.append(index)
        name_end = _assignment_name_end(text, index)
        if name_end == index:
            break
        operator = _skip_backstop_spaces(text, name_end)
        length = _assignment_operator_length(text, operator)
        name = text[index:name_end].strip("\"'")
        if not length:
            following = _value_token_start(text, name_end)
            if (
                following >= len(text)
                or not _is_assignment_head(text, following)
                or any(char in text[name_end:following] for char in "&?")
            ):
                tail = index
                break
            any_item = True
            any_nonpublic = any_nonpublic or _backstop_name_public(name) is None
            end = name_end
            index = name_end
            continue
        value_start = _skip_backstop_spaces(text, operator + length)
        value = _scan_direct_value(text, value_start)
        any_item = True
        any_nonpublic = any_nonpublic or _backstop_name_public(name) is None
        end = value[1] if value else value_start
        index = end
    result = (end, tail, any_nonpublic, any_item)
    for start in starts:
        cache[start] = result
    return result


def _consume_auth_record(
    text: str, position: int, cache: dict[int, _AuthSequence] | None = None
) -> int:
    """Consume an optional scheme and its attribute sequence."""
    first = _scan_direct_value(text, position)
    if first is None:
        return position
    start = position if _is_assignment_head(text, position) else first[1]
    end, _, _, any_item = _auth_sequence(text, start, {} if cache is None else cache)
    return end if any_item else position


@lru_cache(maxsize=16384)
def _scan_direct_value(text: str, position: int) -> tuple[str, int, str] | None:
    """Return the gate text, end, and raw text for a direct value."""
    index = _skip_backstop_spaces(text, position)
    if index >= len(text):
        return None
    char = text[index]
    if char in _EMPTY_VALUE_DELIMITERS or char == "\n":
        return None
    if char in "\"'":
        closing = _find_closing_quote(text, index)
        if closing == -1:
            end = _unterminated_end(text, index)
            return text[index + 1:end], end, text[index:end]
        return text[index + 1:closing], closing + 1, text[index:closing + 1]
    if char == "<":
        closing = text.find(">", index + 1)
        if closing == -1:
            end = _token_end(text, index)
            return text[index:end], end, text[index:end]
        return text[index + 1:closing], closing + 1, text[index:closing + 1]
    if char in "{[(":
        end = _find_matching_close(text, index)
        if end == -1:
            fail_end = _unterminated_end(text, index)
            return text[index:fail_end], fail_end, text[index:fail_end]
        inner = text[index + 1:end - 1] if char == "(" else text[index:end]
        return inner, end, text[index:end]
    end = _bare_value_end(text, index)
    if end == index:
        # A value character exists but cannot be parsed (for
        # example a bare '>'): fail closed to the token end.
        end = _token_end(text, index)
        return text[index:end], end, text[index:end]
    if _is_reference_operand_at(text, index, end):
        # A bare reference operand is the whole whitespace token:
        # the bare run stops at the first ``?``/``#``/``&``, but
        # the token internals belong to the reference, so extents
        # judge operands after the token instead of breaking at
        # a recognized head inside it (FIX-R1-04l).
        end = _consume_reference_operand(text, index)
    return text[index:end], end, text[index:end]


def _scan_value(
    text: str, position: int, cache: dict[int, _AuthSequence] | None = None
) -> tuple[str, int, str] | None:
    candidate = _scan_direct_value(text, position)
    if candidate is None:
        return None
    value, end, raw = candidate
    if value != raw or value.lower() not in _AUTH_SCHEME_WORDS:
        return candidate
    follow = _skip_backstop_spaces(text, end)
    if follow >= len(text) or text[follow] in _EMPTY_VALUE_DELIMITERS:
        return candidate
    combined_end = _consume_auth_record(text, follow, cache)
    if combined_end == follow:
        operand = _scan_direct_value(text, follow)
        if operand is None:
            return candidate
        combined_end = operand[1]
    index = end - len(raw)
    record = text[index:combined_end]
    return record, combined_end, record


def _value_token_start(text: str, index: int) -> int:
    while (
        index < len(text)
        and not text[index].isalnum()
        and text[index] not in "\"'([{<}])>#\n"
    ):
        index += 1
    return index


def _consume_attached_tail(text: str, end: int) -> int:
    while end < len(text) and not _is_backstop_space(text[end]) and text[end] not in "}])>":
        if text[end] in "&?#,;":
            break
        tail_end = _bare_value_end(text, end)
        if tail_end == end:
            break
        end = tail_end
    return end


def _consume_assignment_operand(text: str, start: int) -> int:
    name_end = _assignment_name_end(text, start)
    operator = _skip_backstop_spaces(text, name_end)
    length = _assignment_operator_length(text, operator)
    operand = operator + length
    value = _scan_direct_value(text, _skip_backstop_spaces(text, operand))
    if value is None:
        return operand
    end = value[1]
    if value[2][:1] in "\"'([{<":
        end = _consume_attached_tail(text, end)
    return end


def _record_separator_before(text: str, start: int) -> bool:
    index = start - 1
    while index >= 0 and text[index] in " \t":
        index -= 1
    return index >= 0 and text[index] in ",;"


def _attached_scalar_boundary(text: str, end: int, raw: str) -> bool:
    """Recognize the same-line boundary after an attached bare scalar.

    A reference operand is not a scalar value: operands after
    the reference belong to the extent (FIX-R1-04l).
    """
    start = end - len(raw)
    if _is_reference_operand_at(text, start, end):
        return False
    if end == len(text) or not _is_backstop_space(text[end]) or raw[:1] in "\"'([{<":
        return False
    if not _positions_in(_alnum_positions(text), start, end) or _positions_in(
        _scalar_break_positions(text), start, end
    ):
        return False
    following = _skip_backstop_spaces(text, end)
    return "\n" not in text[end:following]


def _is_reference_head(text: str, start: int) -> bool:
    """True when the assignment head at ``start`` opens a ``://`` reference."""
    name_end = _assignment_name_end(text, start)
    if name_end <= start:
        return False
    operator = _skip_backstop_spaces(text, name_end)
    return operator == name_end and text[operator:operator + 3] == "://"


_REFERENCE_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://", re.ASCII)
_TOKEN_RE = re.compile(r"\S+")


_WHITESPACE_RE = re.compile(r"\s")
_ALNUM_RE = re.compile(f"[{_unicode_class(str.isalnum)}]")
_SCALAR_BREAK_RE = re.compile(r"[:=\s\u200b\u200c\u200d\ufeff]")
_REFERENCE_STRIP_CHARS = "\"'([{<)]}>"


@lru_cache(maxsize=32)
def _whitespace_positions(text: str) -> list[int]:
    return [match.start() for match in _WHITESPACE_RE.finditer(text)]


@lru_cache(maxsize=32)
def _alnum_positions(text: str) -> list[int]:
    return [match.start() for match in _ALNUM_RE.finditer(text)]


@lru_cache(maxsize=32)
def _scalar_break_positions(text: str) -> list[int]:
    return [match.start() for match in _SCALAR_BREAK_RE.finditer(text)]


def _positions_in(positions: list[int], start: int, end: int) -> bool:
    index = bisect_left(positions, start)
    return index < len(positions) and positions[index] < end


_DIGIT_RE = re.compile(f"[{_unicode_class(str.isdigit)}]")
_UPPER_RE = re.compile(f"[{_unicode_class(str.isupper)}]")
_LOWER_RE = re.compile(f"[{_unicode_class(str.islower)}]")
_DOT_RE = re.compile(r"\.")
_EQ_RE = re.compile(r"=")


@lru_cache(maxsize=64)
def _class_positions(text: str, pattern: re.Pattern) -> list[int]:
    return [match.start() for match in pattern.finditer(text)]


def _is_reference_operand(unit: str) -> bool:
    """True when a whole operand unit is one web reference token."""
    core = unit.strip(_REFERENCE_STRIP_CHARS)
    if not core:
        return False
    if not (core.startswith("//") or _REFERENCE_SCHEME.match(core)):
        return False
    return _WHITESPACE_RE.search(core) is None


def _is_reference_operand_at(text: str, start: int, end: int) -> bool:
    """_is_reference_operand(text[start:end]) without rescanning the unit."""
    while start < end and text[start] in _REFERENCE_STRIP_CHARS:
        start += 1
    while end > start and text[end - 1] in _REFERENCE_STRIP_CHARS:
        end -= 1
    if start >= end:
        return False
    if not (
        text.startswith("//", start, end)
        or _REFERENCE_SCHEME.match(text, start, end)
    ):
        return False
    return not _positions_in(_whitespace_positions(text), start, end)


_BACKSTOP_SPACE_RE = re.compile(r"[\s\u200b\u200c\u200d\ufeff]")


@lru_cache(maxsize=32)
def _backstop_space_positions(text: str) -> list[int]:
    return [match.start() for match in _BACKSTOP_SPACE_RE.finditer(text)]


def _token_end(text: str, start: int) -> int:
    """First backstop-space index at or after ``start`` (token end)."""
    positions = _backstop_space_positions(text)
    index = bisect_left(positions, start)
    return positions[index] if index < len(positions) else len(text)


def _consume_reference_operand(text: str, start: int) -> int:
    """End of the whitespace-bounded reference token at ``start``."""
    return _token_end(text, start)


def _is_reference_token_text(token_text: str) -> bool:
    """True when a whitespace token carries a ``://`` reference.

    The scheme run before ``://`` is found by a bounded
    walk-back instead of a regex search, so a long scheme-char
    run stays linear (FIX-R1-04l).
    """
    core = "".join(char for char in token_text if char not in _ZERO_WIDTH)
    index = core.find("://")
    while index > 0:
        cursor = index - 1
        while cursor >= 0:
            char = core[cursor]
            if char.isascii() and char.isalpha():
                return True
            if not (char.isascii() and (char.isalnum() or char in "+.-")):
                break
            cursor -= 1
        index = core.find("://", index + 3)
    stripped = core.lstrip("([{<\"'")
    return len(stripped) > 2 and stripped.startswith("//")


def _limit_mask_end(text: str, start: int, limit: int) -> int:
    """Mask end for a structured operand truncated at ``limit``.

    The returned index ends just after the last non-space character
    before the limit, so mask expansion stops at the whitespace
    before the following reference token instead of expanding into
    it.
    """
    end = limit
    while end > start and _is_backstop_space(text[end - 1]):
        end -= 1
    return max(end, start + 1)


def _extend_value_extent(
    text: str, end: int, *, record: bool, public_mode: bool, web_operand: bool, pending: bool,
    suffix_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool, bool, int], int] | None = None,
    stop_at_ordinary: bool = False, cross_closers: bool = False,
    reference_qualifiers: bool = False, limit: int | None = None,
) -> int:
    """Advance through operands until the current grammar establishes a boundary.

    With ``reference_qualifiers``, a whole ``://`` reference operand
    is a qualifier: the scan continues past it without letting it
    set the structured end, so operands after the reference still
    belong to the extent (FIX-R1-04l). ``limit`` bounds the scan
    before a following reference token; an operand crossing the
    limit is classified on its truncated text.
    """
    visited: list[tuple[int, bool, bool, bool, bool, bool, bool, bool, int]] = []
    structured_end = end
    limit_key = -1 if limit is None else limit
    while end < len(text):
        if suffix_cache is not None:
            key = (
                end, pending, record, public_mode, web_operand, stop_at_ordinary,
                cross_closers, reference_qualifiers, limit_key,
            )
            cached = suffix_cache.get(key)
            if cached is not None:
                if stop_at_ordinary:
                    structured_end = max(structured_end, cached)
                else:
                    end = cached
                break
            visited.append(key)
        start = _value_token_start(text, end)
        gap = text[end:start]
        if start == len(text):
            break
        if limit is not None and start >= limit:
            break
        char = text[start]
        if char == "\n":
            if pending:
                end = start + 1
                continue
            folded = _folded_token_start(text, start)
            if folded is not None:
                start = folded
                # The gap now spans the folded newline; assignment
                # head classification below judges this gap.
                gap = text[end:start]
            elif record and _record_separator_before(text, start):
                end = start + 1
                continue
            else:
                break
        elif char in "}])":
            if cross_closers:
                # Credential-cue segments are line segments: a
                # structural closer does not end the cue segment
                # (FIX-R1-04k). Scheme and assignment extents keep
                # the closer boundary.
                end = start + 1
                continue
            break
        elif char == "#" and (web_operand or _SPACE_GAP_RE.search(gap)):
            # A comment starts after whitespace (or at a web
            # fragment boundary); an attached # is value-internal.
            break
        elif char in "#>":
            end = start + 1
            continue
        if web_operand and any(char in "&?#" for char in gap):
            break

        name_end = _assignment_name_end(text, start)
        operator = _skip_backstop_spaces(text, name_end)
        length = _assignment_operator_length(text, operator)
        if name_end > start and length:
            name = text[start:name_end].strip("\"'")
            reference = _is_reference_head(text, start)
            if reference and (public_mode or reference_qualifiers):
                # A ``://`` reference operand never proves the
                # extent empty or ended: operands after the
                # reference still belong to the extent, so the
                # public gate and the cue scan judge the full
                # post-reference tail (FIX-R1-04l). The reference
                # itself stays governed by the URL layer.
                end = _consume_assignment_operand(text, start)
                if limit is not None and end > limit:
                    structured_end = _limit_mask_end(text, start, limit)
                    break
                pending = False
                continue
            if public_mode:
                break
            if not record and not pending:
                if _backstop_name_public(name) is not None or _backstop_name_credential(name):
                    # A recognized following assignment is gated on
                    # its own extent; consuming it would also make
                    # dense assignment text quadratic.
                    break
                if not reference and not (
                    _SPACE_GAP_RE.search(gap) or any(char in gap for char in ",;&?")
                ):
                    # An unknown head joined by operator characters
                    # alone is peer assignment structure, not a
                    # spaced value tail. A reference operand is
                    # value content even when attached.
                    break
            elif not record and stop_at_ordinary and _backstop_name_public(name) is not None:
                break
            end = _consume_assignment_operand(text, start)
            if limit is not None and end > limit:
                structured_end = _limit_mask_end(text, start, limit)
                break
            structured_end = end
            continue

        value = _scan_direct_value(text, start)
        if value is None:
            # A malformed operand still belongs to the value.
            end = _token_end(text, start)
            if end == start:
                break
            if limit is not None and end > limit:
                structured_end = _limit_mask_end(text, start, limit)
                break
            structured_end = end
            pending = False
            continue
        wrapped = value[2][:1] in "\"'([{<"
        end = value[1]
        if wrapped:
            end = _consume_attached_tail(text, end)
        if limit is not None and end > limit:
            # The operand crosses into the following reference
            # token (a wrapper holding operands on both sides of
            # it): classify the truncated text before the limit.
            core = text[start:limit].strip("\"'([{<)]}> \t")
            if (
                _bearer_opaque(core)
                or _backstop_value_clean(core)
                or "=" in text[start:limit]
            ):
                structured_end = _limit_mask_end(text, start, limit)
            break
        # An attached tail is part of the operand unit: classify
        # the whole unit, so a plain-content wrapper with a
        # structured tail ("correct"NV) is not a qualifier.
        unit = text[start:end]
        if reference_qualifiers and _is_reference_operand_at(text, start, end):
            # The reference token is one qualifier operand in the
            # segment: it neither sets the structured end nor
            # breaks the scan to later operands (FIX-R1-04l).
            pending = False
            continue
        unit_structured = (
            _bearer_opaque(unit.strip("\"'([{<)]}>"))
            or _backstop_value_clean(value[2])
            or _backstop_value_clean(value[0])
            or "=" in unit
        )
        structured = wrapped or unit_structured
        if stop_at_ordinary and wrapped and not unit_structured:
            # A qualifier group does not start the scheme operand, so
            # a following newline still belongs to the value.
            continue
        if structured:
            structured_end = end
            if "=" not in unit:
                pending = False
        elif not stop_at_ordinary:
            pending = False
        # Ordinary words do not extend a scheme mask, but they do not
        # end the scan: a later structured or opaque operand in the
        # same segment still belongs to the scheme value.
    if stop_at_ordinary:
        end = structured_end
    if suffix_cache is not None:
        for position in visited:
            # A suffix may contain no structured operand of its own.
            suffix_cache[position] = -1 if stop_at_ordinary and end <= position[0] else end
    return end


def _scan_value_extent(
    text: str, position: int, *, credential: bool, authorization: bool = False,
    web_operand: bool = False, cache: dict[int, _AuthSequence] | None = None,
    cross_closers: bool = False,
    suffix_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool, bool, int], int] | None = None,
    limit: int | None = None, reference_qualifiers: bool = False,
) -> tuple[str, int, str] | None:
    """Read the complete operand before deciding whether it needs masking."""
    start = _skip_backstop_spaces(text, position)
    first = _scan_direct_value(text, start)
    if first is None:
        while start < len(text) and not text[start].isalnum() and text[start] not in "\"'([{<":
            start += 1
        if _is_assignment_head(text, start):
            name_end = _assignment_name_end(text, start)
            if _backstop_name_public(text[start:name_end].strip("\"'")) is not None:
                # A delimiter or newline before a proven public
                # assignment boundary proves the value empty
                # (token=&page=2); the public assignment is gated
                # on its own extent.
                return None
        else:
            first = _scan_direct_value(text, start)
            if first is None:
                return None

    record = authorization
    end = start
    pending = True
    first_gate = first_end = None
    if not credential and start == position and _is_assignment_head(text, start):
        # An attached assignment-shaped operand is the public value
        # itself (from:C:value), not a following assignment: consume
        # it so the strict gate judges the whole operand.
        end = _consume_assignment_operand(text, start)
        pending = False
    # A ``://`` reference opening the value is consumed by the
    # extent scan as a reference operand (never a boundary
    # proving the value empty), with the value still pending so
    # inner assignments after it belong to the extent.
    if first is not None and not _is_assignment_head(text, start):
        first_gate, end, raw = first
        first_end = end
        if credential and raw == first_gate and first_gate.lower() in _AUTH_SCHEME_WORDS:
            record = True
        else:
            if credential and not record and start == position and _attached_scalar_boundary(text, end, raw):
                return first
            if raw[:1] in "\"'([{<":
                end = _consume_attached_tail(text, end)
                if (
                    credential
                    and not record
                    and start == position
                    and not (_backstop_value_clean(raw) or _backstop_value_clean(first_gate))
                ):
                    # An attached wrapped operand extends to the
                    # last structured/opaque operand (FIX-R1-04k):
                    # ordinary prose after it survives, while a
                    # credential-shaped spaced tail masks. Quoted
                    # operands extend exactly like paren, bracket,
                    # brace, and angle operands. A spaced wrapped
                    # operand and a marker operand still extend to
                    # the boundary below.
                    extended = _extend_value_extent(
                        text, end, record=False, public_mode=False,
                        web_operand=web_operand, pending=False,
                        suffix_cache=suffix_cache, stop_at_ordinary=True,
                        cross_closers=cross_closers,
                        reference_qualifiers=reference_qualifiers, limit=limit,
                    )
                    gate = first_gate if extended == end else text[start:extended]
                    return gate, extended, text[start:extended]
            pending = False

    end = _extend_value_extent(
        text, end, record=record, public_mode=not credential,
        web_operand=web_operand, pending=pending,
        suffix_cache=suffix_cache, cross_closers=cross_closers,
        reference_qualifiers=reference_qualifiers, limit=limit,
    )
    if end == start:
        return "", start, ""
    if not credential and first_end is not None:
        # An existing redaction next to a public scalar is a separate
        # field segment: a tail of separators plus the exact marker
        # proves the scalar's extent ended at the first operand.
        if text[first_end:end].strip(" ,;&?#") == _REDACTED_PATH:
            end = first_end
    raw = text[start:end]
    gate = first_gate if first_gate is not None and end == first_end else raw
    return gate, end, raw


def _expand_mask_span(
    text: str, start: int, end: int,
    bounds: tuple[list[int], list[int]] | None = None,
) -> tuple[int, int]:
    """Coarse masking: expand to the containing segment (FIX-R1-04f)."""
    if bounds is not None:
        start_bounds, end_bounds = bounds
        index = bisect_left(start_bounds, start)
        expanded_start = start_bounds[index - 1] + 1 if index else 0
        index = bisect_left(end_bounds, end)
        expanded_end = end_bounds[index] if index < len(end_bounds) else len(text)
        return expanded_start, expanded_end
    expanded_start = start
    while (
        expanded_start > 0
        and not _is_backstop_space(text[expanded_start - 1])
        and text[expanded_start - 1] not in "&;?#"
    ):
        expanded_start -= 1
    expanded_end = end
    while (
        expanded_end < len(text)
        and not _is_backstop_space(text[expanded_end])
        and text[expanded_end] not in "&;?#,"
    ):
        expanded_end += 1
    return expanded_start, expanded_end


def _segment_bounds(text: str) -> tuple[list[int], list[int]]:
    """Boundary positions for _expand_mask_span, built once per scan."""
    start_bounds: list[int] = []
    end_bounds: list[int] = []
    for index, char in enumerate(text):
        if _is_backstop_space(char):
            start_bounds.append(index)
            end_bounds.append(index)
        elif char in "&;?#":
            start_bounds.append(index)
            end_bounds.append(index)
        elif char == ",":
            end_bounds.append(index)
    return start_bounds, end_bounds


def _scan_assignments(
    text: str, *, glued: bool = False
) -> list[tuple[int, int, int]]:
    """Find credential and public-gated assignments in one view."""
    masks: list[tuple[int, int, int]] = []
    if not any(separator in text for separator in ("=", ":", "->")):
        return masks
    openers = _name_openers(text)
    web = _web_references(text)
    cache: dict[int, _AuthSequence] = {}
    suffix_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    name_cache: dict[str, tuple[int, str, bool, bool, bool, str | None]] = {}

    def name_left_at(position: int) -> tuple[int, str, bool, bool, bool, str | None] | None:
        window_start = max(0, position - 128)
        window = text[window_start:position]
        cached = name_cache.get(window)
        if cached is not None:
            offset, name, joined, credential, authorization, public = cached
            return position - offset, name, joined, credential, authorization, public
        info = _scan_name_left(text, position, openers, glued=glued)
        if info is not None and info[0] > window_start:
            name_cache[window] = (position - info[0], info[1], info[2], info[3], info[4], info[5])
        return info

    index = 0
    while index < len(text):
        operator = _OPERATOR_RE.search(text, index)
        if operator is None:
            break
        index = operator.start()
        separator_length = _assignment_operator_length(text, index)
        name_info = name_left_at(index)
        if name_info is None:
            index += separator_length
            continue
        name_start, name, joined_credential, name_credential, name_authorization, name_public = name_info
        credential = joined_credential or name_credential
        public = None if credential or glued else name_public
        if not credential and public is None:
            index += separator_length
            continue
        value_info = _scan_value_extent(
            text, index + separator_length, credential=credential,
            authorization=credential and name_authorization,
            web_operand=_web_reference_at(web, index) is not None,
            cache=cache, suffix_cache=suffix_cache,
        )
        if value_info is None:
            index += separator_length
            continue
        gate_text, value_end, raw_text = value_info
        if (
            (not gate_text and not raw_text.strip("\"'"))
            or _backstop_value_clean(gate_text)
            or _backstop_value_clean(raw_text)
            or (
                public is not None
                and _value_is_clean_public(gate_text, public)
                and (text[index] != ":" or not _is_opaque_name(gate_text, bare=True))
            )
        ):
            index += separator_length
            continue
        masks.append((name_start, value_end, index))
        # Jump over the masked span, except for an operator inside
        # it that belongs to the same split name (its name reaches
        # back to this mask's name start): the real operator of
        # {t:o:k:e:n: NV} lies inside the intermediate mask, and
        # its value extends past it. Peer operators inside the span
        # start their own names and stay jumped over.
        operator_index = index
        index = value_end
        candidate = None
        cursor = operator_index + separator_length
        while cursor < value_end:
            operator = _OPERATOR_RE.search(text, cursor)
            if operator is None or operator.start() >= value_end:
                break
            cursor = operator.start()
            op_length = _assignment_operator_length(text, cursor)
            info = name_left_at(cursor)
            if info is not None and info[0] <= name_start:
                cand_credential = info[2] or info[3]
                cand_public = None if cand_credential or glued else info[5]
                if cand_credential or cand_public is not None:
                    candidate = cursor
                    break
            cursor += op_length
        if candidate is not None:
            index = candidate
    return masks


def _scan_auth_schemes(text: str) -> list[tuple[int, int]]:
    """Find authorization records and scan past ordinary words for scheme operands."""
    masks: list[tuple[int, int]] = []
    cache: dict[int, _AuthSequence] = {}
    suffix_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    # Character-class positions make operand classification O(log n)
    # per candidate instead of rescanning nested wrapper text.
    digit_positions = _class_positions(text, _DIGIT_RE)
    upper_positions = _class_positions(text, _UPPER_RE)
    lower_positions = _class_positions(text, _LOWER_RE)
    dot_positions = _class_positions(text, _DOT_RE)
    eq_positions = _class_positions(text, _EQ_RE)

    def opaque_range(start: int, end: int) -> bool:
        return (
            _positions_in(digit_positions, start, end)
            or _positions_in(dot_positions, start, end)
            or (
                _positions_in(upper_positions, start, end)
                and _positions_in(lower_positions, start, end)
            )
        )

    def eq_range(start: int, end: int) -> bool:
        return _positions_in(eq_positions, start, end)

    for match in _SCHEME_WORD.finditer(text):
        scheme = match.group(1).lower()
        index = _skip_backstop_spaces(text, match.end())
        separated = index != match.end()
        public_assignment = scheme in _PUBLIC_PARAMETER_NAMES and text[index:index + 1] in (":", "=")
        assigned = text[index:index + 1] in (":", "=")
        if assigned:
            index = _skip_backstop_spaces(text, index + 1)
            separated = True
        if assigned and _is_assignment_head(text, index):
            head_name = text[index:_assignment_name_end(text, index)].strip("\"'")
            if (
                _backstop_name_public(head_name) is not None
                or _backstop_name_credential(head_name)
            ):
                # A recognized following assignment is gated or
                # masked by the assignment scan on its own extent.
                continue
            # An unknown assignment head opening a scheme value is
            # a structured operand: consume it, then extend to the
            # last structured operand so trailing prose survives.
            head_end = _consume_assignment_operand(text, index)
            extent_end = _extend_value_extent(
                text, head_end, record=False, public_mode=False,
                web_operand=False, pending=False, suffix_cache=suffix_cache,
                stop_at_ordinary=True,
            )
            if extent_end > index and not _backstop_value_clean(text[index:extent_end]):
                masks.append((index, extent_end))
            continue
        # A slash attached to the scheme word can continue a bare path.
        if index >= len(text) or (not separated and text[index] == "/"):
            continue
        candidate = _scan_value(text, index, cache)
        if candidate is None or (not separated and text[index] not in "\"'([{<"):
            retry = _value_token_start(text, index)
            if index < retry < len(text) and text[retry] not in "}])>#":
                if assigned and _is_assignment_head(text, retry):
                    head_name = text[retry:_assignment_name_end(text, retry)].strip("\"'")
                    if (
                        _backstop_name_public(head_name) is None
                        and not _backstop_name_credential(head_name)
                    ):
                        head_end = _consume_assignment_operand(text, retry)
                        extent_end = _extend_value_extent(
                            text, head_end, record=False, public_mode=False,
                            web_operand=False, pending=False,
                            suffix_cache=suffix_cache, stop_at_ordinary=True,
                        )
                        if extent_end > retry and not _backstop_value_clean(
                            text[retry:extent_end]
                        ):
                            masks.append((retry, extent_end))
                    continue
                retry_candidate = _scan_value(text, retry, cache)
                if retry_candidate is not None:
                    index = retry
                    candidate = retry_candidate
                    separated = True
        if candidate is None or (not separated and text[index] not in "\"'([{<>"):
            continue
        gate, end, raw = candidate
        while raw.startswith(("(", "[", "{")):
            # A wrapped group is a qualifier when it is not itself
            # opaque or record-like; the scan advances past
            # qualifier groups to the first real operand. An opaque
            # wrapped group is the operand itself. An attached tail
            # is part of the unit: (correct)NV is not a qualifier.
            unit_end = _consume_attached_tail(text, end)
            following = _value_token_start(text, unit_end)
            if following >= len(text) or text[following] in "}])>#\n":
                break
            if _is_assignment_head(text, following):
                break
            next_value = _scan_value(text, following, cache)
            if next_value is None or following <= index:
                break
            next_gate, _, next_raw = next_value
            current_qualifier = not (
                _backstop_value_clean(raw)
                or eq_range(index, unit_end)
                or opaque_range(index, unit_end)
            )
            # Only a qualifier group advances: an opaque wrapped
            # group is the operand itself, and advancing past it
            # would leave it outside an assigned scheme mask.
            if not current_qualifier:
                break
            index = following
            gate, end, raw = next_value
        if public_assignment and _value_is_clean_public(gate, scheme):
            continue
        if _backstop_value_clean(raw) or _backstop_value_clean(gate):
            extent = _scan_value_extent(text, index, credential=True, cache=cache, suffix_cache=suffix_cache)
            if extent is not None and not (_backstop_value_clean(extent[0]) or _backstop_value_clean(extent[2])):
                masks.append((index, extent[1]))
            continue
        record_end = 0
        following = _value_token_start(text, end)
        if not assigned and ("=" in gate or _is_assignment_head(text, following)):
            # An assigned scheme word (token=NV) is governed by the
            # assignment scan; record consumption here is for bare
            # scheme operands only.
            attr_start = index if _is_assignment_head(text, index) else end
            first_name_end = _assignment_name_end(text, attr_start)
            first_name = text[attr_start:first_name_end].strip("\"'")
            if not (scheme == "token" and _backstop_name_public(first_name) is not None):
                seq_end, _, _, any_item = _auth_sequence(text, attr_start, cache)
                if any_item:
                    record_end = seq_end
        unit_end = _consume_attached_tail(text, end) if raw[:1] in "\"'([{<" else end
        if eq_range(index, unit_end) or raw[:1] in "\"'([{<>" or opaque_range(index, unit_end) or record_end > index:
            if not (
                assigned and index == match.end() + 1
                and _attached_scalar_boundary(text, end, raw)
            ):
                # A qualifier group is not the scheme operand yet:
                # the operand is still pending across newlines.
                # Attached wrapped operands extend like spaced
                # operands (FIX-R1-04k); only the attached bare
                # scalar boundary (residual D) suppresses extension.
                operand_pending = raw[:1] in "([{" and not (
                    eq_range(index, unit_end)
                    or opaque_range(index, unit_end)
                    or _backstop_value_clean(raw)
                )
                end = _extend_value_extent(
                    text, max(end, record_end), record=False,
                    public_mode=False, web_operand=False, pending=operand_pending,
                    suffix_cache=suffix_cache, stop_at_ordinary=True,
                )
            masks.append((match.start() if not assigned else index, end))
        elif not (
            assigned and index > 0 and text[index - 1] in ":="
            and _attached_scalar_boundary(text, end, raw)
        ):
            extended_end = _extend_value_extent(
                text, end, record=False, public_mode=False, web_operand=False, pending=False,
                suffix_cache=suffix_cache, stop_at_ordinary=True,
            )
            if extended_end > end:
                masks.append((match.start() if not assigned else index, extended_end))
    return masks


def _view_decoded(view: tuple[str, list[tuple[int, int]]]) -> tuple[str, list[tuple[int, int]]]:
    """One percent-decode round carrying original spans (FIX-R1-04f)."""
    text, spans = view
    chars: list[str] = []
    mapped: list[tuple[int, int]] = []
    index = 0
    while index < len(text):
        char = text[index]
        if (
            char == "%"
            and index + 2 < len(text)
            and text[index + 1] in _HEX_DIGITS
            and text[index + 2] in _HEX_DIGITS
        ):
            group_end = index
            payload = bytearray()
            while (
                group_end + 2 < len(text)
                and text[group_end] == "%"
                and text[group_end + 1] in _HEX_DIGITS
                and text[group_end + 2] in _HEX_DIGITS
            ):
                payload.append(int(text[group_end + 1:group_end + 3], 16))
                group_end += 3
            span = (spans[index][0], spans[group_end - 1][1])
            for decoded_char in bytes(payload).decode("utf-8", "replace"):
                chars.append(decoded_char)
                mapped.append(span)
            index = group_end
        elif char == "+":
            chars.append(" ")
            mapped.append(spans[index])
            index += 1
        else:
            chars.append(char)
            mapped.append(spans[index])
            index += 1
    return "".join(chars), mapped


_BackstopView = tuple[str, list[tuple[int, int]]]


@lru_cache(maxsize=4096)
def _is_format_char(char: str) -> bool:
    return (
        unicodedata.category(char) in ("Cf", "Mn", "Me")
        or char in _FORMAT_EXTRA
        or 0xFE00 <= ord(char) <= 0xFE0F
        or 0xE0100 <= ord(char) <= 0xE01EF
    )


def _view_entity_decoded(view: _BackstopView) -> _BackstopView:
    text, spans = view
    chars: list[str] = []
    mapped: list[tuple[int, int]] = []
    cursor = 0
    for match in _ENTITY_RE.finditer(text):
        body = match.group(1)
        if body.startswith("#"):
            digits = body[1:].rstrip(";")
            base = 10
            if digits[:1] in ("x", "X"):
                digits = digits[1:]
                base = 16
            # Drop leading zeroes before converting, including decimal Unicode zeroes.
            digits = digits.lstrip("0") if base == 16 else digits
            if base == 10:
                digits = "".join(str(unicodedata.decimal(char)) for char in digits).lstrip("0")
            codepoint = int(digits or "0", base) if len(digits) <= 7 else 0
            decoded = chr(codepoint) if 0 < codepoint <= 0x10FFFF and not (
                0xD800 <= codepoint <= 0xDFFF
            ) else None
        else:
            decoded = _HTML5_ENTITIES.get(body)
        if decoded is None:
            continue
        start, end = match.span()
        chars.extend((text[cursor:start], decoded))
        mapped.extend(spans[cursor:start])
        mapped.extend([(spans[start][0], spans[end - 1][1])] * len(decoded))
        cursor = end
    chars.append(text[cursor:])
    mapped.extend(spans[cursor:])
    return "".join(chars), mapped


def _view_escape_decoded(view: _BackstopView) -> _BackstopView:
    text, spans = view
    chars: list[str] = []
    mapped: list[tuple[int, int]] = []
    index = 0
    while index < len(text):
        prefix = text[index:index + 2]
        width = {"\\u": 4, "\\x": 2}.get(prefix, 0)
        end = index + 2 + width
        if width and end <= len(text):
            digits = text[index + 2:end]
            if all(char in _HEX_DIGITS for char in digits):
                chars.append(chr(int(digits, 16)))
                mapped.append((spans[index][0], spans[end - 1][1]))
                index = end
                continue
        chars.append(text[index])
        mapped.append(spans[index])
        index += 1
    return "".join(chars), mapped


def _view_nfkc_folded(view: _BackstopView) -> _BackstopView:
    """Per-character NFKC folding carrying original spans (FIX-R1-04g).

    Compatibility equivalents (fullwidth, mathematical alphanumeric,
    circled forms) fold to their ordinary spelling for detection
    only; the fold never grants allowlist admission, which stays
    exact on the URL layer.
    """
    text, spans = view
    chars: list[str] = []
    mapped: list[tuple[int, int]] = []
    for char, span in zip(text, spans):
        folded = unicodedata.normalize("NFKC", char)
        chars.append(folded)
        mapped.extend([span] * len(folded))
    return "".join(chars), mapped


def _decode_until_stable(
    text: str, *, prestrip: bool = False
) -> tuple[_BackstopView, bool]:
    view = (text, [(index, index + 1) for index in range(len(text))])
    if prestrip:
        # Delete whitespace, format and presentation characters
        # before decoding, so an encoding split by such characters
        # (an entity or percent triple with a zero-width character
        # inside it) still decodes.
        kept = [
            (char, span) for char, span in zip(view[0], view[1])
            if char.isalnum() or char in _NAME_GLUE_KEEP or char == "\\"
            or any(c.isalnum() for c in unicodedata.normalize("NFKC", char))
        ]
        view = "".join(char for char, _ in kept), [span for _, span in kept]
    for _ in range(_MAX_NORMALIZE_ROUNDS):
        decoded = _view_nfkc_folded(
            _view_entity_decoded(_view_escape_decoded(_view_decoded(view)))
        )
        if decoded[0] == view[0]:
            return view, True
        view = decoded
    return view, False


def _view_format_spaced(view: _BackstopView) -> _BackstopView:
    text, spans = view
    return "".join(
        " " if _is_format_char(char) or char in _MARKDOWN_CHARS else _CURLY_QUOTES.get(char, char)
        for char in text
    ), spans


def _view_markup_stripped(view: _BackstopView) -> _BackstopView:
    text, spans = view
    pieces: list[str] = []
    mapped: list[tuple[int, int]] = []
    cursor = 0
    for start, end in _markup_spans(text):
        pieces.append(text[cursor:start])
        mapped.extend(spans[cursor:start])
        cursor = end
    pieces.append(text[cursor:])
    mapped.extend(spans[cursor:])
    return "".join(pieces), mapped


def _view_name_glued(view: _BackstopView, *, keep_spaces: bool = True) -> _BackstopView:
    kept = [
        (char, span) for char, span in zip(*view)
        if char.isalnum() or char in _NAME_GLUE_KEEP or (keep_spaces and char.isspace())
    ]
    return "".join(char for char, _ in kept), [span for _, span in kept]


def _view_glued(view: _BackstopView) -> _BackstopView:
    return _view_name_glued(view, keep_spaces=False)


def _view_presentation_deleted(view: _BackstopView) -> _BackstopView:
    """Delete format/presentation characters, keep whitespace (FIX-R1-04g).

    A scheme word or name split by a format character or markdown
    emphasis (Bas<ZWSP>ic, Ba**sic**) rejoins here while the
    whitespace separating it from its operand survives.
    """
    text, spans = view
    kept = [
        (char, span) for char, span in zip(text, spans)
        if not (_is_format_char(char) or char in _MARKDOWN_CHARS)
    ]
    return "".join(char for char, _ in kept), [span for _, span in kept]


def _is_operand_token_char(char: str) -> bool:
    return char.isalnum() or char in "._~%+-"


def _view_operand(view: _BackstopView) -> _BackstopView:
    text, spans = view
    return "".join(
        char if _is_operand_token_char(char) or char in "=:;,&?#/" else " "
        for char in text
    ), spans


def _view_restore_spaces(view: _BackstopView, original: str) -> _BackstopView:
    """Restore operand boundaries deleted while recovering split encodings."""
    text, spans = view
    chars: list[str] = []
    mapped: list[tuple[int, int]] = []
    previous = 0
    for char, (start, end) in zip(text, spans):
        for index in range(previous, start):
            if original[index].isspace():
                chars.append(original[index])
                mapped.append((index, index + 1))
        chars.append(char)
        mapped.append((start, end))
        previous = end
    return "".join(chars), mapped


def _backstop_views(
    text: str,
) -> tuple[list[tuple[_BackstopView, str]] | None, list[tuple[_BackstopView, str, bool]]]:
    decoded, stable = _decode_until_stable(text)
    prestripped, prestrip_stable = _decode_until_stable(text, prestrip=True)
    if not stable or not prestrip_stable:
        return None, []
    unique: list[tuple[_BackstopView, str]] = []
    operands: list[tuple[_BackstopView, str, bool]] = []
    seen: set[str] = set()
    bases = [(decoded, False)]
    if prestripped[0] != decoded[0]:
        bases.append((prestripped, True))
    for base, glued in bases:
        markup = _view_markup_stripped(base)
        operand = _view_operand(base)
        # The operand view shares the base view's length and spans;
        # the base text carries the quotes, wrappers, and newlines
        # the unified extent machinery needs (FIX-R1-04k).
        operands.append((operand, base[0], glued))
        for view, kind in (
            (_view_format_spaced(base), "plain"),
            (_view_presentation_deleted(base), "plain"),
            (markup, "plain"),
            (_view_presentation_deleted(markup), "plain"),
            (_view_name_glued(markup), "plain"),
            (_view_glued(markup), "glued"),
        ):
            if view[0] not in seen:
                seen.add(view[0])
                unique.append((view, "glued" if glued else kind))
    if len(bases) > 1:
        restored = _view_name_glued(_view_markup_stripped(_view_restore_spaces(prestripped, text)))
        if restored[0] not in seen:
            unique.append((restored, "plain"))
    return unique, operands


def _operand_tokens(text: str) -> list[tuple[int, int, str]]:
    tokens: list[tuple[int, int, str]] = []
    index = 0
    while index < len(text):
        if not _is_operand_token_char(text[index]):
            index += 1
            continue
        start = index
        while index < len(text) and _is_operand_token_char(text[index]):
            index += 1
        tokens.append((start, index, text[start:index]))
    return tokens


def _cue_joined_names(normalized: list[str], boundaries: list[bool]) -> dict[int, int]:
    """Find credential occurrences crossing token boundaries in each run."""
    joined: dict[int, int] = {}
    run_start = 0
    for run_end, boundary in enumerate([*boundaries, True]):
        if not boundary:
            continue
        if run_end - run_start > 1:
            owners: list[int] = []
            offsets = [0]
            for index in range(run_start, run_end):
                owners.extend([index] * len(normalized[index]))
                offsets.append(len(owners))
            spelling = "".join(normalized[run_start:run_end])
            # Check overlaps as well, e.g. when one credential ends where
            # another credential begins.
            for match in _CREDENTIAL_OCCURRENCE.finditer(spelling):
                first, last = owners[match.start()], owners[match.end(1) - 1]
                if first == last:
                    continue
                full_start = offsets[first - run_start]
                full_end = offsets[last - run_start + 1]
                if (
                    full_end - full_start <= _MAX_EXCEPTION_LENGTH
                    and spelling[full_start:full_end] in _CREDENTIAL_NAME_EXCEPTIONS
                ):
                    continue
                joined.setdefault(first, last)
        run_start = run_end
    return joined


def _is_reference_path_gap(text: str, start: int, gap: str) -> bool:
    if gap != "/":
        return False
    head = start
    while head > 0 and not text[head - 1].isspace() and text[head - 1] not in "?#&;":
        head -= 1
    prefix = text[head:start]
    if _SCHEME.match(prefix) and "://" in prefix:
        return True
    host, slash, _ = prefix.partition("/")
    return bool(slash and (_is_host_like(host) or prefix.startswith("//")))


def _scan_credential_cues(
    view_text: str, spans: list[tuple[int, int]], original_text: str, *, glued: bool,
    base_text: str,
) -> list[tuple[int, int]]:
    """Mask structured or opaque operands that follow a credential cue.

    Cue detection runs on the operand-token view; every mask extent
    comes from the unified extent machinery shared with the scheme
    and assignment scans (FIX-R1-04k): operator cues use
    ``_scan_value_extent`` and no-operator cues use
    ``_extend_value_extent(stop_at_ordinary=True)`` on the base view
    text, which preserves quotes, wrappers, and newlines at the
    operand view's indices. Quoted operands are wrapped operands in
    extent computation: opaque quoted operands set the structured
    end, plain-content quoted operands are qualifiers that keep the
    operand pending without breaking the scan. Cue segments cross
    structural closers (``cross_closers=True``); scheme and
    assignment extents keep the closer boundary.
    """
    tokens = _operand_tokens(view_text)
    size = len(tokens)
    references = _web_references(original_text)
    ends = {end for _, end, _ in tokens}
    normalized = [_normalized_name(token) for _, _, token in tokens]
    operator_after: list[int] = []
    boundaries: list[bool] = []
    for index, (start, end, _) in enumerate(tokens):
        previous = tokens[index - 1][1] if index else 0
        gap = view_text[previous:start]
        boundaries.append(any(char in gap for char in "=:;&#?"))
        operator = _skip_backstop_spaces(view_text, end)
        length = _assignment_operator_length(view_text, operator)
        operator_after.append(operator + length if length else -1)
    next_operator = operator_after[:]
    # First token at or after each index that carries an operator
    # (the operator owner), and prefix counts of structured tokens
    # and non-empty-normalized tokens, so per-cue operator checks
    # stay O(1) instead of walking to the owner each time.
    next_owner = [-1] * (size + 1)
    next_value = [size] * (size + 1)
    for index in range(size - 1, -1, -1):
        if normalized[index]:
            next_value[index] = index
        else:
            next_value[index] = next_value[index + 1]
        if operator_after[index] >= 0:
            next_owner[index] = index
        elif index + 1 < size and not boundaries[index + 1]:
            next_owner[index] = next_owner[index + 1]
        following = index + 1
        if following == size:
            continue
        if next_operator[index] < 0 and not boundaries[following]:
            next_operator[index] = next_operator[following]
    structured_prefix = [0] * (size + 1)
    # URL-skip blocking counts credential-shaped operands only
    # (digit or mixed-case, or marker): dot-only filename tokens
    # are path structure, not cue operands.
    blocking_prefix = [0] * (size + 1)
    named_prefix = [0] * (size + 1)
    for index, (_, _, token) in enumerate(tokens):
        structured_prefix[index + 1] = structured_prefix[index] + (
            normalized[index] == "redactedpath" or _bearer_opaque(token)
        )
        if token.isascii():
            blocking = (
                _ASCII_DIGIT_RE.search(token) is not None
                or (
                    _ASCII_UPPER_RE.search(token) is not None
                    and _ASCII_LOWER_RE.search(token) is not None
                )
            )
        else:
            blocking = any(ch.isdigit() for ch in token) or (
                any(ch.isupper() for ch in token)
                and any(ch.islower() for ch in token)
            )
        blocking_prefix[index + 1] = blocking_prefix[index] + (
            normalized[index] == "redactedpath" or blocking
        )
        named_prefix[index + 1] = named_prefix[index] + bool(normalized[index])
    # Whitespace-segment lookup for the URL path-context check:
    # segment bounds via bisect over precomputed space positions,
    # and token original starts for segment membership.
    space_positions = [
        position for position, char in enumerate(base_text) if _is_backstop_space(char)
    ]
    token_orig_starts = [spans[tok_start][0] for tok_start, _, _ in tokens]
    separator_prefix = [0] * (len(base_text) + 1)
    for position, char in enumerate(base_text):
        separator_prefix[position + 1] = separator_prefix[position] + (
            char in "/\\⁄⧵"
        )
    # Reference-path gap verdicts memoize per segment head: the
    # scheme colon, first "://", first slash, and host verdict are
    # fixed per segment, so slash-dense text stays linear.
    ref_bounds = [
        position for position, char in enumerate(view_text)
        if char.isspace() or char in "?#&;"
    ]
    ref_gap_cache: dict[int, tuple[int, int, int, bool]] = {}

    def _ref_path_gap(start: int, gap: str) -> bool:
        if gap != "/":
            return False
        bound_index = bisect_left(ref_bounds, start)
        head = ref_bounds[bound_index - 1] + 1 if bound_index else 0
        cached = ref_gap_cache.get(head)
        if cached is None:
            # Bound segment searches to the segment: an unbounded
            # find per segment rescans the remaining text.
            seg_limit = (
                ref_bounds[bound_index]
                if bound_index < len(ref_bounds) else len(view_text)
            )
            scheme_match = _SCHEME.match(view_text, head)
            colon_pos = scheme_match.end() - 1 if scheme_match else -1
            url_pos = view_text.find("://", head, seg_limit)
            slash_pos = view_text.find("/", head, seg_limit)
            host_verdict = bool(
                slash_pos >= 0
                and (
                    _is_host_like(view_text[head:slash_pos])
                    or view_text[head:head + 2] == "//"
                )
            )
            cached = (colon_pos, url_pos, slash_pos, host_verdict)
            ref_gap_cache[head] = cached
        colon_pos, url_pos, slash_pos, host_verdict = cached
        if 0 <= colon_pos < start and 0 <= url_pos and url_pos + 3 <= start:
            return True
        return slash_pos >= 0 and slash_pos < start and host_verdict
    joined_names = _cue_joined_names(normalized, boundaries)
    masks: list[tuple[int, int]] = []
    stop_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    nonstop_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    marker_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    operator_cache: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    operator_cache_orig: dict[tuple[int, bool, bool, bool, bool, bool, bool], int] = {}
    auth_cache: dict[int, _AuthSequence] = {}
    auth_cache_orig: dict[int, _AuthSequence] = {}

    chain_cache: dict[tuple[int, bool, bool], tuple[int, int]] = {}
    # Original-text segment bounds (space or &;?#,), precomputed
    # once so glued segment clamps stay O(log n) per cue instead
    # of rescanning the segment for every cue in it.
    seg_bounds = _segment_bounds(original_text)[1] if glued else []

    def _seg_start(position: int) -> int:
        index = bisect_left(seg_bounds, position)
        return seg_bounds[index - 1] + 1 if index else 0

    def _seg_end(position: int) -> int:
        index = bisect_left(seg_bounds, position)
        return seg_bounds[index] if index < len(seg_bounds) else len(original_text)

    def _token_chain_end(
        cue_index: int, *, stop_at_ordinary: bool, web_operand: bool
    ) -> tuple[int, int]:
        # Operand-token extent for views whose operand definition is
        # the operand token (path-context cues, glued views): the
        # last structured token end in stop mode, the last token end
        # before a boundary otherwise. Boundaries: comment starts,
        # unindented newlines, recognized assignment heads (gated
        # on their own extent), and web peer separators. Boundary
        # and structured status are fixed per token (a token is an
        # assignment value exactly when its predecessor carries an
        # operator), so suffix results memoize per token index.
        def boundary(following: int) -> bool:
            tok_start, _, tok = tokens[following]
            orig_gap = original_text[
                spans[tokens[following - 1][1] - 1][1]:spans[tok_start][0]
            ]
            if "#" in orig_gap and (web_operand or _SPACE_GAP_RE.search(orig_gap)):
                return True
            if web_operand and any(char in orig_gap for char in "&?"):
                return True
            if "\n" in orig_gap and orig_gap[orig_gap.rindex("\n") + 1:] == "":
                return True
            return operator_after[following] >= 0 and (
                _backstop_name_public(tok) is not None
                or _backstop_name_credential(tok)
            )

        def structured(following: int) -> bool:
            return (
                operator_after[following - 1] >= 0
                or normalized[following] == "redactedpath"
                or _bearer_opaque(tokens[following][2])
            )

        start = cue_index + 1
        key = (start, stop_at_ordinary, web_operand)
        if key in chain_cache:
            return chain_cache[key]
        stack: list[int] = []
        following = start
        while following < size:
            if (following, stop_at_ordinary, web_operand) in chain_cache:
                break
            if boundary(following):
                chain_cache[(following, stop_at_ordinary, web_operand)] = (-1, -1)
                break
            stack.append(following)
            following += 1
        last_end, last_structured = chain_cache.get(
            (following, stop_at_ordinary, web_operand), (-1, -1)
        )
        for position in reversed(stack):
            # Reverse walk: the first structured (or, in non-stop
            # mode, any) token met is the farthest one; nearer
            # tokens must not overwrite its end.
            if structured(position):
                if last_structured < 0:
                    last_structured = position
                if stop_at_ordinary and last_end < 0:
                    last_end = tokens[position][1]
            if not stop_at_ordinary and last_end < 0:
                last_end = tokens[position][1]
            chain_cache[(position, stop_at_ordinary, web_operand)] = (
                last_end, last_structured,
            )
        return chain_cache.get(key, (-1, -1))

    def _clamp_glued(extent_end: int, orig_extent_end: int, orig_start: int) -> int:
        # Prestripped (glued) bases delete whitespace, so adjacency
        # there does not prove original adjacency: bound a glued
        # extent by the same extent computed on the original text
        # when the original text establishes one.
        if not glued or orig_extent_end <= orig_start:
            return extent_end
        orig_end = min(spans[extent_end - 1][1], orig_extent_end)
        return bisect_left(spans, (orig_end,))

    def _token_is_reference(token_text: str) -> bool:
        return _is_reference_token_text(token_text)

    _token_spans_cache: dict[int, list[tuple[int, int]]] = {}

    def _containing_token(text: str, position: int) -> tuple[int, int]:
        """Whitespace token span containing ``position`` (bisected)."""
        key = id(text)
        spans = _token_spans_cache.get(key)
        if spans is None:
            spans = [match.span() for match in re.finditer(r"\S+", text)]
            _token_spans_cache[key] = spans
        index = bisect_left(spans, (position + 1,))
        if index and spans[index - 1][0] <= position < spans[index - 1][1]:
            return spans[index - 1]
        start = position
        while start > 0 and not text[start - 1].isspace():
            start -= 1
        end = position
        while end < len(text) and not text[end].isspace():
            end += 1
        return start, end

    _ref_spans_cache: dict[int, list[tuple[int, int]]] = {}
    _segment_limit_cache: dict[tuple[int, int, int, int], int] = {}
    _operand_boundary_cache: dict[int, list[int]] = {}

    def _operand_boundaries(text: str) -> list[int]:
        """Positions of operand-boundary chars, computed once per scan."""
        key = id(text)
        positions = _operand_boundary_cache.get(key)
        if positions is None:
            positions = [
                index for index, char in enumerate(text) if char in "?#&;,"
            ]
            _operand_boundary_cache[key] = positions
        return positions
    _piece_claimed: set[tuple[int, int, int]] = set()
    _piece_claimed_sep: set[tuple[int, int, int]] = set()

    def _reference_spans(text: str) -> list[tuple[int, int]]:
        """Reference token spans in ``text``, computed once per scan."""
        key = id(text)
        spans = _ref_spans_cache.get(key)
        if spans is None:
            spans = [
                match.span()
                for match in re.finditer(r"\S+", text)
                if _token_is_reference(match[0])
            ]
            _ref_spans_cache[key] = spans
        return spans

    def _piece_masks_on_text(
        text: str, cue_end_pos: int, first_ref: tuple[int, int],
        *, structured_sep: bool,
    ) -> list[tuple[int, int]]:
        """Cue masks for operands after reference tokens (FIX-R1-04l).

        The reference token itself stays governed by the URL layer
        and is preserved exactly as that layer leaves it; operands
        after each reference token belong to the cue extent, which
        ends at the last structured or opaque operand before the
        next reference token or the segment boundary.
        """
        cache = operator_cache_orig if text is original_text else nonstop_cache
        stop = operator_cache_orig if text is original_text else stop_cache
        marker = operator_cache_orig if text is original_text else marker_cache
        auth = auth_cache_orig if text is original_text else auth_cache

        def segment_limit(from_pos: int) -> int:
            return _extend_value_extent(
                text, from_pos, record=False, public_mode=False,
                web_operand=False, pending=False, suffix_cache=cache,
                stop_at_ordinary=False, cross_closers=True,
                reference_qualifiers=True,
            )

        # The segment limit depends on the cue end only through
        # the operands after it; cues ending inside the same
        # token at the same operand boundary share one scan, so
        # a token carrying many path cues stays linear.
        seg_key = (
            id(text), first_ref[0],
            _containing_token(text, cue_end_pos)[0]
            if cue_end_pos < len(text) else cue_end_pos,
            bisect_left(_operand_boundaries(text), cue_end_pos),
        )
        seg_limit = _segment_limit_cache.get(seg_key)
        if seg_limit is None:
            seg_limit = segment_limit(cue_end_pos)
            _segment_limit_cache[seg_key] = seg_limit
        if seg_limit < first_ref[0]:
            return []
        ref_spans = _reference_spans(text)
        ref_pos = bisect_left(ref_spans, first_ref)
        if ref_pos >= len(ref_spans) or ref_spans[ref_pos] != first_ref:
            ref_spans = [first_ref, *ref_spans[ref_pos:]]
            ref_pos = 0
        masks_out: list[tuple[int, int]] = []
        for ref_index in range(ref_pos, len(ref_spans)):
            ref = ref_spans[ref_index]
            if ref_index > ref_pos and ref[0] >= seg_limit:
                break
            # Piece masks are deterministic in (reference, segment
            # limit at the reference, separator variant): a later
            # cue in the same segment reuses the earlier cue's
            # pieces instead of recomputing the whole suffix.
            sep_applies = structured_sep and ref_index == ref_pos
            claim_key = (id(text), ref[0], seg_limit)
            if sep_applies:
                if claim_key in _piece_claimed_sep:
                    break
                _piece_claimed_sep.add(claim_key)
            elif claim_key in _piece_claimed or claim_key in _piece_claimed_sep:
                break
            else:
                _piece_claimed.add(claim_key)
            next_ref = (
                ref_spans[ref_index + 1] if ref_index + 1 < len(ref_spans) else None
            )
            piece_limit = next_ref[0] if next_ref is not None else seg_limit
            if piece_limit <= ref[1]:
                # The segment boundary fell inside this reference
                # token, whose internals are governed by the URL
                # and assignment layers; re-establish the boundary
                # after the token.
                seg_limit = segment_limit(ref[1])
                piece_limit = seg_limit
                if next_ref is not None and next_ref[0] < seg_limit:
                    piece_limit = next_ref[0]
                else:
                    next_ref = None
            piece_start = ref[1]
            first_start = _value_token_start(text, piece_start)
            if first_start >= piece_limit or first_start >= len(text):
                if next_ref is None:
                    break
                continue
            first = _scan_direct_value(text, first_start)
            assignment_first = _is_assignment_head(text, first_start)
            if (
                first is not None and not assignment_first
                and (_backstop_value_clean(first[2]) or _backstop_value_clean(first[0]))
            ):
                # A marker first operand extends to the piece
                # boundary when a structured operand follows it,
                # as in the scheme scan. A piece whose only
                # structured operand is the marker itself (a
                # marker with a plain tail, including the marker
                # left by masking an earlier operand) produces no
                # mask, so ordinary words after the masked operand
                # survive under the unified extent rule.
                extent = _scan_value_extent(
                    text, first_start, credential=True, cross_closers=True,
                    web_operand=False, cache=auth, suffix_cache=marker,
                    limit=piece_limit, reference_qualifiers=True,
                )
                marker_end = first[1]
                if first[2][:1] in "\"'([{<":
                    marker_end = _consume_attached_tail(text, marker_end)
                structured_after = _extend_value_extent(
                    text, marker_end, record=False, public_mode=False,
                    web_operand=False, pending=False, suffix_cache=stop,
                    stop_at_ordinary=True, cross_closers=True,
                    reference_qualifiers=True, limit=piece_limit,
                )
                if (
                    extent is not None
                    and structured_after > marker_end
                    and not (
                        _backstop_value_clean(extent[0])
                        or _backstop_value_clean(extent[2])
                    )
                ):
                    masks_out.append((first_start, extent[1]))
            elif structured_sep and ref_index == ref_pos:
                # A structured separator makes the cue pair
                # credential-shaped: mask through the piece
                # boundary.
                if assignment_first:
                    first_end = _consume_assignment_operand(text, first_start)
                elif first is not None:
                    first_end = first[1]
                    if first[2][:1] in "\"'([{<":
                        first_end = _consume_attached_tail(text, first_end)
                elif text[first_start] in "}])>#":
                    first_end = first_start + 1
                else:
                    first_end = piece_start
                if first_end > piece_start:
                    extent_end = _extend_value_extent(
                        text, first_end, record=False, public_mode=False,
                        web_operand=False, pending=False, suffix_cache=cache,
                        stop_at_ordinary=False, cross_closers=True,
                        reference_qualifiers=True, limit=piece_limit,
                    )
                    if extent_end > first_start:
                        masks_out.append((first_start, extent_end))
            else:
                extent_end = _extend_value_extent(
                    text, piece_start, record=False, public_mode=False,
                    web_operand=False, pending=False, suffix_cache=stop,
                    stop_at_ordinary=True, cross_closers=True,
                    reference_qualifiers=True, limit=piece_limit,
                )
                if extent_end > piece_start:
                    masks_out.append((first_start, extent_end))
            if next_ref is None:
                break
        return masks_out

    def _url_cue_masks(
        first_ref: tuple[int, int], *, structured_sep: bool | None = None,
    ) -> list[tuple[int, int]]:
        """Post-reference cue masks in view coordinates (FIX-R1-04l)."""
        if structured_sep is None:
            if glued:
                # A glued cue token can merge the cue name with the
                # reference scheme, so no original separator gap
                # exists to judge; the plain view's cue scan owns
                # structured-separator shapes.
                structured_sep = False
            else:
                orig_cue_end = spans[cue_end - 1][1]
                first_start = _value_token_start(base_text, cue_end)
                orig_first_start = (
                    spans[first_start][0] if first_start < len(spans) else len(original_text)
                )
                original_gap = original_text[orig_cue_end:orig_first_start]
                structured_sep = (
                    any(char in original_gap for char in "\t\n\r\v\f;,")
                    or (bool(original_gap.strip(" ")) and not original_gap.startswith(" "))
                )
        if glued:
            orig_masks = _piece_masks_on_text(
                original_text, spans[cue_end - 1][1], first_ref,
                structured_sep=structured_sep,
            )
            mapped: list[tuple[int, int]] = []
            for mask_start, mask_end in orig_masks:
                view_start = bisect_left(spans, (mask_start,))
                view_end = bisect_left(spans, (mask_end,))
                if view_end > view_start:
                    mapped.append((view_start, view_end))
            return mapped
        return _piece_masks_on_text(
            base_text, cue_end, first_ref, structured_sep=structured_sep,
        )

    if not glued and size == 1:
        start, end, token = tokens[0]
        if (
            not original_text[:spans[start][0]].strip(" =:\t\r\n")
            and not original_text[spans[end - 1][1]:].strip()
            and _is_opaque_name(token, bare=True)
        ):
            masks.append((start, end))
    for index, (start, end, token) in enumerate(tokens):
        if normalized[index] in ("", "redactedpath"):
            continue
        if _backstop_name_credential(token):
            cue_index = index
        elif index in joined_names:
            cue_index = joined_names[index]
        else:
            continue
        cue_end = tokens[cue_index][1]
        if "%" in token or "+" in token:
            masks.append((start, cue_end))
        # The cue operator is the operator attached to the cue name
        # itself (allowing empty-normalized name-part tokens between
        # the name and the operator). An operator belonging to a
        # following assignment operand is that operand's structure,
        # handled by the no-operator extent, not the cue operator.
        # A following URL scheme operator skips the cue only when
        # no structured operand intervenes between the cue and the
        # URL: an intervening credential-shaped operand belongs to
        # the cue segment, not to the URL layer.
        operator_end = next_operator[cue_index]
        if operator_end >= 0:
            owner = next_owner[cue_index]
            if view_text[operator_end:operator_end + 2] == "//":
                # Structured operands inside the cue's own
                # whitespace segment are path structure when that
                # segment carries a path separator (the cue name is
                # a path segment); a structured operand in a later
                # segment belongs to the cue segment and blocks the
                # URL skip.
                space_index = bisect_left(space_positions, start)
                seg_start = space_positions[space_index - 1] + 1 if space_index else 0
                end_index = bisect_left(space_positions, cue_end)
                seg_end = (
                    space_positions[end_index]
                    if end_index < len(space_positions) else len(base_text)
                )
                path_context = separator_prefix[seg_end] > separator_prefix[seg_start]
                if owner > cue_index:
                    if path_context:
                        seg_end_orig = spans[seg_end - 1][1] if seg_end > seg_start else 0
                        first_outside = bisect_left(token_orig_starts, seg_end_orig)
                        intervening = (
                            blocking_prefix[owner]
                            - blocking_prefix[max(cue_index + 1, first_outside)]
                        )
                    else:
                        intervening = (
                            structured_prefix[owner]
                            - structured_prefix[cue_index + 1]
                        )
                    if intervening > 0:
                        operator_end = -1
            elif owner > cue_index and (
                named_prefix[owner + 1] - named_prefix[cue_index + 1] > 0
            ):
                operator_end = -1
        if operator_end >= 0:
            if view_text[operator_end:operator_end + 2] == "//":
                # The reference token stays governed by the URL
                # layer, but the skip must not exempt the rest of
                # the cue segment: operands after the reference
                # belong to the cue extent (FIX-R1-04l).
                if glued:
                    first_ref = _containing_token(
                        original_text, spans[operator_end - 1][0],
                    )
                else:
                    first_ref = _containing_token(base_text, operator_end - 1)
                masks.extend(_url_cue_masks(first_ref))
                continue
            web_operand = (
                _web_reference_at(references, spans[operator_end - 1][0]) is not None
            )
            value_start = _skip_backstop_spaces(base_text, operator_end)
            if value_start >= len(spans):
                continue
            if glued:
                # Prestripped bases merge bare tokens across deleted
                # whitespace, so a glued operator extent is computed
                # on the original text and clamped to the operator's
                # original segment.
                orig_operator_end = spans[operator_end - 1][1]
                extent = _scan_value_extent(
                    original_text, orig_operator_end, credential=True,
                    cross_closers=True, web_operand=web_operand,
                    cache=auth_cache_orig, suffix_cache=operator_cache_orig,
                )
                if extent is None:
                    continue
                gate, chosen_orig_end, raw = extent
                if chosen_orig_end <= _skip_backstop_spaces(original_text, orig_operator_end):
                    continue
                if _backstop_value_clean(gate) or _backstop_value_clean(raw):
                    continue
                segment_end = _seg_end(spans[operator_end - 1][0])
                if spans[value_start][0] >= segment_end:
                    continue
                chosen_end = max(
                    value_start + 1,
                    bisect_left(
                        spans, (min(chosen_orig_end, segment_end),), value_start, len(spans)
                    ),
                )
                op_start = _seg_start(spans[operator_end - 1][0])
                start = min(cue_end - 1, bisect_left(spans, (op_start,), start, cue_end))
                masks.append((start, chosen_end))
                continue
            extent = _scan_value_extent(
                base_text, operator_end, credential=True, cross_closers=True,
                web_operand=web_operand, cache=auth_cache,
                suffix_cache=operator_cache,
            )
            if extent is None:
                continue
            gate, chosen_end, raw = extent
            if chosen_end <= value_start:
                continue
            if _backstop_value_clean(gate) or _backstop_value_clean(raw):
                continue
            masks.append((start, chosen_end))
            continue
        value_index = next_value[cue_index + 1]
        if value_index < size:
            gap = view_text[cue_end:tokens[value_index][0]]
            if _ref_path_gap(start, gap):
                # The cue name is a segment of a reference token:
                # the token stays governed by the URL and path
                # layers, but operands after the token belong to
                # the cue extent (FIX-R1-04l).
                if glued:
                    first_ref = _containing_token(original_text, spans[start][0])
                else:
                    first_ref = _containing_token(base_text, start)
                masks.extend(_url_cue_masks(first_ref, structured_sep=False))
            if not _ref_path_gap(start, gap):
                first_start = _value_token_start(
                    base_text, _skip_backstop_spaces(base_text, cue_end)
                )
                first = (
                    _scan_direct_value(base_text, first_start)
                    if first_start < len(base_text) else None
                )
                assignment_first = _is_assignment_head(base_text, first_start)
                original_gap = (
                    original_text[spans[cue_end - 1][1]:spans[first_start][0]]
                    if first_start < len(spans) else ""
                )
                structured_sep = (
                    any(char in original_gap for char in "\t\n\r\v\f;,")
                    or (bool(original_gap.strip(" ")) and not original_gap.startswith(" "))
                )
                web_operand = (
                    _web_reference_at(references, spans[start][0]) is not None
                )
                # A glued cue token can swallow following original
                # words (whitespace deleted): first-operand marker
                # and leading-# semantics then belong to the plain
                # view's cue scan, not to this merged token.
                swallowed = cue_index == index and any(
                    _is_backstop_space(char)
                    for char in original_text[spans[start][0]:spans[cue_end - 1][1]]
                )
                if (
                    not swallowed
                    and first is not None and not assignment_first
                    and (_backstop_value_clean(first[2]) or _backstop_value_clean(first[0]))
                ):
                    # A marker first operand extends to the segment
                    # boundary, as in the scheme scan; an extent
                    # that stays marker-clean produces no mask.
                    if glued:
                        chosen_end, _ = _token_chain_end(
                            cue_index, stop_at_ordinary=False, web_operand=web_operand
                        )
                        if chosen_end > cue_end:
                            orig_first = spans[first_start][0]
                            orig_extent = _scan_value_extent(
                                original_text, orig_first, credential=True,
                                cross_closers=True, web_operand=web_operand,
                                cache=auth_cache_orig,
                                suffix_cache=operator_cache_orig,
                            )
                            if orig_extent is not None and not (
                                _backstop_value_clean(orig_extent[0])
                                or _backstop_value_clean(orig_extent[2])
                            ):
                                chosen_end = _clamp_glued(
                                    chosen_end, orig_extent[1], orig_first
                                )
                                masks.append((start, chosen_end))
                                continue
                    else:
                        extent = _scan_value_extent(
                            base_text, first_start, credential=True,
                            cross_closers=True, web_operand=web_operand,
                            cache=auth_cache, suffix_cache=marker_cache,
                        )
                        if extent is not None and not (
                            _backstop_value_clean(extent[0])
                            or _backstop_value_clean(extent[2])
                        ):
                            masks.append((start, extent[1]))
                            continue
                elif structured_sep:
                    # A structured separator makes the cue pair
                    # credential-shaped even when its operands are
                    # plain: mask through the segment boundary.
                    if glued:
                        extent_end, _ = _token_chain_end(
                            cue_index, stop_at_ordinary=False, web_operand=web_operand
                        )
                        if extent_end > cue_end:
                            orig_cue_end = spans[cue_end - 1][1]
                            orig_extent_end = _extend_value_extent(
                                original_text, orig_cue_end, record=False,
                                public_mode=False, web_operand=web_operand, pending=False,
                                suffix_cache=operator_cache_orig,
                                stop_at_ordinary=False, cross_closers=True,
                            )
                            extent_end = _clamp_glued(
                                extent_end, orig_extent_end, orig_cue_end
                            )
                            masks.append((start, extent_end))
                            continue
                    else:
                        if assignment_first:
                            first_end = _consume_assignment_operand(base_text, first_start)
                        elif first is not None:
                            first_end = first[1]
                            if first[2][:1] in "\"'([{<":
                                first_end = _consume_attached_tail(base_text, first_end)
                        elif first_start < len(base_text) and base_text[first_start] in "}])>#":
                            first_end = first_start + 1
                        else:
                            first_end = cue_end
                        if first_end > cue_end:
                            extent_end = _extend_value_extent(
                                base_text, first_end, record=False, public_mode=False,
                                web_operand=web_operand, pending=False,
                                suffix_cache=nonstop_cache,
                                stop_at_ordinary=False, cross_closers=True,
                            )
                            masks.append((start, extent_end))
                            continue
                elif start > 0 and base_text[start - 1] in "/\\⁄⧵":
                    # The cue name is itself a path segment: bare
                    # operand grammar would merge path-joined prose
                    # words into one structured operand, even when
                    # their individual segments are ordinary. Operand tokens
                    # (split at path separators) decide structured
                    # ends for path-context cues; the extent rule —
                    # last structured operand in the segment, with
                    # comment and unindented-newline boundaries — is
                    # the same.
                    chain_end, _ = _token_chain_end(
                        cue_index, stop_at_ordinary=True, web_operand=web_operand
                    )
                    if chain_end > cue_end:
                        masks.append((start, chain_end))
                        continue
                else:
                    pending = bool(
                        first is not None and not assignment_first
                        and first[2][:1] in "([{"
                        and not (
                            "=" in first[0]
                            or _bearer_opaque(first[0].strip("\"'([{<)]}>"))
                            or _backstop_value_clean(first[2])
                            or _backstop_value_clean(first[0])
                        )
                    )
                    extent_start = cue_end
                    if (
                        not swallowed
                        and first_start < len(base_text) and base_text[first_start] == "#"
                    ):
                        # A value directly after a leading # is the
                        # cue operand; a # after a started operand
                        # stays a comment boundary inside the extent.
                        extent_start = _value_token_start(base_text, first_start + 1)
                    if glued:
                        # Prestripped bases merge bare tokens across
                        # deleted whitespace; operand tokens decide
                        # structured ends for glued extents, bounded
                        # by the same extent on the original text.
                        extent_end, last_structured = _token_chain_end(
                            cue_index, stop_at_ordinary=True, web_operand=web_operand
                        )
                        if extent_end > cue_end:
                            orig_cue_end = spans[cue_end - 1][1]
                            orig_extent_end = _extend_value_extent(
                                original_text, orig_cue_end, record=False,
                                public_mode=False, web_operand=web_operand,
                                pending=pending, suffix_cache=operator_cache_orig,
                                stop_at_ordinary=True, cross_closers=True,
                            )
                            if orig_extent_end <= orig_cue_end and extent_start == cue_end:
                                # A comment or unindented-newline
                                # boundary proven on the original
                                # text ends the cue segment; the
                                # prestripped base deleted it.
                                boundary = _value_token_start(original_text, orig_cue_end)
                                if (
                                    boundary < len(original_text)
                                    and original_text[boundary] in "#\n"
                                ):
                                    extent_end = cue_end
                                elif last_structured >= 0 and any(
                                    _is_backstop_space(char)
                                    for char in original_text[
                                        spans[tokens[last_structured][0]][0]:
                                        spans[tokens[last_structured][1] - 1][1]
                                    ]
                                ):
                                    # A structured token that exists
                                    # only because prestripping merged
                                    # original words across deleted
                                    # whitespace is not evidence: the
                                    # original operands are all
                                    # ordinary.
                                    extent_end = cue_end
                            extent_end = _clamp_glued(
                                extent_end, orig_extent_end, orig_cue_end
                            )
                            if extent_end > cue_end:
                                masks.append((start, extent_end))
                                continue
                    else:
                        extent_end = _extend_value_extent(
                            base_text, extent_start, record=False, public_mode=False,
                            web_operand=web_operand, pending=pending,
                            suffix_cache=stop_cache,
                            stop_at_ordinary=True, cross_closers=True,
                        )
                        if extent_end > extent_start:
                            masks.append((start, extent_end))
                            continue
        if glued or cue_index != index or not _is_opaque_name(token, bare=True):
            continue
        previous = start
        while previous > 0 and view_text[previous - 1].isspace():
            previous -= 1
        if previous > 0 and view_text[previous - 1] == "/" and _ref_path_gap(start, "/"):
            continue
        if previous > 0 and view_text[previous - 1] in "=:":
            head_end = previous - 1
            while head_end > 0 and view_text[head_end - 1].isspace():
                head_end -= 1
            if head_end in ends:
                continue
        masks.append((start, end))
    return masks


def _original_segment_start(text: str, start: int) -> int:
    while start and not _is_backstop_space(text[start - 1]) and text[start - 1] not in "&;?#,":
        start -= 1
    return start


def _original_segment_end(text: str, start: int) -> int:
    while start < len(text) and not _is_backstop_space(text[start]) and text[start] not in "&;?#,":
        start += 1
    return start


_WebReference = tuple[int, int, int, int]
_WEB_AUTHORITY = re.compile(r"(?:https?:)?//", re.IGNORECASE)


def _web_references(text: str) -> tuple[list[int], list[_WebReference]]:
    """Index original whitespace-bounded web references and their boundaries."""
    starts: list[int] = []
    references: list[_WebReference] = []
    if "//" not in text:
        return starts, references
    for match in re.finditer(r"\S+", text):
        token = match[0]
        core, wrappers = _unwrap_token(token)
        scheme = _WEB_AUTHORITY.match(core)
        if scheme is None:
            continue
        host_start = wrappers + scheme.end()
        authority = re.search(r"[/#?]", token[host_start:])
        authority_end = host_start + authority.start() if authority else len(token)
        path = re.search(r"[?#]", token[authority_end:])
        path_end = authority_end + path.start() if path else len(token)
        start, end = match.span()
        starts.append(start)
        references.append((start, end, start + authority_end, start + path_end))
    return starts, references


def _web_reference_at(
    index: tuple[list[int], list[_WebReference]], position: int
) -> _WebReference | None:
    starts, references = index
    candidate = bisect_left(starts, position + 1) - 1
    if candidate >= 0 and position < references[candidate][1]:
        return references[candidate]
    return None


def _backstop_masks(text: str, *, before_paths: bool = False) -> list[tuple[int, int, str]]:
    """Map masks from each normalized view back to the original text."""
    views, operands = _backstop_views(text)
    if views is None:
        return [(0, len(text), _REDACTED_PATH)] if text else []
    masks: list[tuple[int, int, str]] = []
    bounds = _segment_bounds(text)
    references = _web_references(text)
    _segment_boundaries: list[tuple[int, int]] | None = None

    def _segment_end_after(anchor_pos: int) -> int:
        """Original segment end after ``anchor_pos`` (cached scan)."""
        nonlocal _segment_boundaries
        if _segment_boundaries is None:
            boundaries: list[tuple[int, int]] = []
            prev_end = 0
            for token_match in _TOKEN_RE.finditer(text):
                gap = text[prev_end:token_match.start()]
                if prev_end and (
                    ("\n" in gap and gap.rsplit("\n", 1)[1] == "")
                    or token_match[0].lstrip("([{<\"'").startswith("#")
                ):
                    boundaries.append((token_match.start(), prev_end))
                prev_end = token_match.end()
            _segment_boundaries = boundaries
        index = bisect_left(_segment_boundaries, (anchor_pos + 1,))
        if index < len(_segment_boundaries):
            return _segment_boundaries[index][1]
        return len(text)
    for (view_text, spans), kind in views:
        glued = kind == "glued"
        assignments = _scan_assignments(view_text, glued=glued)
        schemes = _scan_auth_schemes(view_text)
        for start, end, anchor in chain(assignments, ((a, b, a) for a, b in schemes)):
            if start >= end:
                continue
            first, last, operator = spans[start][0], spans[end - 1][1], spans[anchor][0]
            if glued and start != anchor and _assignment_operator_length(text, operator):
                after_operator = operator + _assignment_operator_length(text, operator)
                if _skip_backstop_spaces(text, after_operator) != after_operator and (
                    _is_assignment_head(text, after_operator)
                ):
                    continue
            web = _web_reference_at(references, operator)
            if web:
                web_start, web_end, authority_end, path_end = web
                scheme_colon = text.find("://", web_start, web_end)
                scheme_name_assignment = (
                    start != anchor
                    and first == web_start
                    and scheme_colon > web_start
                    and view_text[start:anchor].strip("\"'").lower()
                    == text[web_start:scheme_colon].lower()
                )
                if scheme_name_assignment or (
                    operator < authority_end and (last <= web_end or first < web_start)
                ):
                    # The URL layer governs the token internals,
                    # including glued-view names reaching into the
                    # token from before it and the token's own
                    # scheme name parsed as an assignment head. A
                    # mask starting at the token and extending
                    # past it (a scheme value with a spaced tail
                    # after the reference) is not covered by that
                    # deferral and must apply (FIX-R1-04l).
                    continue
                if before_paths and first >= web_start and last <= web_end:
                    # A single web token is validated by the URL layer.
                    # Keep its structure available to that parser.
                    continue
                if operator < path_end:
                    slash = text.find("/", operator, path_end)
                    if slash >= 0 and re.search(r"[:=]\[redacted-path\]$", text[operator:slash]):
                        continue
            if before_paths and text[operator:operator + 1] == ":" and start != anchor:
                direct = _skip_backstop_spaces(text, operator + 1)
                if direct == operator + 1 and text[direct:direct + 1] in ("/", "\\"):
                    name = view_text[start:anchor]
                    if _backstop_name_public(name) is not None:
                        continue
            left, right = _expand_mask_span(text, first, last, bounds)
            if glued:
                seg_index = bisect_left(bounds[1], spans[anchor][0])
                seg_start = bounds[1][seg_index - 1] + 1 if seg_index else 0
                seg_end = bounds[1][seg_index] if seg_index < len(bounds[1]) else len(text)
                # A glued extent whose original value opens with
                # a reference operand owns the post-reference
                # tail: clamp only at an original segment
                # boundary (unindented newline or comment
                # token), not at the first space, so the tail
                # survives when the plain view's decoding split
                # the reference token (FIX-R1-04l). Other glued
                # masks keep the space-bound clamp that preserves
                # the attached-scalar boundary (residual D).
                operator_end = operator + _assignment_operator_length(text, operator)
                value_start = (
                    _value_token_start(text, operator_end)
                    if operator_end > operator
                    else spans[anchor][0]
                )
                value_first = _scan_direct_value(text, value_start)
                if _is_reference_head(text, value_start) or (
                    value_first is not None
                    and _is_reference_operand_at(
                        text, value_first[1] - len(value_first[2]), value_first[1]
                    )
                ):
                    seg_end = _segment_end_after(spans[anchor][0])
                left = max(left, min(spans[anchor][0], seg_start))
                limit = max(spans[start][1], seg_end)
                if limit > left:
                    right = min(right, limit)
            masks.append((left, right, _REDACTED_PATH))
    for (operand_text, spans), base_text, glued in operands:
        for start, end in _scan_credential_cues(
            operand_text, spans, text, glued=glued, base_text=base_text
        ):
            first, last = spans[start][0], spans[end - 1][1]
            web = _web_reference_at(references, first)
            if web and last <= web[1]:
                if before_paths or first < web[2]:
                    continue
                if first < web[3] and re.match(r"[^=:/]+[:=]\[redacted-path\]/", text[first:web[3]]):
                    continue
            expanded = _expand_mask_span(text, first, last, bounds)
            masks.append((*expanded, _REDACTED_PATH))
    return masks


def _backstop_scan(text: str) -> list[tuple[int, int, str]]:
    """Credential-assignment masks for the text (FIX-R1-04g scanner)."""
    return _backstop_masks(text)


def _apply_masks(text: str, masks: list[tuple[int, int, str]]) -> str:
    if not masks:
        return text
    ordered = sorted(masks, key=lambda mask: (mask[0], mask[1]))
    merged: list[tuple[int, int, str]] = []
    for start, end, replacement in ordered:
        if merged and start <= merged[-1][1]:
            last_start, last_end, _ = merged[-1]
            merged[-1] = (last_start, max(last_end, end), replacement)
        else:
            merged.append((start, end, replacement))
    pieces = []
    cursor = 0
    for start, end, replacement in merged:
        pieces.append(text[cursor:start])
        pieces.append(replacement)
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def _backstop_pass(text: str) -> str:
    """One backstop pass: union of masks from every view (FIX-R1-04g)."""
    return _apply_masks(text, _backstop_masks(text))


def _backstop_dirty(text: str) -> bool:
    """True when any normalized view still yields a mask (FIX-R1-04g)."""
    return bool(_backstop_masks(text))


def _export_backstop(text: str, *, before_paths: bool = False) -> str:
    """Mask any credential assignment surviving sanitization (FIX-R1-04g).

    The unified normalization scan decodes until stable (whole-field
    marker when stability cannot be verified) and masks the whole
    containing segment of any detected assignment across its
    normalized views; scan-mask iterates to a fixed point, failing
    closed to the whole-field marker when an assignment still
    matches. Prose without a credential cue or assignment
    structure, path segments without assignment structure, and
    allowlisted plain scalars are outside its scope.
    """
    for _ in range(6):
        masks = _backstop_masks(text, before_paths=before_paths)
        if not masks:
            return text
        masked = _apply_masks(text, masks)
        if masked == text:
            return _REDACTED_PATH
        text = masked
    return _REDACTED_PATH if _backstop_masks(text, before_paths=before_paths) else text


def _redact_local_paths(text: str) -> str:
    """Redact local paths and mask credentials in retained references."""
    return _export_backstop(_redact_local_paths_inner(_export_backstop(text, before_paths=True)))


def _sanitize_url_field(value: str) -> str:
    """Validate a URL-typed field as one reference in full (FIX-R1-04e)."""
    if not value:
        return value
    stripped = _SOFT_WHITESPACE.sub("", value)
    soft_parts = _SOFT_WHITESPACE.split(value)
    joined_core, _ = _unwrap_token(stripped)
    joined_scheme = _SCHEME.match(joined_core)
    # Peel leading plain prose words (See<TAB>notes<TAB>...): each
    # peeled word must be word-shaped with no URL structure, and
    # the remaining joined suffix must be a recognized reference.
    # Consecutive separators yield empty pieces, which peel
    # through without consuming the prose budget.
    prose_count = 0
    remainder_probe = stripped
    peeled_length = 0
    for head in soft_parts[:-1]:
        if not head:
            continue
        suffix = stripped[peeled_length + len(head):]
        if (
            not re.search(r"[/\?#;=:]", head)
            and _is_word_shaped(head)
            and _is_url_recognized(suffix)
        ):
            prose_count += 1
            peeled_length += len(head)
            remainder_probe = suffix
            continue
        break
    if prose_count and not (
        joined_scheme is not None
        and joined_scheme.group(1).lower() in ("http", "https")
    ):
        # Plain prose words before soft whitespace are prose, not
        # part of the reference: soft-whitespace removal must not
        # glue them to the reference that follows. The remainder
        # joins as one reference (a later separator inside it
        # cannot split a credential past validation), and the
        # joined spelling must not smuggle a rejected scheme past
        # the field check (java<TAB>script:...).
        pieces = _SOFT_SEPARATORS.split(value)
        remainder = remainder_probe.strip()
        leading_whitespace = remainder_probe[: len(remainder_probe) - len(remainder_probe.lstrip())]
        remainder_core, _ = _unwrap_token(remainder)
        remainder_scheme = _SCHEME.match(remainder_core)
        if (
            joined_scheme is not None
            and joined_scheme.group(1).lower() in _URL_FIELD_REJECTED_SCHEMES
        ) or (
            remainder_scheme is not None
            and remainder_scheme.group(1).lower() in _URL_FIELD_REJECTED_SCHEMES
        ):
            return _REDACTED_PATH
        # The remainder may itself carry hard whitespace (prose
        # words between the soft separator and the reference, or a
        # value spaced from its "="): tokenize and merge it like
        # free text so assignment spans stay joined, validating
        # references as url_field references.
        remainder_groups = _merge_tokens(_tokenize_report_text(remainder))
        remainder_out: list[str] = []
        for candidate, original, separator, kind in remainder_groups:
            if kind == "merged":
                emission = _merged_emission(candidate, original, url_field=True)
                remainder_out.append(
                    separator + (emission if emission is not None else _REDACTED_PATH)
                )
            elif candidate and _is_url_recognized(candidate):
                sanitized_piece = _sanitize_url_token(candidate, url_field=True)
                if sanitized_piece is None:
                    sanitized_piece = _sanitize_reference(candidate, url_field=True)
                remainder_out.append(
                    separator
                    + (sanitized_piece if sanitized_piece is not None else _REDACTED_PATH)
                )
            else:
                remainder_out.append(separator + _redact_local_paths(original))
        sanitized_remainder = "".join(remainder_out)
        prose_prefix_parts: list[str] = []
        consumed = 0
        for index in range(0, len(pieces) - 1, 2):
            if consumed >= peeled_length:
                break
            prose_prefix_parts.append(_redact_local_paths(pieces[index]))
            prose_prefix_parts.append(pieces[index + 1])
            consumed += len(pieces[index])
        return _export_backstop(
            "".join(prose_prefix_parts) + leading_whitespace + sanitized_remainder
        )
    if not re.search(r"[^\S\t\n\r\v\f]", stripped):
        result = _sanitize_url_token(stripped, url_field=True)
        if result is None and not _is_url_recognized(stripped):
            result = _sanitize_reference(stripped, url_field=True)
        if result is None:
            return _REDACTED_PATH
        return _export_backstop(result)
    # FIX-R1-04f: a URL field carrying hard whitespace is validated
    # as one joined reference when the joined spelling is a
    # recognized reference, so a space-split structured value
    # (?q=token: FAKE, ?q={"token": "FAKE"}) cannot fall back to
    # prose tokenization and release its value half.
    joined = re.sub(r"\s+", "", stripped)
    # Joining must not glue a spaced credential form into a clean
    # scalar (q=Bearer FAKE -> q=BearerFAKE): when the spaced form
    # itself carries a backstop assignment, the spaced path below
    # (span merging plus the backstop) decides instead. The joined
    # spelling must also start as one reference (scheme, ?/#, //,
    # or a host-like head), so prose carrying a URL later in the
    # field is never glued into a fake reference.
    scheme = _SCHEME.match(joined)
    starts_as_reference = bool(
        (scheme is not None and len(scheme.group(1)) >= 2
         and (scheme.group(1).lower() in ("http", "https")
              or not joined[scheme.end():].startswith("//")))
        or joined[:1] in ("?", "#", ";")
        or joined.startswith("//")
        or _is_host_like(
            re.split(r"[/?#;]", value.split()[0] if value.split() else "", maxsplit=1)[0]
        )
        or (
            "://" not in joined
            and joined == stripped.strip()
            and _is_url_recognized(joined)
        )
    )
    if joined != stripped and starts_as_reference and not _backstop_dirty(stripped):
        result = _sanitize_url_token(joined, url_field=True)
        if result is None:
            result = _sanitize_reference(joined, url_field=True)
        return _export_backstop(result if result is not None else _REDACTED_PATH)
    groups = _merge_tokens(_tokenize_report_text(stripped))
    if len(groups) == 1 and groups[0][3] == "merged":
        emission = _merged_emission(groups[0][0], groups[0][1], url_field=True)
        if emission is not None:
            return _export_backstop(emission)
    return _redact_local_paths(value)


def _sanitize_report_text(value):
    if isinstance(value, str):
        return _redact_local_paths(value)
    if isinstance(value, dict):
        if value.get("field") == "methodology_url":
            return {
                key: (
                    _sanitize_url_field(item)
                    if key in ("strategy_value", "benchmark_value") and isinstance(item, str)
                    else _sanitize_report_text(item)
                )
                for key, item in value.items()
            }
        return {
            key: (
                _sanitize_url_field(item)
                if key == "methodology_url" and isinstance(item, str)
                else _sanitize_report_text(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_sanitize_report_text(item) for item in value]
    return value


_SERIES_ECHO_FIELDS = {
    name: TypeAdapter(info.rebuild_annotation())
    for name, info in SeriesContract.model_fields.items()
}
_TARGET_ECHO_FIELDS = {
    name: TypeAdapter(info.rebuild_annotation())
    for name, info in AuditTarget.model_fields.items()
}


def _as_object(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _valid_echo_fields(data: dict, adapters: dict[str, TypeAdapter]) -> dict:
    echo = {}
    for name, adapter in adapters.items():
        value = data.get(name)
        if isinstance(value, str):
            try:
                value.encode("utf-8")
                adapter.validate_python(value)
                echo[name] = value
                continue
            except (ValidationError, UnicodeEncodeError):
                pass
        echo[name] = None
    return echo


def _partial_contract_echo(raw_contract: object) -> dict:
    root = _as_object(raw_contract)
    target = _as_object(root.get("target"))
    target_echo = _valid_echo_fields(
        {**target, "base_currency": root.get("base_currency")}, _TARGET_ECHO_FIELDS
    )
    series = _as_object(root.get("series"))
    contracts = {}
    for side in ("strategy", "benchmark"):
        echo = _valid_echo_fields(_as_object(series.get(side)), _SERIES_ECHO_FIELDS)
        for name in ("reported_cumulative_return", "reported_cumulative_method"):
            if echo[name] is None:
                del echo[name]
        contracts[side] = echo
    return {"target_contract": target_echo, "contracts": contracts}


def _coverage(rows: list[ReturnRow], *, include_dates: bool) -> dict:
    counts = Counter(row.series_id for row in rows)
    dates = [row.date for row in rows] if include_dates else []
    strategy_only, benchmark_only = date_set_differences(rows)
    unique_pairs = {(row.series_id, row.date) for row in rows}
    return {
        "first_date": min(dates).isoformat() if dates else None,
        "last_date": max(dates).isoformat() if dates else None,
        "strategy_rows": counts["strategy"],
        "benchmark_rows": counts["benchmark"],
        "missing_rows": len(strategy_only) + len(benchmark_only),
        "duplicate_rows": len(rows) - len(unique_pairs),
    }


_CUMULATIVE_FIELDS = (
    "strategy_raw", "benchmark_raw", "strategy_normalized", "benchmark_normalized",
    "raw_spread", "normalized_spread",
)
_FAILURE_EVIDENCE = {"UNKNOWN": "insufficient", "INVALID": "invalid"}


def build_failure_report(
    verdict: Literal["UNKNOWN", "INVALID"],
    warnings: list[str],
    differences: list[ContractDifference],
    contract_echo: dict,
    coverage: dict,
    input_sha256: str,
) -> dict:
    """Build a v1 report for inputs that could not form an audit bundle."""
    return _assemble_report(
        AuditResult(
            verdict=verdict, evidence_level=_FAILURE_EVIDENCE[verdict],
            differences=differences, warnings=warnings,
        ),
        contract_echo, coverage, input_sha256, dict.fromkeys(_CUMULATIVE_FIELDS),
    )


def build_report(
    bundle: AuditBundle,
    result: AuditResult,
    normalized_rows: list[NormalizedRow] | None,
    *,
    generated_at: str | None = None,
) -> dict:
    """Build a deterministic v1 report.

    The v1 schema has no timestamp field. The optional generated_at argument
    is accepted for callers and omitted from the report.
    """
    strategy, benchmark = bundle.series_inputs()
    coverage = _coverage(bundle.returns, include_dates=True)
    cumulative = dict.fromkeys(_CUMULATIVE_FIELDS)
    comparable = result.verdict in ("RECONCILED", "MATCH_DECLARED")
    if comparable and result.raw_spread is not None:
        cumulative.update(
            strategy_raw=quantize_for_report(
                geometric_cumulative(row.period_return for row in strategy.rows)
            ),
            benchmark_raw=quantize_for_report(
                geometric_cumulative(row.period_return for row in benchmark.rows)
            ),
            raw_spread=quantize_for_report(result.raw_spread),
        )
    if comparable and normalized_rows:
        final = normalized_rows[-1]
        cumulative.update(
            strategy_normalized=quantize_for_report(final.strategy_cumulative),
            benchmark_normalized=quantize_for_report(final.benchmark_cumulative),
            normalized_spread=quantize_for_report(final.active_spread),
        )
    reconstruction_error = None
    if result.max_reconstruction_error is not None:
        reconstruction_error = quantize_for_report(result.max_reconstruction_error)
    elif comparable and any(
        row.price_return is not None for row in bundle.returns
    ):
        reconstruction_error = _reconstruction_error(strategy, benchmark)
    contract_echo = {
        "target_contract": bundle.contract.to_audit_target().model_dump(mode="json", by_alias=True),
        "contracts": {
            series_id: contract.model_dump(mode="json", by_alias=True)
            for series_id, contract in bundle.contract.series
        },
    }
    digest = input_sha256(
        returns_to_csv_text(bundle.returns), _canonical_contract_json(bundle.contract)
    )
    return _assemble_report(result, contract_echo, coverage, digest, cumulative, reconstruction_error)


def _assemble_report(
    result: AuditResult,
    contract_echo: dict,
    coverage: dict,
    digest: str,
    cumulative: dict,
    reconstruction_error: str | None = None,
) -> dict:
    version = getattr(basismatch, "__version__", "0.1.0")
    return {
        "schema_version": "basismatch.report/1",
        "engine_version": version,
        "input_sha256": digest,
        "verdict": result.verdict,
        "evidence_level": result.evidence_level,
        **_sanitize_report_text(contract_echo),
        "differences": [
            _sanitize_report_text(difference.model_dump(mode="json", by_alias=True))
            for difference in result.differences
        ],
        "coverage": coverage,
        "cumulative": {
            **cumulative,
            "raw_spread_comparable": result.raw_spread_comparable,
            "raw_spread_basis": result.raw_spread_basis,
        },
        "reconciliation": {
            "max_abs_error": reconstruction_error,
            "first_divergence_date": (
                result.first_divergence_date.isoformat() if result.first_divergence_date else None
            ),
        },
        "waterfall": {
            "method": "sequential_telescope_v1",
            "units": "decimal_return",
            "order": ["dividend_basis", "withholding", "fee", "fx", "compounding"],
            "steps": [
                {
                    "step": step.step,
                    "effect": quantize_for_report(step.effect),
                    "spread_before": quantize_for_report(step.spread_before),
                    "spread_after": quantize_for_report(step.spread_after),
                }
                for step in result.waterfall
            ],
            "order_dependence_note": "Attribution effects depend on the frozen step order.",
        },
        "warnings": _sanitize_report_text(result.warnings),
        "unsupported_features": [
            "intraday_data", "multi_currency_hedging", "official_index_recomputation",
            "performance_metrics",
        ],
        "provenance": {
            "input_files": ["returns.csv", "contract.json"],
            "generated_by": f"basismatch {version}",
        },
    }


def report_to_json(report: dict) -> str:
    """Serialize a report with stable key order and indentation."""
    return json.dumps(report, sort_keys=True, indent=2)


def run_audit(
    returns_csv_text: str, contract_json_text: str
) -> tuple[AuditResult, dict, str | None]:
    """Load a bundle and export its report and any available normalized curves."""
    result, report, rows = run_audit_data(returns_csv_text, contract_json_text)
    return result, report, normalized_to_csv_text(rows) if rows is not None else None


def run_audit_data(
    returns_csv_text: str, contract_json_text: str
) -> tuple[AuditResult, dict, list[NormalizedRow] | None]:
    """Load a bundle and return its audit, report and typed normalized rows."""
    intake = _Intake()
    bundle = None
    try:
        bundle = _load_bundle(returns_csv_text, contract_json_text, intake)
        result = audit_bundle(bundle)
        rows = None
        if result.verdict in ("RECONCILED", "MATCH_DECLARED"):
            try:
                rows = normalize_pair(bundle)
            except ValueError:
                pass
        return result, build_report(bundle, result, rows), rows
    except UnknownMetadataError as exc:
        differences = [
            ContractDifference(
                field=name, strategy_value=None, benchmark_value=None,
                severity="high", normalizable=False, required_evidence=[name],
            )
            for name in exc.fields
        ]
        verdict, warnings = "UNKNOWN", [str(exc)]
    except ValueError as exc:
        differences = []
        verdict = "INVALID"
        warnings = [
            str(exc) if bundle is None
            else "The input could not be audited in the supported Decimal domain."
        ]

    result = AuditResult(
        verdict=verdict, evidence_level=_FAILURE_EVIDENCE[verdict],
        differences=differences, warnings=warnings,
    )
    # Duplicate members prevent canonicalization. Hash the raw contract text
    # here, along with the raw CSV, so neither declaration is discarded.
    report = build_failure_report(
        verdict, warnings, differences, _partial_contract_echo(intake.raw_contract),
        _coverage(intake.rows, include_dates=False), input_sha256(returns_csv_text, contract_json_text),
    )
    return result, report, None
