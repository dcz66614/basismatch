# Review Pack 06

## `src/basismatch/io.py` (lines 3280–4473)
```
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
```
