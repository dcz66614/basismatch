# Review Pack 20

## `tests/integration/test_io.py` (lines 1246–1978)
```
        pytest.param("0.008", "period_return (value_error)", id="decimal"),
        pytest.param("2025-01-03", "date must use YYYY-MM-DD format", id="date"),
    ],
)
def test_rr2_06_csv_diagnostics_omit_input_and_exception_chain(entry_point, original, diagnostic):
    returns, contract = _read_preset("BM-F")
    marker = "SYNTHETIC"
    invalid = returns.replace(original, marker, 1)
    args = (invalid, contract) if entry_point is load_bundle else (invalid,)
    prefix = "returns.csv: " if entry_point is load_bundle else ""

    with pytest.raises(ValueError) as error:
        entry_point(*args)

    assert str(error.value) == f"{prefix}CSV line 2: {diagnostic}"
    pending = [error.value]
    seen = set()
    while pending:
        exc = pending.pop()
        if exc is None or id(exc) in seen:
            continue
        seen.add(id(exc))
        assert marker not in str(exc)
        pending.extend((exc.__cause__, exc.__context__))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            "https://example.invalid/doc?file=/home/SYNTHETIC/ledger.csv",
            "https://example.invalid/doc?file=[redacted-path]",
            id="local-query-value",
        ),
        # FIX-R1-04c default-deny: next is not a public allowlist name, so
        # nested URLs under it redact wholesale instead of being preserved
        # with surgical edits. Nested handling still applies to public
        # names carrying URLs (see the FIX-R1-04c tests below).
        pytest.param(
            "https://example.org/x?next=https://example.org/guide",
            "https://example.org/x?next=[redacted-path]",
            id="nested-url",
        ),
        pytest.param(
            "https://example.org/x?next=https://SYNTHETIC.example.org/",
            "https://example.org/x?next=[redacted-path]",
            id="nested-subdomain",
        ),
        pytest.param(
            "https://example.org/x?next=https://SYNTHETIC:dummy@example.org/",
            "https://example.org/x?next=[redacted-path]",
            id="nested-userinfo",
        ),
        pytest.param(
            "https://example.org/x?next=https://example.org/?file=/home/SYNTHETIC",
            "https://example.org/x?next=[redacted-path]",
            id="nested-local-query-value",
        ),
        pytest.param(
            "https://example.org/x?next=https%3A%2F%2Fexample.org%2F%23%2Fhome%2FSYNTHETIC",
            "https://example.org/x?next=[redacted-path]",
            id="encoded-nested-path-fragment",
        ),
        pytest.param(
            "https://example.org/x?next=https://example.org/y?next=https://example.org/z"
            "?next=https://SYNTHETIC:dummy@example.org/",
            "https://example.org/x?next=[redacted-path]",
            id="nested-depth-cap",
        ),
        pytest.param(
            "https://example.invalid/doc,https://SYNTHETIC:dummy@example.invalid/doc",
            "https://example.invalid/doc,https://redacted@example.invalid/doc",
            id="second-userinfo",
        ),
        pytest.param(
            "https://SYNTHETIC:dummy@example.invalid/one;/home/SYNTHETIC/a,https://SYNTHETIC@example.invalid/two",
            "https://redacted@example.invalid/one;[redacted-path],https://redacted@example.invalid/two",
            id="mixed-composite",
        ),
        pytest.param(
            r"https://example.invalid/doc?f=C:\x",
            "https://example.invalid/doc?f=[redacted-path]",
            id="drive-query-value",
        ),
        pytest.param(
            "https://example.invalid/doc?q=1&f=%2fhome%2FSYNTHETIC&f=data%2Ffiles&page=2",
            "https://example.invalid/doc?q=1&f=[redacted-path]&f=[redacted-path]&page=2",
            id="encoded-query-values",
        ),
        pytest.param(
            "https://example.invalid/doc?f=~SYNTHETIC&other=a%2F..%2Fdummy",
            "https://example.invalid/doc?f=[redacted-path]&other=[redacted-path]",
            id="relative-query-values",
        ),
        pytest.param(
            "https://example.invalid/doc#/home/x",
            "https://example.invalid/doc#[redacted-path]",
            id="path-fragment",
        ),
        pytest.param(
            '"https://example.invalid/doc?utm_source=weekly%2Brollup&page=2#%2fhome%2fSYNTHETIC"',
            # FIX-R1-04d strict gate: %2B decodes to + and then a
            # space, outside ^[A-Za-z0-9._-]{1,64}$, so the
            # allowlisted value redacts whole.
            '"https://example.invalid/doc?utm_source=[redacted-path]&page=2#[redacted-path]"',
            id="encoded-fragment-with-wrapper",
        ),
        pytest.param(
            "https://example.invalid/doc?q=1&page=2&utm_source=one+two&utm_medium=%45mail&flag&&empty=#section",
            # FIX-R1-04d strict gate: one+two decodes to a space,
            # outside the public charset, so it redacts whole;
            # %45mail decodes clean (Email) and keeps its spelling.
            "https://example.invalid/doc?q=1&page=2&utm_source=[redacted-path]&utm_medium=%45mail&flag&&empty=#section",
            id="ordinary-query-byte-preservation",
        ),
        pytest.param(
            "https://example.invalid/docs/one,two",
            "https://example.invalid/docs/one,two",
            id="single-url-with-comma",
        ),
        pytest.param(
            "see /home/SYNTHETIC/a and https://example.invalid/one,https://dummy@example.invalid/two",
            "see [redacted-path] https://example.invalid/one,https://redacted@example.invalid/two",
            id="composite-after-path",
        ),
        pytest.param(
            "https://example.invalid/one/https://SYNTHETIC:dummy@example.invalid/two",
            "[redacted-path]",
            id="unsplittable-composite",
        ),
        pytest.param(
            "https://example.invalid/one?f=/home/x,SYNTHETIC;https://example.invalid/two",
            "[redacted-path]",
            id="ambiguous-path-continuation",
        ),
    ],
)
def test_rr2_01_report_sanitizes_url_parts_and_components(value, expected, report_validator):
    returns, text = _read_preset("BM-F")
    data = json.loads(text)
    side = data["series"]["strategy"]
    side.update(source_name=value, methodology_url=value, calendar_id=value)
    contract = json.dumps(data)

    result, report, _ = run_audit(returns, contract)
    difference = next(item for item in report["differences"] if item["field"] == "calendar_id")
    assert difference["strategy_value"] == expected
    result.warnings = [f"See {value}"]
    warning_report = build_report(load_bundle(returns, contract), result, None)
    assert warning_report["warnings"] == [f"See {expected}"]

    del data["target"]["compounding"]
    _, failure_report, _ = run_audit(returns, json.dumps(data))
    assert failure_report["verdict"] == "INVALID"
    for exported in (report, warning_report, failure_report):
        report_validator.validate(exported)
        echo = exported["contracts"]["strategy"]
        assert echo["source_name"] == echo["methodology_url"] == expected
        rendered = report_to_json(exported)
        assert "SYNTHETIC" not in rendered
        assert "dummy" not in rendered


# FIX-R1-04b: realistic credential parameter shapes confirmed leaking by the
# independent FIX-R1-04 confirmation (bare key/code families, session aliases,
# matrix parameters, concatenated and digit-suffixed forms). All credential
# values below are fake.
# Neutral fake (no credential substring); length 21 so name-position
# opacity shapes exercise the pair-name rule, not substring masking.
_R04B_FAKE = "Zx9Qw8Er7Ty6Ui5Op3As9"
_R04B_CREDENTIAL_NAMES = [
    # bare key and the *_key family
    "key", "access_key", "signing_key", "encryption_key", "master_key",
    "ssh_key", "consumer_key", "app_key", "appkey", "subscription-key",
    # bare code and the *_code / verifier family
    "code", "verification_code", "reset_code", "invite_code", "login_code",
    "otp_code", "user_code", "device_code", "oobCode", "code_verifier",
    "oauth_verifier", "verifier",
    # session aliases
    "PHPSESSID", "JSESSIONID", "jsessionid", "connect.sid", "CFTOKEN",
    "LtpaToken2", "sesskey", "sid",
    # bearer / JWT / OTP / password aliases
    "bearer", "jwt", "otp", "pin", "passphrase", "passcode", "pass",
    # CSRF and nonce aliases
    "csrf", "_csrf", "csrfmiddlewaretoken", "_wpnonce", "nonce",
    # tickets, assertions, signed-URL extras
    "ticket", "SAMLResponse", "saml_response", "SAMLart", "assertion",
    "client_assertion", "wresult", "sso", "hdnea", "hdnts", "hmac", "mac",
    "CFID", "__VIEWSTATE", "__EVENTVALIDATION",
    # magic-link action names (full-name matches)
    "magic", "verify", "invite", "optout",
    # concatenated forms
    "authtoken", "secretkey", "mytoken", "usertoken", "appsecret",
    "apisecret", "tokenvalue", "authcode", "tokens", "appsecret_proof",
    "secretkey_value",
    # digit-suffixed and mixed-case forms
    "token2", "access_token2", "accessToken2", "sig2", "signature2",
    "secret2", "auth2", "session2", "key2", "apikey2", "api_key2",
    "password2", "pwd2", "code2", "jwt2", "bearer2", "otp2", "pin2", "tOkEn",
]
# FIX-R1-04c: preservation is allowlist-only. Public names keep realistic
# values byte for byte; every other ordinary name below redacts under
# default-deny, including substring collisions (signal, authenticator)
# and identifier names outside the allowlist (public_key, RelayState).
_R04C_PUBLIC_PARAMS = [
    ("page", "2"), ("per_page", "25"), ("limit", "50"), ("offset", "100"),
    ("sort", "desc"), ("order", "asc"), ("q", "paris"), ("query", "returns"),
    ("search", "basis"), ("keyword", "fx"), ("lang", "en"),
    ("language", "en"), ("locale", "en-GB"), ("format", "json"),
    ("output", "csv"), ("version", "1.2"), ("type", "daily"),
    ("category", "rates"), ("section", "2"), ("tab", "overview"),
    ("view", "summary"), ("mode", "full"), ("dataset", "returns-2024"),
    ("table", "3"), ("figure", "1"), ("appendix", "a"), ("ref", "intro"),
    ("source", "vendor"), ("utm_source", "newsletter"),
    ("utm_medium", "email"), ("utm_campaign", "launch"),
    ("utm_term", "rates"), ("utm_content", "banner"),
    ("country_code", "US"), ("currency_code", "USD"),
    ("language_code", "en"), ("locale_code", "en-US"), ("year", "2024"),
    ("month", "6"), ("day", "15"), ("date", "2024-06-15"),
    ("from", "2024-01-01"), ("to", "2024-12-31"), ("start", "2024-01-01"),
    ("end", "2024-12-31"), ("code_challenge", "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"),
    ("client_id", "public-client"), ("clientId", "public-client"),
    ("key_id", "2024-01"), ("kid", "2024-01"), ("hash", "abc123"),
    ("checksum", "abc123"), ("digest", "abc123"), ("etag", "abc123"),
    ("fingerprint", "abc123"), ("thumbprint", "abc123"), ("state", "xyz"),
]
_R04C_DEFAULT_DENIED_NAMES = [
    "author", "author_id", "monkey", "monkey_business", "keyboard",
    "keyboard_layout", "hockey", "turkey", "donkey", "secretary",
    "secretary_name", "secretariat", "secrets", "signal", "signal_strength",
    "authenticator", "authentic", "authority", "tokenizer", "tokenize",
    "tokenized", "public_key", "publickey", "sort_key", "sortkey",
    "keystone", "passport", "signatures", "sessions", "grant_type",
    "response_type", "scope", "redirect_uri", "RelayState", "login_hint",
    "p", "u", "cursor", "next", "file", "frobnicate", "zzqq",
]


def _r04b_exported_methodology_url(value):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["methodology_url"] = value
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"]["methodology_url"], report


@pytest.mark.parametrize("name", _R04B_CREDENTIAL_NAMES)
def test_r04b_credential_parameter_names_are_redacted(name):
    exported, report = _r04b_exported_methodology_url(
        f"https://example.test/method?{name}={_R04B_FAKE}&page=2"
    )
    assert exported == f"https://example.test/method?{name}=[redacted-path]&page=2"
    assert _R04B_FAKE not in report_to_json(report)


@pytest.mark.parametrize(("name", "param_value"), _R04C_PUBLIC_PARAMS)
def test_r04c_public_parameter_names_are_preserved(name, param_value):
    value = f"https://example.test/method?{name}={param_value}&page=2"
    exported, _ = _r04b_exported_methodology_url(value)
    assert exported == value


@pytest.mark.parametrize("name", _R04C_DEFAULT_DENIED_NAMES)
def test_r04c_non_public_parameter_names_are_redacted(name):
    # Default-deny: an unknown name redacts whatever its value shape, so
    # unseen parameter names are safe without being listed anywhere.
    exported, report = _r04b_exported_methodology_url(
        f"https://example.test/method?{name}=ordinary&page=2"
    )
    assert exported == f"https://example.test/method?{name}=[redacted-path]&page=2"
    assert "ordinary" not in exported.split("&")[0].split("=", 1)[1]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            f"https://example.test/method;access_token={_R04B_FAKE}?page=2",
            "https://example.test/method;access_token=[redacted-path]?page=2",
            id="matrix-access-token",
        ),
        pytest.param(
            f"https://example.test/app/page;jsessionid={_R04B_FAKE}",
            "https://example.test/app/page;jsessionid=[redacted-path]",
            id="matrix-jsessionid",
        ),
        pytest.param(
            f"https://example.test/app/page;PHPSESSID={_R04B_FAKE}?page=2",
            "https://example.test/app/page;PHPSESSID=[redacted-path]?page=2",
            id="matrix-phpsessid",
        ),
        pytest.param(
            f"https://example.test/app;lang=en;key={_R04B_FAKE}/next?page=2",
            "https://example.test/app;lang=en;key=[redacted-path]/next?page=2",
            id="matrix-mixed-ordinary-and-credential",
        ),
        pytest.param(
            f"https://example.test/method/access_token={_R04B_FAKE}?page=2",
            "https://example.test/method/access_token=[redacted-path]?page=2",
            id="path-segment-assignment",
        ),
        pytest.param(
            f"https://example.test/app#cb;jsessionid={_R04B_FAKE}",
            "https://example.test/app#cb;jsessionid=[redacted-path]",
            id="fragment-matrix",
        ),
        pytest.param(
            f"https://example.test/app#key={_R04B_FAKE}",
            "https://example.test/app#key=[redacted-path]",
            id="fragment-key",
        ),
        pytest.param(
            "https://example.test/app/page;lang=en?page=2",
            "https://example.test/app/page;lang=en?page=2",
            id="matrix-ordinary-preserved",
        ),
        pytest.param(
            "https://example.test/docs/one,two",
            "https://example.test/docs/one,two",
            id="ordinary-path-preserved",
        ),
    ],
)
def test_r04b_matrix_parameters_are_redacted(value, expected):
    exported, report = _r04b_exported_methodology_url(value)
    assert exported == expected
    assert _R04B_FAKE not in report_to_json(report)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            f"https://example.test/method?access_token={_R04B_FAKE}&file=/home/sam/secret.csv&page=2",
            "https://example.test/method?access_token=[redacted-path]&file=[redacted-path]&page=2",
            id="gpt-shape",
        ),
        pytest.param(
            "https://example.test/method?key=sortkey&page=2",
            "https://example.test/method?key=[redacted-path]&page=2",
            id="key-sortkey-tradeoff-masks",
        ),
        pytest.param(
            "https://example.test/method?code=200&page=2",
            "https://example.test/method?code=[redacted-path]&page=2",
            id="code-status-tradeoff-masks",
        ),
        pytest.param(
            f"https://example.test/callback?code={_R04B_FAKE}&state=xyz",
            "https://example.test/callback?code=[redacted-path]&state=xyz",
            id="oauth-code-masked-state-kept",
        ),
        pytest.param(
            f"https://example.test/x?next=https://example.org/cb?key={_R04B_FAKE}",
            # FIX-R1-04c default-deny: next is not public, so the whole
            # nested value masks instead of only the inner key.
            "https://example.test/x?next=[redacted-path]",
            id="nested-key",
        ),
        pytest.param(
            f"https://example.test/method?token_count=5&auth_method=oauth&page=2",
            "https://example.test/method?token_count=[redacted-path]&auth_method=[redacted-path]&page=2",
            id="metadata-over-redaction-accepted",
        ),
        pytest.param(
            f"https://example.test/query?u=admin&p={_R04B_FAKE}&page=2",
            # FIX-R1-04c default-deny: u and p are both non-public now, so
            # the pair needs no special case; both values mask.
            "https://example.test/query?u=[redacted-path]&p=[redacted-path]&page=2",
            id="influxdb-u-p-pair-masks-p",
        ),
        pytest.param(
            "https://example.test/method?p=2&page=3",
            # FIX-R1-04c default-deny: bare p redacts whatever its shape.
            "https://example.test/method?p=[redacted-path]&page=3",
            id="bare-p-default-denied",
        ),
    ],
)
def test_r04b_pinned_tradeoffs_and_regressions(value, expected):
    exported, report = _r04b_exported_methodology_url(value)
    assert exported == expected
    assert _R04B_FAKE not in report_to_json(report)


def test_r04b_key_url_redacted_in_all_report_fields(report_validator):
    value = f"https://example.test/method?key={_R04B_FAKE}&page=2"
    expected = "https://example.test/method?key=[redacted-path]&page=2"
    returns, text = _read_preset("BM-F")
    data = json.loads(text)
    side = data["series"]["strategy"]
    side.update(label=f"See {value}", source_name=value, methodology_url=value)
    contract = json.dumps(data)

    result, report, _ = run_audit(returns, contract)
    result.warnings = [f"See {value}"]
    warning_report = build_report(load_bundle(returns, contract), result, None)

    del data["target"]["compounding"]
    _, failure_report, _ = run_audit(returns, json.dumps(data))
    assert failure_report["verdict"] == "INVALID"
    for exported in (report, warning_report, failure_report):
        report_validator.validate(exported)
        assert _R04B_FAKE not in report_to_json(exported)
    assert report["contracts"]["strategy"]["methodology_url"] == expected
    assert report["contracts"]["strategy"]["source_name"] == expected
    assert warning_report["warnings"] == [f"See {expected}"]


# FIX-R1-04c: default-deny structural redesign. The FIX-R1-04b
# re-confirmation found 83 leaking shapes in conventions no name list had
# enumerated (sessid, xsrf, totp, sign, concatenated lowercase forms,
# action-link names, ASPSESSIONID*, cvv/cvc, nested u/p). Default-deny
# closes the class: only the public allowlist preserves values.
_R04C_ROUND2_NAMES = [
    # G1 session-id abbreviation, G2 XSRF spelling, G3/G4/G8 aliases
    "sessid", "sess_id", "sessId", "SESSID", "sessid2",
    "xsrf", "_xsrf", "XSRF", "xsrf2", "anticsrf", "csrfvalue",
    "totp", "hotp", "totp2", "userpin", "sign", "sign2", "cvv", "cvc",
    # G5 concatenated lowercase forms
    "verificationcode", "resetcode", "logincode", "invitecode",
    "accesscode", "otpcode", "devicecode", "usercode", "securitycode",
    "recoverycode", "backupcode", "confirmcode", "activationcode",
    "codeverifier", "oauthverifier", "userpassword", "dbpass",
    "userpass", "loginpassword", "adminpassword", "dbpassword",
    "apipassword", "clientpassword", "usersession", "sessioncookie",
    "usercredential", "serviceticket", "samlassertion", "samlrequest",
    "oauthsignature", "signaturevalue", "sigvalue", "jwtvalue",
    "userauth", "sessionauth", "twofactorcode", "onetimecode",
    "onetimepassword",
    # G6 action/link names, G7 suffixed ASP session, borderline aliases
    "magicLink", "magic_link", "magiclink", "reset_link", "invite_link",
    "unsubscribe", "confirm", "activate", "activation", "remember_me",
    "rememberme", "ASPSESSIONIDABC123", "mfa", "2fa", "pincode", "mpin",
    "tpin", "creds", "cred", "antiforgery", "sessionvalue", "sessiondata",
    # case and separator variants of the canonical credential name
    "ACCESS_TOKEN", "AccessToken", "access-token", "access%5Ftoken",
]


@pytest.mark.parametrize("name", _R04C_ROUND2_NAMES)
def test_r04c_round2_credential_shapes_are_redacted(name):
    exported, report = _r04b_exported_methodology_url(
        f"https://example.test/method?{name}={_R04B_FAKE}&page=2"
    )
    assert exported == f"https://example.test/method?{name}=[redacted-path]&page=2"
    assert _R04B_FAKE not in report_to_json(report)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            f"https://example.test/method?sessid={_R04B_FAKE}&page=2",
            "https://example.test/method?sessid=[redacted-path]&page=2",
            id="sess-id-query",
        ),
        pytest.param(
            f"https://example.test/app/page;sessid={_R04B_FAKE}?page=2",
            "https://example.test/app/page;sessid=[redacted-path]?page=2",
            id="sess-id-matrix",
        ),
        pytest.param(
            f"https://example.test/app#_xsrf={_R04B_FAKE}",
            "https://example.test/app#_xsrf=[redacted-path]",
            id="xsrf-fragment",
        ),
        pytest.param(
            f"https://example.test/app/page;cursor={_R04B_FAKE}?page=2",
            "https://example.test/app/page;cursor=[redacted-path]?page=2",
            id="opaque-cursor-matrix-default-denied",
        ),
        pytest.param(
            "https://example.test/app/page;lang=en?page=2",
            "https://example.test/app/page;lang=en?page=2",
            id="public-matrix-preserved",
        ),
        pytest.param(
            f"https://example.test/method?q=token%3D{_R04B_FAKE}&page=2",
            "https://example.test/method?q=[redacted-path]&page=2",
            id="smuggled-assignment-beats-allowlist",
        ),
        pytest.param(
            f"https://example.test/method?q=Bearer%20{_R04B_FAKE}&page=2",
            "https://example.test/method?q=[redacted-path]&page=2",
            id="bearer-prose-in-public-value",
        ),
        pytest.param(
            f"https://example.test/method?q=access_token:{_R04B_FAKE}&page=2",
            "https://example.test/method?q=[redacted-path]&page=2",
            id="colon-smuggled-assignment",
        ),
        pytest.param(
            f"https://example.test/x?next=https://example.org/q?u=admin%26p%3D{_R04B_FAKE}",
            "https://example.test/x?next=[redacted-path]",
            id="nested-encoded-u-p-pair",
        ),
        pytest.param(
            f"https://example.test/x?source=https://example.org/q?u=admin%26p%3D{_R04B_FAKE}",
            "https://example.test/x?source=[redacted-path]",
            id="nested-u-p-pair-fails-closed-under-public-name",
        ),
        pytest.param(
            "https://example.test/x?source=https://example.org/guide?page=2",
            # FIX-R1-04d strict gate: a nested URL is assignment
            # structure inside an allowlisted value, so the whole
            # value redacts; there is no nested passthrough.
            "https://example.test/x?source=[redacted-path]",
            id="nested-ordinary-url-under-public-name",
        ),
        pytest.param(
            f"https://example.test/method?%2574%256f%256b%2565%256e={_R04B_FAKE}&page=2",
            "https://example.test/method?%2574%256f%256b%2565%256e=[redacted-path]&page=2",
            id="double-encoded-name-default-denied",
        ),
        pytest.param(
            f"https://example.test/method?token%253D{_R04B_FAKE}&page=2",
            "https://example.test/method?token=[redacted-path]&page=2",
            id="double-encoded-equals",
        ),
        pytest.param(
            f"https://example.test/method?access_t\u03f2ken={_R04B_FAKE}&page=2",
            # FIX-R1-04d: a name failing the conservative shape
            # ^[A-Za-z0-9._~-]{1,64}$ masks the whole pair, name included.
            "https://example.test/method?[redacted-path]&page=2",
            id="homoglyph-name-default-denied",
        ),
        pytest.param(
            f"https://example.test/method?page={_R04B_FAKE}",
            "https://example.test/method?page=[redacted-path]",
            id="numeric-public-name-rejects-token-value",
        ),
        pytest.param(
            "https://example.test/method?year=2024&code=200&page=2",
            "https://example.test/method?year=2024&code=[redacted-path]&page=2",
            id="numeric-preserved-code-masked",
        ),
        pytest.param(
            "https://example.test/method?q=paris&lang=en&sort=desc&dataset=returns-2024"
            "&utm_source=newsletter&page=2&limit=50",
            "https://example.test/method?q=paris&lang=en&sort=desc&dataset=returns-2024"
            "&utm_source=newsletter&page=2&limit=50",
            id="ordinary-public-parameters-byte-preserved",
        ),
    ],
)
def test_r04c_default_deny_shapes(value, expected):
    exported, report = _r04b_exported_methodology_url(value)
    assert exported == expected
    assert _R04B_FAKE not in report_to_json(report)


def test_r04c_allowlist_invariant_and_order():
    from basismatch.io import (
        _CREDENTIAL_NAME_EXCEPTIONS,
        _CREDENTIAL_SUBSTRINGS,
        _PUBLIC_PARAMETER_NAMES,
    )

    # FIX-R1-04d: admission is exact. No public name's joined
    # credential-detection form contains a credential substring except
    # the pinned exceptions, and the exact allowlist check runs first
    # for those. Digit-stripped or separator-discarded spellings of a
    # public name are not public.
    from basismatch.io import _is_public_parameter, _joined_parameter_name

    for name in _PUBLIC_PARAMETER_NAMES:
        joined = _joined_parameter_name(name)
        if any(substring in joined for substring in _CREDENTIAL_SUBSTRINGS):
            assert joined in _CREDENTIAL_NAME_EXCEPTIONS
    assert _CREDENTIAL_NAME_EXCEPTIONS <= {
        _joined_parameter_name(name) for name in _PUBLIC_PARAMETER_NAMES
    }
    for mutation in ("q2", "state2", "hash2", "q_", "_q", "q%20", "q+",
                     "keyword2", "code_challenge2", "page2", "per_page2"):
        assert not _is_public_parameter(mutation), mutation
    for exact in ("q", "Q", "page", "per_page", "code_challenge",
                  "clientId", "utm_source", "state"):
        assert _is_public_parameter(exact), exact
    # Behavioural order check: code_challenge passes, code masks.
    exported, _ = _r04b_exported_methodology_url(
        "https://example.test/cb?code_challenge=abc123&code=xyz789"
    )
    assert exported == "https://example.test/cb?code_challenge=abc123&code=[redacted-path]"


# FIX-R1-04d: mechanism-level closure of URL redaction smuggling paths.
# Bounded-round decoding first, one assignment-validation path for
# literal/encoded/double-encoded/colon/JSON forms, exact allowlist
# admission, and a strict passthrough gate (fully decoded value must
# match ^[A-Za-z0-9._-]{1,64}$ with no separator at any decode level).
# Nothing that looks like a credential assignment survives in plaintext.
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # Class A: encoded-equals with a public base gets literal checks.
        pytest.param(
            f"https://example.test/method?q%3Dtoken%3D{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-enc-eq-public-token",
        ),
        pytest.param(
            f"https://example.test/method?page%3Dtoken%3D{_R04B_FAKE}",
            "https://example.test/method?page=[redacted-path]",
            id="04d-enc-eq-public-numeric-guard",
        ),
        pytest.param(
            f"https://example.test/method?q%253Dtoken%253D{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-double-encoded-equals-public",
        ),
        pytest.param(
            "https://example.test/method?q%3Dparis&page%3D2",
            "https://example.test/method?q%3Dparis&page%3D2",
            id="04d-enc-eq-clean-preserved",
        ),
        # Class B1/B2/B3: inner assignments at any position mask whole.
        pytest.param(
            f"https://example.test/method?q=license_grant%3D{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-inner-substring-free",
        ),
        pytest.param(
            f"https://example.test/method?q=x%3Dtoken%3D{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-inner-prefix-evasion",
        ),
        pytest.param(
            f"https://example.test/method?q=xx:token:{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-inner-colon-prefix",
        ),
        pytest.param(
            'https://example.test/method?q={"a":1,"token":"' + _R04B_FAKE + '"}',
            "https://example.test/method?q=[redacted-path]",
            id="04d-json-second-key",
        ),
        pytest.param(
            'https://example.test/method?q={"a":{"token":"' + _R04B_FAKE + '"}}',
            "https://example.test/method?q=[redacted-path]",
            id="04d-json-nested",
        ),
        pytest.param(
            f"https://example.test/method?q=next%3Dtoken%3D{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-inner-next-assignment",
        ),
        pytest.param(
            f"https://example.test/method?q=Bearer%2B{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-bearer-second-decode-view",
        ),
        # Class C: allowlist-name mutations are not public.
        pytest.param(
            f"https://example.test/method?q2={_R04B_FAKE}&state2={_R04B_FAKE}&page=2",
            "https://example.test/method?q2=[redacted-path]&state2=[redacted-path]&page=2",
            id="04d-allowlist-mutations",
        ),
        pytest.param(
            f"https://example.test/method?q%20={_R04B_FAKE}&page=2",
            "https://example.test/method?[redacted-path]&page=2",
            id="04d-allowlist-space-mutation-whole-pair",
        ),
        # Class D: ambiguous keys and opaque name-position secrets.
        pytest.param(
            f"https://example.test/method?token%3D{_R04B_FAKE}=2&page=2",
            "https://example.test/method?[redacted-path]&page=2",
            id="04d-mixed-delimiter-key",
        ),
        pytest.param(
            f"https://example.test/method?{_R04B_FAKE}=2&page=2",
            "https://example.test/method?[redacted-path]&page=2",
            id="04d-opaque-name-with-value",
        ),
        pytest.param(
            f"https://example.test/method?{_R04B_FAKE}",
            "https://example.test/method?[redacted-path]",
            id="04d-opaque-bare-flag",
        ),
        pytest.param(
            f"https://example.test/method#{_R04B_FAKE}",
            "https://example.test/method#[redacted-path]",
            id="04d-opaque-bare-fragment",
        ),
        # Encoded keys, semicolons, fragments, matrix positions.
        pytest.param(
            f"https://example.test/method?access%5Ftoken={_R04B_FAKE}&page=2",
            f"https://example.test/method?access%5Ftoken=[redacted-path]&page=2",
            id="04d-encoded-key-underscore",
        ),
        pytest.param(
            f"https://example.test/method?page=2;token={_R04B_FAKE}",
            "https://example.test/method?page=2;token=[redacted-path]",
            id="04d-semicolon-query-separator",
        ),
        pytest.param(
            f"https://example.test/app/page;q%3Dtoken%3D{_R04B_FAKE}?page=2",
            "https://example.test/app/page;q=[redacted-path]?page=2",
            id="04d-matrix-encoded-equals",
        ),
        pytest.param(
            f"https://example.test/method#q%3Dtoken%3D{_R04B_FAKE}",
            "https://example.test/method#q=[redacted-path]",
            id="04d-fragment-encoded-equals",
        ),
        pytest.param(
            f"https://example.test/method?q=https://example.test/cb%23q%253Dtoken%253D{_R04B_FAKE}",
            "https://example.test/method?q=[redacted-path]",
            id="04d-nested-fragment-double-encoded",
        ),
        # Strict gate consequences and preservation.
        pytest.param(
            "https://example.test/method?code_challenge=abcDEF123-_==&page=2",
            "https://example.test/method?code_challenge=[redacted-path]&page=2",
            id="04d-padded-challenge-redacts",
        ),
        pytest.param(
            "https://example.test/method?page=2&q=paris&lang=en&sort=desc"
            "&dataset=returns-2024&utm_source=newsletter&year=2024"
            "&hash=0123456789abcdef&state=xyz"
            "&code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
            "https://example.test/method?page=2&q=paris&lang=en&sort=desc"
            "&dataset=returns-2024&utm_source=newsletter&year=2024"
            "&hash=0123456789abcdef&state=xyz"
            "&code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
            id="04d-allowlist-preservation",
        ),
    ],
)
def test_r04d_mechanism_closure_shapes(value, expected):
    exported, report = _r04b_exported_methodology_url(value)
    assert exported == expected
    assert _R04B_FAKE not in report_to_json(report)
```


## `tests/integration/test_privacy.py`
```
"""Check local execution, source restrictions, and input handling."""

import ast
import logging
import re
import socket
import tomllib
from pathlib import Path

import pytest

from basismatch.io import run_audit
from basismatch.presets import examples_dir

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "src" / "basismatch"
NETWORK_NAMES = re.compile(r"\b(?:socket|urllib|requests|http\.client|httpx)\b")
CORE_MODULES = (
    "decimal_math", "dividends", "fx", "fees", "compounding", "attribution",
    "audit", "contract_diff", "alignment", "validation", "models",
)


def test_no_network_imports_or_calls():
    hits = []
    for path in sorted(SOURCE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                code = ast.unparse(node)
                if (
                    path.name == "io.py"
                    and isinstance(node, ast.ImportFrom)
                    and node.module == "urllib.parse"
                    and {alias.name for alias in node.names} <= {"quote", "unquote", "unquote_plus", "urlsplit"}
                ):
                    # These helpers operate on text and do not open connections.
                    continue
                if isinstance(node, ast.ImportFrom) and node.module:
                    code += " " + " ".join(f"{node.module}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Call):
                code = ast.unparse(node.func)
                if code in {"__import__", "importlib.import_module"} and node.args:
                    code = ast.unparse(node.args[0])
            else:
                continue
            if NETWORK_NAMES.search(code):
                hits.append((path.name, node.lineno, code))
    assert hits == []


def test_core_modules_do_not_call_float():
    hits = []
    for module in CORE_MODULES:
        path = SOURCE / f"{module}.py"
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bfloat\s*\(", line):
                hits.append((path.name, line_no))
    assert hits == []


def test_bm_g_reconciles_without_opening_a_socket(monkeypatch):
    directory = examples_dir() / "BM-G"
    returns = (directory / "returns.csv").read_text(encoding="utf-8")
    contract = (directory / "contract.json").read_text(encoding="utf-8")
    attempts = []

    def blocked_socket(*args, **kwargs):
        attempts.append("socket.socket")
        raise RuntimeError("Socket creation is disabled for this test")

    with monkeypatch.context() as patch:
        patch.setattr(socket, "socket", blocked_socket)
        result, report, _ = run_audit(returns, contract)

    assert attempts == []
    assert result.verdict == report["verdict"] == "RECONCILED"


@pytest.mark.parametrize("malformed", [False, True], ids=["valid-return", "invalid-return"])
def test_audit_does_not_log_csv_return_values(malformed, caplog, capfd):
    marker = "0.0123456789"
    value = f"{marker}%" if malformed else marker
    directory = examples_dir() / "BM-F"
    returns = (directory / "returns.csv").read_text(encoding="utf-8").replace(",0.008,", f",{value},")
    contract = (directory / "contract.json").read_text(encoding="utf-8")
    assert marker in returns
    caplog.set_level(logging.DEBUG)
    result, report, _ = run_audit(returns, contract)
    if malformed:
        # R-05 returns an INVALID report with the sanitized diagnostic.
        assert result.verdict == report["verdict"] == "INVALID"
        assert re.search(r"line 2.*period_return", report["warnings"][0])
        assert marker not in report["warnings"][0]
    else:
        assert result.verdict == "MATCH_DECLARED"

    captured = capfd.readouterr()
    assert marker not in caplog.text
    assert marker not in captured.err
    assert marker not in captured.out


def test_telemetry_is_disabled_and_app_has_no_http_urls():
    with (REPO / ".streamlit" / "config.toml").open("rb") as config_file:
        config = tomllib.load(config_file)
    assert config["browser"]["gatherUsageStats"] is False
    assert not re.search(r"https?://", (SOURCE / "app.py").read_text(encoding="utf-8"), re.I)


def test_source_does_not_claim_match_declared_verifies_truth():
    banned = ("verified true", "已验证真实")
    hits = []
    for path in sorted((REPO / "src").rglob("*.py")):
        contents = path.read_text(encoding="utf-8").casefold()
        hits.extend((path.relative_to(REPO), phrase) for phrase in banned if phrase in contents)
    assert hits == []
```


## `tests/oracle/.gitkeep`
```
```


## `tests/oracle/__init__.py`
```
```


## `tests/oracle/reference_impl.py`
```
"""Independent Decimal oracle v1, PROJECT_BOOK §§6.1–6.6."""

from decimal import Decimal, localcontext
from math import prod

ZERO = Decimal(0)
ONE = Decimal(1)


def ref_dividend_contribution(basis, d, w):
    with localcontext(prec=28):
        return {"price": ZERO, "gross_total": d, "net_total": d * (ONE - w)}[basis]


def ref_local_return(price, basis, d, w, fee_basis, f):
    with localcontext(prec=28):
        dividend = ref_dividend_contribution(basis, d, w)
        return price + dividend - (f if fee_basis == "net" else ZERO)


def ref_fx_convert(local, fx_start, fx_end):
    with localcontext(prec=28):
        return (ONE + local) * fx_end / fx_start - ONE


def ref_geometric(returns):
    with localcontext(prec=28):
        return prod((ONE + r for r in returns), start=ONE) - ONE


def ref_normalize_row(row_dict, contract_dict, target_dict):
    local = ref_local_return(
        row_dict["price_return"], target_dict["return_basis"],
        row_dict["gross_dividend_yield"], row_dict["withholding_tax_rate"],
        target_dict["fee_basis"], row_dict["fee_drag"],
    )
    if contract_dict["currency"] == target_dict["base_currency"]:
        return local
    return ref_fx_convert(local, row_dict["fx_rate_start"], row_dict["fx_rate_end"])


def _stages(row, source, target):
    price = row["price_return"]
    d, w = row["gross_dividend_yield"], row["withholding_tax_rate"]
    source_fee = row["fee_drag"] if source["fee_basis"] == "net" else ZERO
    target_fee = row["fee_drag"] if target["fee_basis"] == "net" else ZERO
    basis = target["return_basis"]
    dividend = ref_dividend_contribution(basis, d, w)
    original = row["period_return"]
    if source["return_basis"] == basis:
        a = b = original
    else:
        source_tax = d * w if source["return_basis"] == "net_total" else ZERO
        a = price + (ZERO if basis == "price" else d) - source_tax - source_fee
        b = price + dividend - source_fee
    c = price + dividend - target_fee
    base = c
    if source["currency"] != target["base_currency"]:
        base = ref_fx_convert(c, row["fx_rate_start"], row["fx_rate_end"])
    return original, a, b, c, base


def _totals(rows, source, target):
    # R-01 and book §6.4 require geometric endpoints at every stage.
    columns = list(zip(*(_stages(row, source, target) for row in rows), strict=True))
    totals = [ref_geometric(column) for column in columns]
    return totals + [totals[-1]]


def ref_waterfall(strategy_rows, benchmark_rows, s_contract, b_contract, target):
    with localcontext(prec=28):
        strategy = _totals(strategy_rows, s_contract, target)
        benchmark = _totals(benchmark_rows, b_contract, target)
        spreads = [s - b for s, b in zip(strategy, benchmark, strict=True)]
        effects = [after - before for before, after in zip(spreads, spreads[1:])]
        return {"spreads": spreads, "effects": effects}


def ref_source_spread(strategy_rows, benchmark_rows):
    """Geometric starting point, publishable as raw spread only for like currencies."""
    with localcontext(prec=28):
        return (ref_geometric(row["period_return"] for row in strategy_rows)
                - ref_geometric(row["period_return"] for row in benchmark_rows))
```


## `tests/oracle/test_oracle.py`
```
"""Seeded comparisons against the independent section 6 oracle."""

import ast
import random
from collections import defaultdict
from datetime import date
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest

from basismatch.attribution import build_waterfall
from basismatch.audit import audit_bundle, normalize_pair
from basismatch.io import build_report
from basismatch.models import AuditBundle, ContractFile, ReturnRow, SeriesContract

from . import reference_impl as ref

SEED = 20261213
LIMIT = D("1e-10")
STEPS = ("dividend_basis", "withholding", "fee", "fx", "compounding")


def test_independence():
    tree = ast.parse(Path(ref.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] != "basismatch" for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert not node.level and node.module.split(".")[0] != "basismatch"


def _basis(rng):
    return dict(return_basis=rng.choice(("price", "gross_total", "net_total")),
                fee_basis=rng.choice(("gross", "net")))


def _contract(rng):
    return dict(**_basis(rng), currency=rng.choice(("USD", "EUR")),
                reported_cumulative_method=rng.choice(("geometric", "arithmetic_sum")),
                calendar_id="synthetic", valuation_cutoff="16:00 UTC",
                source_name="synthetic", fx_fixing="16:00 UTC")


def _row(source, price, d, w, fee, start, end):
    period = ref.ref_local_return(price, source["return_basis"], d, w,
                                  source["fee_basis"], fee)
    return dict(period_return=period, price_return=price, gross_dividend_yield=d,
                withholding_tax_rate=w, fee_drag=fee, fx_rate_start=start, fx_rate_end=end)


def _random_row(rng, source):
    def sample(low, high):
        return D(rng.randint(low, high)).scaleb(-6)

    return _row(source, sample(-49999, 49999), sample(0, 5000),
                rng.choice((D(0), D("0.15"), D("0.3"))), sample(0, 1000),
                sample(800000, 1300000), sample(800000, 1300000))


def _cases():
    rng = random.Random(SEED)
    for index in range(240):
        length = rng.randint(1, 12)
        s = _contract(rng)
        b = _contract(rng) if index % 8 else s.copy()
        target = dict(**_basis(rng), base_currency="USD")
        yield s, b, target, [_random_row(rng, s) for _ in range(length)], [
            _random_row(rng, b) for _ in range(length)
        ]

    # Single-period dividend removal and fee add-back with unchanged FX.
    s = dict(_contract(rng), return_basis="net_total", fee_basis="net", currency="EUR")
    b = dict(s, return_basis="price", fee_basis="gross", currency="USD")
    target = dict(return_basis="price", fee_basis="gross", base_currency="USD")
    for tax in (D(0), D(1)):
        yield s, b, target, [
            _row(s, D("-0.499"), D("0.005"), tax, D("0.001"), D(1), D(1))
        ], [_row(b, D("-0.49"), D(0), D(0), D(0), D(1), D(1))]

    # R-01: nonzero cross-period products, arithmetic declarations and a
    # change to total return for both matching and differing source bases.
    s = dict(_contract(rng), return_basis="price", fee_basis="gross", currency="USD",
             reported_cumulative_method="arithmetic_sum")
    target = dict(return_basis="gross_total", fee_basis="gross", base_currency="USD")
    for basis in ("price", "net_total"):
        b = dict(s, return_basis=basis)
        sr = [_random_row(rng, s) for _ in range(3)]
        br = [_random_row(rng, b) for _ in range(3)]
        strategy = dict(s, reported_cumulative_return=sum(r["period_return"] for r in sr))
        benchmark = dict(b, reported_cumulative_return=sum(r["period_return"] for r in br))
        yield strategy, benchmark, target, sr, br


def _bundle(s, b, target, sr, br):
    contract = ContractFile(
        schema="basismatch.contract/1", frequency="daily", date_semantics="period_end",
        calendar_policy="exact", base_currency=target["base_currency"],
        target={k: target[k] for k in ("return_basis", "fee_basis")},
        series=dict(strategy=SeriesContract(**s), benchmark=SeriesContract(**b)),
    )
    returns = [
        ReturnRow(date=date(2026, 1, day), series_id=side, **row)
        for side, rows in (("strategy", sr), ("benchmark", br))
        for day, row in enumerate(rows, 1)
    ]
    return AuditBundle(contract=contract, returns=returns)


def _check_case(index, case, errors):
    s, b, target, sr, br = case

    def check(field, actual, expected):
        error = abs(actual - expected)
        errors[field] = max(errors[field], error)
        assert error <= LIMIT, (SEED, index, field, actual, expected, case)

    expected = ref.ref_waterfall(sr, br, s, b, target)
    spreads = expected["spreads"]
    bundle = _bundle(*case)
    result = audit_bundle(bundle)
    normalized = normalize_pair(bundle)
    assert len(normalized) == len(sr)
    for side, rows, source in (("strategy", sr, s), ("benchmark", br, b)):
        history = []
        for day, (row, actual) in enumerate(zip(rows, normalized, strict=True), 1):
            assert actual.date == date(2026, 1, day)
            history.append(ref.ref_normalize_row(row, source, target))
            check("period", getattr(actual, side + "_return"), history[-1])
            check("cumulative", getattr(actual, side + "_cumulative"), ref.ref_geometric(history))

    check("normalized_spread", result.normalized_spread, spreads[-1])
    steps = build_waterfall(*bundle.series_inputs(), bundle.contract.to_audit_target())
    for waterfall in (steps, result.waterfall) if result.waterfall else (steps,):
        assert tuple(step.step for step in waterfall) == STEPS
        for i, step in enumerate(waterfall):
            check("spread", step.spread_before, spreads[i])
            check("spread", step.spread_after, spreads[i + 1])
            check(step.step, step.effect, expected["effects"][i])
        check("closure", sum(step.effect for step in waterfall),
              result.normalized_spread - spreads[0])


def _check_endpoints(steps, raw, normalized, source_spread, comparable, required):
    if comparable:
        assert raw is not None
        assert abs(raw - source_spread) <= LIMIT
    else:
        assert raw is None
    if not required:
        assert not steps
        return

    assert tuple(step["step"] for step in steps) == STEPS
    before = D(steps[0]["spread_before"])
    after = D(steps[-1]["spread_after"])
    assert abs(before - source_spread) <= LIMIT
    assert abs(sum(D(step["effect"]) for step in steps) - (after - before)) <= LIMIT
    if raw is not None:
        assert abs(before - raw) <= LIMIT
    assert abs(after - normalized) <= LIMIT


@pytest.mark.parametrize("case", _cases())
def test_published_endpoints(case):
    s, b, target, sr, br = case
    bundle = _bundle(*case)
    result = audit_bundle(bundle)
    assert result.verdict in ("RECONCILED", "MATCH_DECLARED")
    assert result.normalized_spread is not None
    reexpressed = any(
        source["currency"] != target["base_currency"]
        or source["return_basis"] != target["return_basis"]
        or source["fee_basis"] != target["fee_basis"]
        for source in (s, b)
    )
    required = result.verdict == "RECONCILED" or reexpressed
    comparable = s["currency"] == b["currency"]
    source_spread = ref.ref_source_spread(sr, br)
    _check_endpoints([step.model_dump() for step in result.waterfall],
                     result.raw_spread, result.normalized_spread,
                     source_spread, comparable, required)

    report = build_report(bundle, result, normalize_pair(bundle))
    cumulative = report["cumulative"]
    raw = cumulative["raw_spread"]
    _check_endpoints(report["waterfall"]["steps"], None if raw is None else D(raw),
                     D(cumulative["normalized_spread"]), source_spread, comparable, required)


def test_seeded_oracle():
    errors = defaultdict(D)
    with localcontext(prec=28):
        for count, case in enumerate(_cases(), 1):
            _check_case(count, case, errors)
    assert count >= 200
    print(f"oracle v1 seed={SEED} count={count} max_error={max(errors.values())}",
          " ".join(f"{key}={value}" for key, value in errors.items()))


def test_seeded_verdicts():
    failures = []
    for index, case in enumerate(_cases(), 1):
        s, b, target, sr, br = case
        # PROJECT_BOOK §6.4 and BM-E treat source cumulative reporting as
        # diagnostic metadata. Arithmetic sums are flagged and recomputed.
        dimensions = ("return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff")
        if any(source["currency"] != target["base_currency"] for source in (s, b)):
            dimensions += ("fx_fixing",)
        matches = all(s[key] == b[key] for key in dimensions)
        expected = "MATCH_DECLARED" if matches else "RECONCILED"

        arithmetic = False
        for source, rows in ((s, sr), (b, br)):
            if source["reported_cumulative_method"] == "arithmetic_sum":
                arithmetic = True
                source["reported_cumulative_return"] = sum(row["period_return"] for row in rows)
        result = audit_bundle(_bundle(*case))
        if arithmetic:
            assert any("arithmetic" in warning.lower() for warning in result.warnings), (
                SEED, index, result.warnings
            )
        actual = result.verdict
        if actual != expected:
            differences = {key: (s[key], b[key]) for key in dimensions if s[key] != b[key]}
            failures.append(
                f"case {index} ({len(sr)} periods) {differences} target={target} "
                f"expected {expected}, got {actual}"
            )
    assert not failures, f"seed={SEED}\n" + "\n".join(failures)
```


## `tests/unit/.gitkeep`
```
```
