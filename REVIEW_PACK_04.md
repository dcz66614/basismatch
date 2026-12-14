# Review Pack 04

## `src/basismatch/io.py` (lines 892–2085)
```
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
```
