# Review Pack 08

## `src/basismatch/io.py` (lines 5668–6520)
```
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
```
