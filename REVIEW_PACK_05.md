# Review Pack 05

## `src/basismatch/io.py` (lines 2086–3279)
```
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
```
