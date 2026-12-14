# Review Pack 07

## `src/basismatch/io.py` (lines 4474–5667)
```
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
```
