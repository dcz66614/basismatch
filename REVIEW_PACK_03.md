# Review Pack 03

## `src/basismatch/dividends.py`
```
"""Normalize local dividend and withholding treatment under book §6.1.

The model approximates ex-date reinvestment within the period using cash
dividends as a fraction of beginning NAV. It does not recompute an official
index.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from .decimal_math import TOLERANCE, _absolute_residual, _math_context
from .models import AuditTarget, FeeBasis, ReturnBasis, ReturnRow, SeriesContract, SeriesInput

_ZERO = Decimal(0)
_ONE = Decimal(1)


class MissingEvidenceError(ValueError):
    """A required return component is missing."""

    def __init__(self, field: str) -> None:
        self.field = field
        super().__init__(field)


class ReconstructionError(ValueError):
    """The reconstructed return exceeds the absolute tolerance."""

    def __init__(self, date: date, error: Decimal, max_error: Decimal) -> None:
        self.date = date
        self.error = error
        self.max_error = max_error
        super().__init__("Reconstructed return differs from period_return beyond tolerance.")


def _require(value: Decimal | None, field: str) -> Decimal:
    if value is None:
        raise MissingEvidenceError(field)
    return value


def _fee_contribution(basis: FeeBasis, fee_drag: Decimal | None) -> Decimal:
    if basis == "net":
        return _require(fee_drag, "fee_drag")
    return _ZERO


def dividend_contribution(
    basis: ReturnBasis,
    gross_dividend_yield: Decimal | None,
    withholding_tax_rate: Decimal | None,
) -> Decimal:
    """Compute the beginning-NAV dividend contribution under book §6.1."""
    if withholding_tax_rate is not None and (
        not isinstance(withholding_tax_rate, Decimal)
        or not withholding_tax_rate.is_finite()
        or not _ZERO <= withholding_tax_rate <= _ONE
    ):
        raise ValueError("withholding_tax_rate must be finite and in [0, 1]")
    contribution = gross_level_contribution(basis, gross_dividend_yield)
    if basis == "net_total":
        rate = _require(withholding_tax_rate, "withholding_tax_rate")
        with _math_context():
            return contribution * (_ONE - rate)
    return contribution


def gross_level_contribution(target_basis: ReturnBasis, d: Decimal | None) -> Decimal:
    """Include the full dividend yield for either total-return basis."""
    if target_basis == "price":
        return _ZERO
    return _require(d, "gross_dividend_yield")


def reconstruct_local_return(row: ReturnRow, contract: SeriesContract) -> Decimal:
    """Rebuild the local return at the source dividend and fee bases."""
    price = _require(row.price_return, "price_return")
    dividend = dividend_contribution(
        contract.return_basis, row.gross_dividend_yield, row.withholding_tax_rate
    )
    fee = _fee_contribution(contract.fee_basis, row.fee_drag)
    with _math_context():
        return price + dividend - fee


def check_reconstruction(rows: Iterable[ReturnRow], contract: SeriesContract) -> Decimal:
    """Return the largest absolute error within the inclusive book §6.6 tolerance."""
    max_abs_error, missing = _scan_reconstruction(rows, contract)
    if missing is not None:
        raise missing
    return max_abs_error if max_abs_error is not None else _ZERO


def _scan_reconstruction(
    rows: Iterable[ReturnRow], contract: SeriesContract
) -> tuple[Decimal | None, MissingEvidenceError | None]:
    """Check every reconstructible row and record whether any evidence is missing."""
    max_abs_error = None
    first_missing = None
    first_date = None
    first_error = _ZERO
    for row in rows:
        try:
            reconstructed = reconstruct_local_return(row, contract)
        except MissingEvidenceError as exc:
            if first_missing is None:
                first_missing = exc
            continue
        error = _absolute_residual(reconstructed, row.period_return)
        if max_abs_error is None or error > max_abs_error:
            max_abs_error = error
        if error > TOLERANCE and (first_date is None or row.date < first_date):
            first_date, first_error = row.date, error
    if first_date is not None:
        raise ReconstructionError(first_date, first_error, max_abs_error)
    return max_abs_error, first_missing


def _max_reconstruction_error(strategy: SeriesInput, benchmark: SeriesInput) -> Decimal | None:
    """Return the report diagnostic, including contradictions from either series."""
    checked = []
    for series in (strategy, benchmark):
        try:
            error, _ = _scan_reconstruction(series.rows, series.contract)
        except ReconstructionError as exc:
            error = exc.max_error
        except ValueError:
            # This diagnostic runs after the verdict is fixed and cannot change it.
            continue
        if error is not None:
            checked.append(error)
    return max(checked, default=None)


def dividend_stages(
    row: ReturnRow, contract: SeriesContract, target: AuditTarget
) -> tuple[Decimal, Decimal]:
    """Compute the dividend and withholding steps in book §6.5 order.

    Stage A moves dividend inclusion to the target gross level while keeping
    source tax treatment. Stage B applies target tax treatment, so their
    difference isolates withholding. Both local returns retain source fees.
    """
    source_basis = contract.return_basis
    target_basis = target.return_basis
    if source_basis == target_basis:
        period_return = row.period_return
        return period_return, period_return

    price = _require(row.price_return, "price_return")
    fee_source = _fee_contribution(contract.fee_basis, row.fee_drag)
    d = row.gross_dividend_yield
    w = row.withholding_tax_rate
    dividend_target = dividend_contribution(target_basis, d, w)
    with _math_context():
        tax_source = _ZERO
        if source_basis == "net_total":
            tax_source = _require(d, "gross_dividend_yield") * _require(w, "withholding_tax_rate")
        gross_target = (
            gross_level_contribution(target_basis, d)
            if target_basis == "net_total"
            else dividend_target
        )
        stage_a = price + gross_target - tax_source - fee_source
        stage_b = price + dividend_target - fee_source
    return stage_a, stage_b


def normalized_local_return(
    row: ReturnRow, contract: SeriesContract, target: AuditTarget
) -> Decimal:
    """Apply target dividend, withholding, and fee treatment in local currency."""
    _, stage_b = dividend_stages(row, contract, target)
    fee_source = _fee_contribution(contract.fee_basis, row.fee_drag)
    fee_target = _fee_contribution(target.fee_basis, row.fee_drag)
    with _math_context():
        return stage_b - (fee_target - fee_source)
```


## `src/basismatch/fees.py`
```
"""Apply beginning-NAV fee drag under book §6.2."""

from decimal import Decimal

from .decimal_math import _math_context
from .dividends import MissingEvidenceError
from .models import AuditTarget, FeeBasis, ReturnRow, SeriesContract

_ZERO = Decimal(0)


def _validate_fee_drag(drag: Decimal | None) -> None:
    if drag is not None and (not isinstance(drag, Decimal) or not drag.is_finite() or drag < _ZERO):
        raise ValueError("fee_drag must be a finite non-negative Decimal")


def fee_amount(basis: FeeBasis, row: ReturnRow) -> Decimal:
    """Return the fee drag included in a return on the given basis."""
    drag = row.fee_drag
    _validate_fee_drag(drag)
    if basis == "gross":
        return _ZERO
    if drag is None:
        raise MissingEvidenceError("fee_drag")
    return drag


def apply_fee_stage(
    stage_b_return: Decimal, row: ReturnRow, contract: SeriesContract, target: AuditTarget
) -> Decimal:
    """Remove the source fee treatment and apply the target fee treatment."""
    source_basis = contract.fee_basis
    target_basis = target.fee_basis
    if source_basis == target_basis:
        return stage_b_return

    drag = row.fee_drag
    _validate_fee_drag(drag)
    if drag is None:
        raise MissingEvidenceError("fee_drag")
    target_fee = _ZERO if target_basis == "gross" else drag
    source_fee = _ZERO if source_basis == "gross" else drag
    with _math_context():
        return stage_b_return - (target_fee - source_fee)
```


## `src/basismatch/fx.py`
```
"""Normalize FX under book §6.3 using the fixed ``base_per_local`` quote.

Rates are units of base currency per one unit of local currency. Inverted
input is applied as given. The fail-closed policy rules out guessing or
silently correcting quote direction. Direction errors surface as reconstruction
or economic inconsistencies the user must resolve.
"""

from decimal import Decimal

from .decimal_math import _math_context
from .dividends import MissingEvidenceError
from .models import AuditTarget, ReturnRow, SeriesContract

_ONE = Decimal(1)


def _validate_rate(rate: Decimal | None, field: str) -> Decimal:
    if rate is None:
        raise MissingEvidenceError(field)
    if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0:
        raise ValueError(f"{field} must be a finite positive Decimal")
    return rate


def fx_ratio(row: ReturnRow) -> Decimal:
    """Divide the end quote by the start quote under book §6.3."""
    with _math_context():
        return _fx_ratio(row)


def _fx_ratio(row: ReturnRow) -> Decimal:
    start = _validate_rate(row.fx_rate_start, "fx_rate_start")
    end = _validate_rate(row.fx_rate_end, "fx_rate_end")
    return end / start


def convert_to_base(local_return: Decimal, row: ReturnRow) -> Decimal:
    """Apply the FX ratio to the local growth factor under book §6.3."""
    if (
        not isinstance(local_return, Decimal)
        or not local_return.is_finite()
        or local_return <= -_ONE
    ):
        raise ValueError("local_return must be a finite Decimal greater than -1")
    with _math_context():
        ratio = _fx_ratio(row)
        return (_ONE + local_return) * ratio - _ONE


def fx_required(contract: SeriesContract, target: AuditTarget) -> bool:
    """Require FX evidence when the series and target currencies differ."""
    return contract.currency != target.base_currency


def normalize_fx(
    local_return: Decimal, contract: SeriesContract, target: AuditTarget, row: ReturnRow
) -> Decimal:
    """Currency equality governs. Matching currencies ignore all supplied rates.

    The original return is preserved even when the supplied quotes imply a
    ratio other than one.
    """
    if contract.currency != target.base_currency:
        return convert_to_base(local_return, row)
    return local_return
```


## `src/basismatch/io.py` (lines 1–891)
```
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
```
