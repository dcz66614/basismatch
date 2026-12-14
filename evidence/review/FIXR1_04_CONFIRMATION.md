# FIX-R1-04 Confirmation — URL credential query parameters (GPT R1 P2)

Independent confirmer report. The confirmer did not build this fix and modified no code.
Repo: P049-BasisMatch, main HEAD `c1d3446` (fix commit `400cbf0`, merge `f4e3660`).
All probe credential values are fake (`FAKE_TOKEN_VALUE_123`, `FAKEPASS_123`).
Probes ran through `run_audit_data` with `methodology_url` variants (plus label /
source_name / benchmark / warnings / failure-echo placements and direct
`_is_credential_parameter` / `_redact_local_paths` calls), asserting on the exported
report JSON text. Full machine-readable probe output:
`~/workspace/p049-establishment/r1-fix-evidence/confirm04_probes.json` (363 probes),
Astra exchange: `confirm04_astra_prompt.txt` / `confirm04_astra_response.txt` in the
same directory.

## Verdict

**FIX-R1-04: NOT CLOSED**

The GPT reproduction is fixed and the segment rule is sound as far as it goes, but
ordinary, realistic credential query parameters still export their values verbatim.
The clearest examples, each confirmed in exported report JSON:

- `https://example.test/maps?key=FAKE_TOKEN_VALUE_123&q=paris` — bare `key=`
  (the Google-API-key convention) leaks.
- `https://example.test/method?access_key=FAKE_TOKEN_VALUE_123&page=2` — the
  `*_key` family leaks (`access_key`, `signing_key`, `encryption_key`,
  `master_key`, `ssh_key`, `consumer_key`, `app_key`, `appkey`,
  `subscription-key`); only the `api_key` and `private_key` sequences are covered.
- `https://example.test/callback?code=FAKE_TOKEN_VALUE_123&state=xyz` — OAuth
  authorization `code=` leaks, as do `verification_code`, `reset_code`,
  `invite_code`, `login_code`, `otp_code`, `user_code`, `device_code`, and the
  PKCE `code_verifier`.
- `https://example.test/app?PHPSESSID=FAKE_TOKEN_VALUE_123` and
  `https://example.test/app/page;jsessionid=FAKE_TOKEN_VALUE_123` — session-id
  names outside the segment set (`jsessionid`/`JSESSIONID`, `PHPSESSID`,
  `connect.sid`, `CFTOKEN`, `LtpaToken2`) leak, including the classic matrix
  parameter form `;jsessionid=` and `;access_token=` in the path.

These need no encoding tricks or parser games: a user pasting a real signed or
callback URL under any of these conventions would still publish the credential in
the exported report. That is the same defect class as the GPT R1 P2, so the P2
stays open. Borderline and out-of-scope shapes are listed separately below and are
not needed for this verdict.

## 1. GPT reproduction shape

`https://example.test/method?access_token=FAKE_TOKEN_VALUE_123&file=/home/sam/secret.csv&page=2`

Exported: `https://example.test/method?access_token=[redacted-path]&file=[redacted-path]&page=2`
— token absent, `/home/sam` absent, `page=2` present, marker present. **PASS.**

## 2. Probe results (363 probes)

| Group | Probes | Redacted / kept as expected | Leaked |
|---|---|---|---|
| 1 GPT shape | 1 | 1 | 0 |
| 2 credential names | 140 | 69 | 71 |
| 2 URL shapes (encoding, separators, fragments, nesting, userinfo, placements in URL) | 138 | 75 | 63 |
| 2 other fields (label, source_name, benchmark, fx_fixing, calendar_id) | 19 | 12 | 7 |
| 2 warnings path | 4 | 0 | 4 |
| 2 failure echo | 2 | 0 | 2 |
| 3 ordinary names | 59 | 49 kept | 10 redacted (over-redaction candidates) |

### 2.1 What the fix handles (confirmed redacted)

- All builder-pinned names: `token`, `access_token`, `refresh_token`, `id_token`,
  `api_key`, `apikey`, `x-api-key`, `password`, `passwd`, `pwd`, `secret`,
  `client_secret`, `signature`, `sig`, `authorization`, `auth`, `session`,
  `sessionid`, `cookie`, `private_key`, `credential(s)`, plus delimited/camelCase
  variants (`authToken`, `clientSecret`, `Access_Token`, `API-KEY`, `access%5Ftoken`,
  `user_access_token`, `aws_signature`, `accesstoken`, `refreshToken`).
- Real-world signed-URL and token names that happen to hit the segment set:
  `X-Amz-Signature`, `X-Amz-Credential`, `X-Goog-Signature`, `X-Goog-Credential`,
  Azure `sig=`, `oauth_token`, `oauth_signature`, `oauth_token_secret`,
  `confirmation_token`, `unsubscribe_token`, `share_token`, `view_token`,
  `edit_token`, `preview_token`, `draft_token`, `download_token`,
  `authenticity_token`, `__RequestVerificationToken`, `ASP.NET_SessionId`,
  `sso_token`, `secret_token`, `token_secret`, `bot_token`, `webhook_token`,
  `sessionKey`, `auth_key`, `bearerToken`, `id_token_hint`.
- Separators and placement: `;`, `,`, `&amp;`, `&&`, second `?`, fragment query
  forms (both sides of `?`), single-encoded names (`%61ccess_token`, `%74%6f%6b%65%6e`),
  encoded underscore, encoded equals (`%3d`/`%3D`), `+`/space/tab/NUL/newline in
  names, Cyrillic-а homoglyph (caught via the intact `token` segment), nested and
  percent-encoded nested URLs, triple nesting (depth limit redacts the whole
  value), credential value that is itself a URL, smuggled `=`-assignments inside
  plain values (`a=1?access_token=…`, `a=1%26access_token%3D…`, `q=token%3D…`),
  duplicate parameters, empty-then-real parameters.
- Userinfo: `https://user:FAKEPASS_123@example.test/method?page=1` exports as
  `https://redacted@example.test/method?page=1`; token-as-username and
  percent-encoded userinfo likewise masked. Uppercase scheme/host and
  uppercase parameter names handled. URLs in `label`, `source_name`,
  benchmark `methodology_url`/`label`, `fx_fixing`, `calendar_id`, quoted /
  parenthesised / angle-bracketed / markdown-wrapped URLs, and scheme-less
  host paths all funnel through the same sanitizer (fail-closed whole-token
  redaction where a URL cannot be preserved safely).

### 2.2 Realistic credential shapes that leak (defects)

Exact exported forms (fake value present verbatim in report JSON):

| Family | Leaking shapes (representative) |
|---|---|
| bare `key` / `*_key` | `?key=FAKE…&q=paris`, `?access_key=`, `?signing_key=`, `?encryption_key=`, `?master_key=`, `?ssh_key=`, `?consumer_key=`, `?app_key=`, `?appkey=`, `?subscription-key=` (Azure APIM) |
| bare `code` / `*_code` | `?code=FAKE…&state=xyz` (OAuth callback), `?verification_code=`, `?reset_code=`, `?invite_code=`, `?login_code=`, `?otp_code=`, `?user_code=`, `?device_code=`, `?oobCode=` (Firebase), `?code_verifier=` (PKCE), `?oauth_verifier=`, `?verifier=` |
| bearer / JWT / OTP aliases | `?bearer=`, `?jwt=`, `?otp=`, `?pin=`, `?passphrase=`, `?passcode=`, `?pass=` |
| CSRF aliases | `?csrfmiddlewaretoken=` (Django), `?csrf=`, `?_csrf=`, `?sesskey=` (Moodle), `?_wpnonce=` (WordPress) |
| session-id names | `?JSESSIONID=`, `?PHPSESSID=`, `?connect.sid=`, `?CFTOKEN=` (with `CFID`), `?LtpaToken2=` |
| matrix parameters | `/method;access_token=FAKE…?page=2`, `/app/page;jsessionid=FAKE…` — path `;name=value` assignments are never inspected |
| tickets / assertions | `?ticket=` (CAS), `?assertion=`, `?client_assertion=`, `?SAMLResponse=`, `?SAMLart=`, `?wresult=` (WS-Federation), `?sso=` |
| magic-link action names | `?magic=`, `?verify=`, `?invite=`, `?optout=` |
| concatenated / suffixed forms | `?authtoken=`, `?secretkey=`, `?appsecret=`, `?apisecret=`, `?mytoken=`, `?usertoken=`, `?tokenvalue=`, `?token2=`, `?access_token2=`, `?accessToken2=`, `?tokens=`, `?sig2=`, `?secret2=`, `?auth2=`, `?session2=`, `?key2=`, `?apikey2=`, `?api_key2=`, `?password2=`, `?pwd2=`, `?tOkEn=` |
| signed-URL extras | `?hdnea=`, `?hdnts=` (Akamai), `?hmac=` when it is the redeemable signature |

The same leaks reproduce in every report path, because the gap is in the shared
name rule, not in a funnel: `key=` and `access_key=` leak via `label`,
`source_name`, the warnings list, and the INVALID failure echo exactly as via
`methodology_url`. (Astra asked whether `port-userinfo`, `trailing-dot-host`, and
`param-after-frag-q` indicated parser defects: they do not — in each the userinfo
was masked and the layout parsed; the leaked name was `key=`, an alias gap.)

### 2.3 Borderline / out-of-scope shapes (recorded, not verdict drivers)

- **Credential in path segment:** `/token/FAKE_TOKEN_VALUE_123`,
  `/reset/FAKE_TOKEN_VALUE_123`, `/cb/FAKE_TOKEN_VALUE_123` export verbatim —
  URL paths are preserved by design and the existing path rules govern local
  paths in values/text, not web-URL path segments. Real reset/magic links do
  put credentials in paths, so this is a genuine residual exposure, but it is
  a path-scope follow-up rather than the query-parameter P2. Fragment path
  tokens behave differently: `#token/FAKE_TOKEN_VALUE_123` is redacted by the
  fragment path-like check, while a short `#token/FAKE123` is kept (word-pair
  rule); real tokens are long enough to be redacted.
- **Plain-text assignments in free-text fields:** label
  `access_token=FAKE_TOKEN_VALUE_123`, label `Bearer FAKE_TOKEN_VALUE_123`,
  source_name `feed token=FAKE…`, warning `token=FAKE…` all leak. The sanitizer
  processes URL tokens and path-like tokens in free text; bare `name=value`
  prose is outside the URL scope of FIX-R1-04 but inside the same
  `_sanitize_report_text` funnel, so a content-scanning follow-up would close it.
- **Smuggling inside ordinary values beyond `=`:** JSON-encoded
  `data=%7B%22access_token%22%3A%22FAKE…%22%7D`, colon forms
  `q=token:FAKE…` / `q=access_token:FAKE…`, and `q=Bearer%20FAKE…` leak. The
  fix's smuggled-assignment check splits on `&;?` and partitions on `=` only.
- **Double encoding:** `%2574%256f%256b%2565%256e=FAKE…` (double-encoded
  `token`), `token%253DFAKE…`, `access%255Ftoken=FAKE…` leak. Under a
  single-decode-per-layer contract these are not credential names to the
  receiving server either; hardening territory (fail closed on residual `%25`
  encodings if broader coverage is claimed).
- **Unicode homoglyphs:** `access_tοken` (Greek omicron), fullwidth
  `ｔｏｋｅｎ`, `tok`+ZWJ+`en` leak; homoglyphs are not equivalent parameter
  names under ordinary URL parsing. Hardening only.
- **Identifiers / integrity values that leak but are not credentials:**
  `client_id`, `clientId`, `AWSAccessKeyId`, `key_id`, `kid`, `thumbprint`,
  `fingerprint`, `hash`, `checksum`, `digest`, `etag`, `code_challenge`
  (PKCE hash — public by design), `public_key`, `private` (bare), `state`,
  `nonce`, `login_hint`, `RelayState`, `Key-Pair-Id`, CloudFront `Policy`,
  `presigned`, `referral`, `challenge`, `grant`, `wctx`, `wtrealm`, `wa`,
  `access`, `refresh` (bare). Keeping these is defensible; `__VIEWSTATE` /
  `__EVENTVALIDATION` (ASP.NET) sit between the groups since view state can
  carry sensitive payloads.

## 3. Over-redaction hunt

Ordinary parameters confirmed untouched (49): `author`, `monkey`, `keyboard`,
`signal`, `tokenizer`, `secretary`, `page`, `q=token` (value is the word
"token"), `lang=en`, `sort=auth_date`, `authenticator`, `authority`, `authentic`,
`tokenize`, `tokenized`, `secretariat`, `keystone`, `passport`, `signatures`,
`sessions`, `tokens` (as a list name — note `tokens=` also appears in §2.2 as a
possible credential carrier; the rule keeps it), `secrets`, `author_id`,
`keyboard_layout`, `signal_strength`, `secretary_name`, `monkey_business`,
`key=sortkey`, `code=200`, `state=CA`, `nonce`, `grant_type`,
`response_type=code`, `scope=openid`, `redirect_uri`, `file=relative/path`,
`file=report.csv`, `download`, `format`, `version`, `id`, `name=token-economics`,
`title`, `topic=auth`, `filter=session`, `category=cookie`, `type=token`,
`kind=signature`.

Redacted although plausibly ordinary (10): `token_count=5`, `session_timeout=30`,
`auth_method=oauth`, `token_type=Bearer`, `signature_date=2026-01-01`,
`cookie_policy=accepted`, `session_count=3`, `password_hint=pet`,
`secret_question=city`, and `file=notes/token-economics.csv` (the last is the
pre-existing path-like value rule, not the credential-name rule). These are the
expected cost of segment matching (`token`/`session`/`auth`/`signature`/`cookie`/
`password`/`secret` as segments) and err in the privacy-safe direction;
`password_hint` and `secret_question` answers are arguably sensitive themselves.
No ordinary name from the builder's pinned list (`author`, `monkey`, `keyboard`,
`secretary`, `signal`, `authenticator`, `tokenizer`, `page`, `q`, `lang`) is
wrongly redacted.

Note the direct trade-off the closure must resolve: today `key=sortkey` and
`code=200` survive *because* bare `key`/`code` are not credential names. A
name-only sanitizer cannot keep those and also hide Google API keys and OAuth
authorization codes under the same names; privacy-first default is to mask.

## 4. Regression runs

- `.venv/bin/python -m pytest tests/integration/test_io.py -k "r04 or rr2_01" -q`
  → **1194 passed**, 373 deselected.
- `.venv/bin/python -m pytest -q` → **2292 passed**.

Both match the builder's expectations; no regression from the fix itself.

## 5. Astra judgment (WorkBuddy gpt-6.2-astra)

The fix diff and the full probe summary were sent to gpt-6.2-astra
(`confirm04_astra_prompt.txt` / `confirm04_astra_response.txt`). Astra's verdict:
**NOT CLOSED** — "`key` carrying an API key, `code` carrying an OAuth
authorization code, and `JSESSIONID` carrying a session credential are all
ordinary URL query parameters… Those cases alone keep the P2 open."

Classification summary: fix bare `key` and credential-bearing `*_key` compounds
(not every `*_key` — `public_key`/`sort_key` show why); fix bare `code` and
redeemable `*_code` names; add exact aliases `bearer`, `jwt`, `otp`, `pin`,
`passphrase`, `passcode`, `pass`, `csrf`, `_csrf`, `csrfmiddlewaretoken`; add
session names `JSESSIONID`, `PHPSESSID`, `connect.sid`, `CFTOKEN`, `LtpaToken2`
(case-insensitive); fix CAS `ticket`, SAML `assertion`/`SAMLResponse`/`SAMLart`/
`wresult`, `oauth_verifier`, `code_verifier` (while `code_challenge` is not the
verifier); magic-link names are in scope when the value confers the action; fix
known concatenated compounds, numbered aliases, and mixed case by whole-name
case-insensitive comparison plus trailing-digit handling, without substring
matching that would catch `tokenizer`/`secretary`. Matrix parameters and
path-segment credentials are a separate path scope (matrix session IDs first);
JSON/colon smuggling and plain-text assignments are a separate content-scanning
scope, though any URL in a label/warning/failure report must get the same query
protection (it does — the leaks there are the same alias gaps). Double encoding
and homoglyphs are hardening, not blockers. Additional real-world names Astra
supplied — `subscription-key`, `oobCode`, `user_code`, `device_code`,
`client_assertion`, `sesskey`, `_wpnonce`, `hdnea`, `hdnts` — were probe-verified
by the confirmer: **all leak** today. Over-redaction of `token_count`,
`auth_method`, `token_type` etc. is acceptable for a privacy-first export.

Minimal closure per Astra: keep the segment rule; add the exact aliases and
bounded case/digit handling; apply uniformly wherever report text contains a
supported URL; pin representative cases against the serialized report (credential
absent, unrelated `page=2` survives); resolve the `key=sortkey` / `code=200`
trade-off by defaulting to mask.

## 6. Confirmer's conclusion

The fix's mechanics — segmentation, decoding, separator/fragment/nesting
handling, userinfo masking, fail-closed fallbacks, and the single
`_sanitize_report_text` funnel — all held up under probing; no parser bypass of a
*recognized* credential name was found. The residual defect is coverage of the
name rule: realistic credential conventions (`key`, `*_key`, `code`, `*_code`,
session-id aliases, CSRF aliases, bearer/jwt/otp/pin/passphrase, tickets and
assertions, magic-link names, concatenated and digit-suffixed forms) and matrix
parameters still leak. Until those are covered, exported reports can still carry
live credentials from ordinary URLs.

**FIX-R1-04: NOT CLOSED**

---

## Re-confirmation after FIX-R1-04b (commit `f0d6478`, merge `e8fdf8a`)

Independent re-confirmer report. The re-confirmer did not build FIX-R1-04b and
modified no code. Repo: P049-BasisMatch, main HEAD `e8fdf8a`. All probe
credential values are fake (`FAKE_TOKEN_VALUE_123`, `FAKEPASS_123`). Probes ran
through `run_audit` asserting on exported report JSON text, plus direct
`_is_credential_parameter` cross-checks. Evidence:
`~/workspace/p049-establishment/r1-fix-evidence/confirm04b_probes.py` /
`confirm04b_probes.json` / `confirm04b_probes.txt` (1,170 recorded probe
results), `confirm04b_supplement.txt`, `confirm04b_spot_placements.txt`,
`confirm04b_pytest_r04.txt`, `confirm04b_pytest_full.txt`,
`confirm04b_astra_prompt.txt` / `confirm04b_astra_response.txt` /
`confirm04b_astra_call_log.txt`.

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

FIX-R1-04b closes everything the first confirmation found: all 98
originally-leaking corpus URL shapes now redact, the 25 item-1 shapes redact
in every report placement (75/75), and of the parent-specified fresh-hunt
list only `sessid` and `magicLink` still leak. The fresh hunt nevertheless
found realistic credential parameter shapes, none of them listed by the
builder or the first confirmer, whose fake values export verbatim. The
clearest, each confirmed in exported report JSON and in label / source_name /
warnings / failure-echo placements:

- `https://example.test/method?sessid=FAKE_TOKEN_VALUE_123&page=2` — the
  `sessid` / `sess_id` / `sessId` session-id abbreviation family leaks
  (`sid`, `sessionid`, `session_id`, `PHPSESSID`, `JSESSIONID`,
  `connect.sid`, `sesskey` are all masked), including `;sessid=` matrix,
  `/sessid=` path-assignment, `#sessid=` fragment, `%73essid` encoded-name,
  nested, smuggled and duplicate forms.
- `https://example.test/method?_xsrf=FAKE_TOKEN_VALUE_123&page=2` — the XSRF
  spelling of CSRF leaks (`xsrf`, `_xsrf`, `XSRF`, `anticsrf`, `csrfvalue`
  and their matrix/fragment/encoded/nested forms) while `_csrf` is masked.
- `https://example.test/method?totp=FAKE_TOKEN_VALUE_123&page=2` and
  `?sign=FAKE_TOKEN_VALUE_123` — TOTP/HOTP one-time-code names and the
  payment-API signature name `sign` (Alipay/WeChat convention) leak while
  `otp` and `sig`/`signature` are masked.
- `https://example.test/method?verificationcode=FAKE_TOKEN_VALUE_123&page=2`
  — concatenated lowercase multiword names leak as a class
  (`verificationcode`, `resetcode`, `accesscode`, `otpcode`, `usercode`,
  `codeverifier`, `userpassword`, `dbpass`, `usersession`, `usercredential`,
  `serviceticket`, `oauthsignature`, `onetimepassword`, …) although every
  snake_case and camelCase spelling of the same names is masked, and
  concatenated `token`/`secret`/`key` forms (`authtoken`, `secretkey`) are
  masked. The concatenated rule covers token/secret/key/passcode/passphrase
  suffixes but not code/password/pass/verifier/session/credential/signature
  suffixes.
- `https://example.test/method?magicLink=FAKE_TOKEN_VALUE_123&page=2` —
  magic-link compounds (`magicLink`, `magic_link`, `magiclink`,
  `reset_link`, `invite_link`) and sibling action names (`unsubscribe`,
  `confirm`, `activate`) leak while whole-name `magic`/`verify`/`invite`/
  `optout` are masked.

WorkBuddy gpt-6.2-astra, given the `f0d6478` diff and the full probe
results, reached the same verdict independently: "`sess_id`, `_xsrf`, and
`sign` alone are enough to keep it open." A user pasting a real URL under
any of these conventions would still publish the credential in the exported
report, so the P2 stays open. The fix mechanics themselves held up: no
parser bypass of a *recognized* credential name was found in the fresh hunt
(encoded names, matrix parameters, fragments, nesting, smuggled assignments,
userinfo, uppercase scheme/host, quoted/parenthesised/angle-bracketed label
URLs all redact recognized names; markdown-wrapped and scheme-less label
URLs fail closed to `[redacted-path]`). The residual defect is again name
coverage, plus one pair-rule boundary (encoded nested `u`/`p`, §3 G9).

### 1. Corpus rerun (confirm04_probes.json)

337 URL shapes rerun via `methodology_url`, plus the uppercase-scheme shape
in the supplement (338th; the corpus's field/warning/failure shapes are
replicated in §2 and §6 below).

| Group | Result |
|---|---|
| 1-GPT shape | redacted |
| 2-names (140) | 69 originally redacted still redacted; 60 originally leaking now redacted; 11 still leak, all identifier keeps (`state`, `client_id`, `clientId`, `private`, `public_key`, `key_id`, `kid`, `thumbprint`, `fingerprint`, `digest`, `checksum`) |
| 2-shapes (138) | 74 originally redacted still redacted; 38 originally leaking now redacted; 25 still leak = 12 identifier/integrity queries (`hash`, `checksum`, `etag`, `presigned`, CloudFront `Policy`, `referral`, `challenge`, `code_challenge`, `grant`, `RelayState`, `login_hint`, `wctx`) + 13 documented residuals (§6) |
| 3-ordinary (59) | 45 kept verbatim; 14 changed, exactly the accepted privacy-safe over-redactions (`tokens`, `token_count`, `session_timeout`, `auth_method`, `token_type`, `signature_date`, `cookie_policy`, `session_count`, `password_hint`, `secret_question`, `key=sortkey`, `code=200`, `nonce`, `file=notes/token-economics.csv`) |

Zero regressions: no originally-redacted shape now leaks. The 98
originally-leaking URL shapes are 98/98 closed, matching the builder's
`fix04b_probe_rerun.txt` (98 closed, 36 still leaking in the same two
judged classes, 0 regressed).

### 2. Item-1 shapes in all placements

`key`, `access_key`, `signing_key`, `code` (with `state=xyz` preserved),
`verification_code`, `oobCode`, `code_verifier`, `PHPSESSID`,
`;jsessionid=` matrix, `bearer`, `jwt`, `otp`, `pin`, `passphrase`,
`csrfmiddlewaretoken`, `ticket`, `SAMLResponse`, `hdnea`, `sesskey`,
`_wpnonce`, `authtoken`, `secretkey`, `mytoken`, `token2`, `access_token2`
— each probed in `methodology_url` + `label` + `source_name` (one report),
in `warnings` (via `build_report`), and in the INVALID failure echo:
**75/75 redacted**, fake value absent from every exported report JSON.
Spot placements confirm the same funnel for the new gaps:
`sessid`/`xsrf` URLs leak identically via benchmark `methodology_url` and
`label`, strategy `fx_fixing` and `calendar_id`
(`confirm04b_spot_placements.txt`) — the gaps are in the shared name rule,
not in any funnel.

### 3. Fresh leak hunt

250 credential-expected probes (parent-specified list plus confirmer
additions: session/CSRF/OTP/signature aliases, concatenated forms,
action/link names, matrix/fragment/encoded/nested/smuggled/userinfo
shapes, InfluxDB pair variants): **167 redacted, 83 leak**. Closed from the
parent list include `accessToken`, `X-Amz-Signature`, `X-Amz-Credential`,
`sig`, `hmac`, `auth_token`, `session_token`, `id_token`, `refreshToken`,
`clientSecret`, `privateKey`, `sshKey`, `masterKey`, `appSecret`,
`shared_secret`, `webhook_secret`, `signingSecret`, `encryptionKey`,
`decryption_key`, `vault_token`, `bearer_token`, `oauth_token`,
`oauth_verifier`, `SAMLRequest` (mixed-acronym spelling probed directly),
`wresult`, `__VIEWSTATE`, `__EVENTVALIDATION`, `cfid`, `cftoken`,
`ltpaToken2`, `connect.sid`, `sid`, `sessionId`, `authCode`, `loginCode`,
`resetToken`, `inviteToken`, `verificationToken`, `passwordResetToken`,
`;token=` and `;sessionid=` matrix forms, `#access_token=` fragment,
`access%5Ftoken` encoded name, `ACCESS_TOKEN`, `token1`, `token99`, and the
InfluxDB `u`/`p` pair (direct, `p`-first, uppercase `U`/`P`, encoded `%70`
name, semicolon and fragment forms). Every leak below was re-probed in
label / source_name / warnings / failure-echo placements (249 placement
probes): all leak identically.

| Group | Leaking shapes | Count |
|---|---|---|
| G1 session-id abbreviation | `sessid`, `sess_id`, `sessId`, `SESSID`, `sessid2`; `;sessid=`, `/sessid=`, `#sessid=`, `%73essid`, nested `?next=…sessid=`, smuggled `q=1%26sessid%3D`, comma-smuggled, duplicate | 13 |
| G2 XSRF spelling | `xsrf`, `_xsrf`, `XSRF`, `xsrf2`, `anticsrf`, `csrfvalue`; matrix/path/fragment/encoded/nested/smuggled forms | 12 |
| G3 one-time-code aliases | `totp`, `hotp`, `totp2`, `userpin` | 4 |
| G4 signature abbreviation | `sign`, `sign2` | 2 |
| G5 concatenated lowercase | `verificationcode`, `resetcode`, `logincode`, `invitecode`, `accesscode`, `otpcode`, `devicecode`, `usercode`, `securitycode`, `recoverycode`, `backupcode`, `confirmcode`, `activationcode`, `codeverifier`, `oauthverifier`, `userpassword`, `dbpass`, `userpass`, `loginpassword`, `adminpassword`, `dbpassword`, `apipassword`, `clientpassword`, `usersession`, `sessioncookie`, `usercredential`, `serviceticket`, `samlassertion`, `samlrequest`, `oauthsignature`, `signaturevalue`, `sigvalue`, `jwtvalue`, `userauth`, `sessionauth`, `twofactorcode`, `onetimecode`, `onetimepassword` | 38 |
| G6 action/link names | `magicLink`, `magic_link`, `magiclink`, `reset_link`, `invite_link`, `unsubscribe`, `confirm`, `activate`, `remember_me`, `rememberme` | 10 |
| G7 legacy ASP session | `ASPSESSIONIDABC123` (ASPSESSIONID + random suffix) | 1 |
| G8 payment verification | `cvv`, `cvc` | 2 |
| G9 nested InfluxDB pair | `?next=https://example.org/q?u=admin%26p%3DFAKE…` — the `p` value survives; the pair rule does not reach the smuggled assignment inside the nested URL's encoded query | 1 |

Mechanism, confirmed by `_is_credential_parameter` cross-check: `sessid`
matches no segment (`sid` and `sessionid` do), `xsrf` matches no segment
(`csrf` does), `totp`/`sign` are absent from the segment set, G5 names are
single segments whose suffixes (`code`, `password`, `pass`, `verifier`,
`session`, `cookie`, `credential`, `ticket`, `assertion`, `signature`,
`jwt`, `pin`, `auth`, `csrf`) are outside `_is_concatenated_credential`'s
suffix list, and G6 link compounds fail the whole-name-only `magic` match
(`magic_link` segments to `magic`+`link`, neither a credential segment).

### 4. Borderline classification

36 borderline probes, all leak by construction (names outside the rule).
Classification follows Astra's judgment (§8), with re-confirmer notes:

- **Realistic blockers (Astra class (a)):** `mfa`, `2fa`, `pincode`
  (privacy-first despite the postal-code use), `mpin`, `tpin`, `creds`,
  `cred`, `antiforgery`, `sessionvalue`, `sessiondata`, `activation`, and
  `s` in its Imgix signed-URL use (on an unrelated URL bare `s` is a
  defensible keep by name alone; closing it needs Imgix-domain scoping or a
  conservative global mask). Within §3, Astra downgrades two G5/G6 members
  to non-blocking: lowercase `samlrequest` (an authentication *request* is
  not a bearer assertion; the spec spelling `SAMLRequest` is redacted) and
  `remember_me`/`rememberme` as request parameters (conventionally a login
  checkbox; the persistent-login cookie value is the credential, and
  `remember_token` is masked). Both remain hardening candidates, recorded
  here so the leak table is not read as 83 equal blockers.
- **Acceptable only if documented (class (b)):** `p` paired with `user=`
  instead of `u=`, matrix `;p=` with `?u=` in the query (same-list,
  literal-companion limits of the InfluxDB rule — G9 is explicitly not
  covered by this exception), and the opaque-value boundary for
  `dsn`/`connection_string` (bare values leak, but recognizable embedded
  forms are redacted: `connection_string=Server=db;Password=FAKE…` redacted
  via the smuggled-assignment check, `database_url` userinfo masked).
- **Defensible keeps (class (c)):** `basic`, `spnego`, `negotiate`,
  `oauth` (scheme/protocol labels), `t`, `k`, `keypair`, `proof`, `signed`,
  `approval`, `share`, `download`, `access`, `refresh`, `private`, `grant`,
  `challenge` (ambiguous action/status/protocol fields, consistent with
  the first confirmation's §2.3), `p` alone (pinned builder trade-off),
  `u` alone (username identifier), `dsn`/`connection_string` bare values.

### 5. Over-redaction guardrails

All parent-specified ordinary names preserved verbatim: `author`, `monkey`,
`keyboard`, `secretary`, `signal`, `authenticator`, `tokenizer`, `hockey`,
`turkey`, `page`, `q`, `lang`, `country_code`, `currency_code`,
`language_code`, `code_challenge`, `key_id`, `public_key`, `client_id`,
`hash`, `checksum`, `state`, `sortkey` — plus 55 further ordinary probes
(camelCase forms `currencyCode`/`codeChallenge`/`publicKey`/`sortKey`,
`author_id`, `monkey_business`, `keyboard_layout`, `secretary_name`,
`tokenizer_value`, `public_key_id`, `grant_type=authorization_code`,
`response_type=code`, `q=token`, `topic=auth`, `name=token-economics`,
`redirect_uri`, matrix `;lang=en`, fragment `#section=2`, …): **77/77
preserved**, and the OAuth callback probe exports `code=[redacted-path]`
with `state=xyz` intact. Fresh KEEP list: 88/99 preserved; the 11 redacted
are privacy-safe segment-rule costs (`AWSAccessKeyId`, `Key-Pair-Id`,
`primary_key`, `cache_key`, `foreign_key`, `lang_code`, `zip_code`,
`postal_code`, `status_code`, `area_code`, `code_challenge_method`).
Accepted over-redactions recorded, all redacted as expected:
`token_count`, `token_type`, `auth_method`, `tokens`, `nonce`,
`session_timeout`, `session_count`, `signature_date`, `cookie_policy`,
`password_hint`, `secret_question`, `key=sortkey`, `code=200`,
`mac=AA-BB-CC`, `code_challenge_method=S256`, `lang_code=en`,
`zip_code=90210`, `status_code=200`, `file=notes/token-economics.csv`.
No guardrail failure; nothing ordinary from the builder's pinned list is
wrongly redacted.

### 6. Residual honesty

`docs/KNOWN_LIMITATIONS.md` names every out-of-scope residual from the
first confirmation's §2.3 — credential-in-path-segment (with the
`/reset/<token>` example), plain-text `name=value` assignments and bearer
prose in free-text fields, JSON/colon smuggling, double-percent-encoded
names, Unicode homoglyph names — plus the matrix-parameter coverage claim
and the OAuth `state` retention decision (7/7 text checks present).
Behaviour matches the text: `/reset/FAKE…`, `/token/FAKE…`, `/cb/FAKE…`
export verbatim; label `access_token=FAKE…`, label `Bearer FAKE…`,
source_name `feed token=FAKE…` and warning `token=FAKE…` leak;
JSON-encoded and colon-smuggled assignments leak; double-encoded `token`
and `token%253D` leak; Greek-omicron and fullwidth homoglyph names leak;
`state` values are retained. Three incidental improvements beyond the
documented residuals: double-encoded underscore `access%255Ftoken` now
redacts (the decoded segment ends in `token`), ZWJ-split `tok<ZWJ>en` now
redacts (joined-name check), and fragment `#token/FAKE…` redacts via the
fragment path-like check. Residual honesty **passes**; the class-(b) items
in §4 should be added to the limitations text if they are accepted as
residuals rather than closed.

### 7. Regression runs

- `.venv/bin/python -m pytest tests/integration/test_io.py -k "r04 or rr2_01" -q`
  → **1355 passed**, 373 deselected.
- `.venv/bin/python -m pytest -q` → **2458 passed**.

Both match the builder's expectations; no regression from FIX-R1-04b.

### 8. Astra judgment (WorkBuddy gpt-6.2-astra)

The `f0d6478` diff and the full probe results were sent to gpt-6.2-astra
(`confirm04b_astra_prompt.txt` / `confirm04b_astra_response.txt`; attempt 1
succeeded). Astra's verdict: **NOT CLOSED** — "Session/XSRF aliases,
TOTP/HOTP and PIN fields, `sign`, joined credential and capability-link
names, suffixed ASP session IDs, CVV/CVC, Imgix `s`, and the encoded
nested `u`/`p` password still export verbatim."

Classification summary: G1–G4, G7–G9 are class (a) realistic blockers
(`sessid`/`sess_id` are conventional abbreviations — Bitrix `sessid` cited;
Tornado `_xsrf` makes the XSRF gap indefensible next to masked `_csrf`;
`sign` is the Alipay signature name and masking `sign=positive` is an
acceptable cost like `code=200`; G9 is ordinary component encoding, not
the documented double-encoding residual). G5 joined names are class (a)
except lowercase `samlrequest` (class (c) for this P2; `codeverifier`
blocks despite `code_verifier` being the spec spelling). G6 link/action
names are class (a) except `remember_me`/`rememberme` as request
parameters (class (c)). Borderline class (a): `mfa`, `2fa`, `pincode`,
`mpin`, `tpin`, `creds`, `cred`, `antiforgery`, `sessionvalue`,
`sessiondata`, `activation`, Imgix `s`. Class (b): `p` with `user=`,
matrix `;p=` pairing, unparsed connection-string boundary. Class (c):
`basic`, `spnego`, `negotiate`, `oauth`, `t`, `k`, `keypair`, `proof`,
`signed`, `approval`, `share`, `download`, `access`, `refresh`, `private`,
`grant`, `challenge`, `p`/`u` alone.

Minimal closure per Astra: exact normalized names `sessid`, `xsrf`,
`totp`, `hotp`, `sign`, `cvv`, `cvc` (existing joined/digit normalization
covers `sess_id`, `_xsrf`, `sign2`); whole-joined-name matches for
`anticsrf`, `csrfvalue`, `userpin`, the G5 list except `samlrequest`,
`magiclink`, `resetlink`, `invitelink`, `unsubscribe`, `confirm`,
`activate`, `activation`, `mfa`, `2fa`, `pincode`, `mpin`, `tpin`,
`creds`, `cred`, `antiforgery`, `sessionvalue`, `sessiondata` (no generic
`*code`/`*pass`/`auth*` expansion necessary); case-insensitive full-match
`aspsessionid[a-z0-9]+`; Imgix-scoped (or conservative global) `s`; G9
fixed at the nested-list boundary (pair detection after nested extraction,
or fail-closed enclosing value; no cross-list correlation); pin the
encoded nested case in a serialized-report test; document the class-(b)
limits in `KNOWN_LIMITATIONS.md`. The re-confirmer concurs, noting the G5
class could equally be closed by extending `_is_concatenated_credential`'s
suffix list (code/password/pass/verifier/session/credential/signature/
ticket/assertion/auth/cookie/jwt/pin/csrf) with the existing ordinary
guards; Astra's exact-name list is the narrower change and avoids new
over-redaction surface (e.g. `pincode` postal use is decided explicitly
either way).

### 9. Re-confirmer's conclusion

FIX-R1-04b is a complete closure of the first confirmation's findings —
corpus, placements, matrix parameters, guardrails, residuals and suites
all verify — but the fresh hunt shows the name rule still misses realistic
credential conventions a strict R2 would flag: the `sessid` and `xsrf`
alias families, `totp`/`hotp`, `sign`, concatenated lowercase
code/password/verifier/session/credential forms, magic-link compounds and
sibling action names, suffixed ASP session IDs, `cvv`/`cvc`, and the
encoded nested `u`/`p` pair. Until those are covered (or the class-(b)
subset is explicitly documented as accepted residuals), exported reports
can still carry live credentials from ordinary URLs.

**FIX-R1-04: NOT CLOSED**

---

## Re-confirmation after FIX-R1-04c (commit `cba3267`, merge `7aa72f0`)

Independent adversarial re-confirmer report. The re-confirmer did not build
FIX-R1-04c and modified no code. Repo: P049-BasisMatch, main HEAD `7aa72f0`.
All probe credential values are fake (`FAKE_TOKEN_VALUE_123`, `FAKEPASS_123`).
Probes ran through `run_audit_data` with `methodology_url` variants (plus
label / source_name / warnings / INVALID failure-echo placements), asserting
on exported report JSON text. Evidence:
`~/workspace/p049-establishment/r1-fix-evidence/confirm04c_novelty_grep.txt`,
`confirm04c_probes.py` / `confirm04c_probes.json` / `confirm04c_probes.txt`
(424 probes), `confirm04c_supplement.py` / `confirm04c_supplement.json` /
`confirm04c_supplement.txt` (47 probes), `confirm04c_astra_names.txt`,
`confirm04c_astra_prompt.txt` / `confirm04c_astra_response.txt` /
`confirm04c_astra_call_log.txt`.

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

The builder's central claim holds for direct parameters: 92 credential
parameter names that appear in no test and no prior confirmation corpus
(§1), 42 mutations of those names, and 6 further names invented by
gpt-6.2-astra all redact in query, matrix, and fragment positions and in
every report placement. Default-deny closes the direct-parameter class by
construction — an unseen name is safe because it is redacted, not because
it was listed. The two name-list failure modes of FIX-R1-04 and FIX-R1-04b
do not recur.

The P2 stays open because the guarantee stops at the parameter boundary.
Credential assignments that reach the exporter through the allowlist
still leak, in shapes the builder's own documentation claims to mask
(`docs/DATA_CONTRACT.md`: preserved values pass smuggled-assignment checks
"which take precedence over the allowlist", naming colon and JSON forms;
`docs/KNOWN_LIMITATIONS.md` lists only path-segment, plain-text-outside-URL,
and homoglyph-smuggled residuals). The clearest, each confirmed verbatim
in exported report JSON and in label / source_name / warnings /
failure-echo placements:

- `https://example.test/method?q%3Dtoken%3DFAKE_TOKEN_VALUE_123` — an
  encoded-equals assignment whose base name is allowlisted (`q`, `page`,
  `search`, `state`, `hash`, `dataset`, `year`) is kept as written with
  no inspection of the value part, so even the enumerated name `token`
  leaks, and `page%3Dtoken%3D…` bypasses the numeric guard (Class A, §3).
- `https://example.test/method?q=license_grant%3DFAKE_TOKEN_VALUE_123` —
  a smuggled assignment whose inner name contains no credential substring
  leaks in equals, colon, and JSON forms under every allowlisted outer
  name probed (Class B1); prefix forms `?q=x%3Dtoken%3D…`,
  `?q=xx:token:…` and JSON forms `?q={"a":{"token":"…"}}`,
  `?q={"a":1,"token":"…"}` leak even the enumerated name `token`
  (Classes B2/B3).
- `https://example.test/method?token%3DFAKE_TOKEN_VALUE_123=2` — a
  credential assignment encoded into the parameter key is copied into
  the report verbatim (the value `2` redacts; the key does not)
  (Class D, mixed-delimiter subset).

WorkBuddy gpt-6.2-astra, given the `cba3267` diff and the full probe
results, reached the same verdict independently and classified Classes
A, B1, B2, B3 and the mixed-delimiter key case as blockers (§7). A user
pasting a real URL carrying any of these shapes would still publish the
credential in the exported report, so the P2 stays open. Allowlist-name
mutations (`q2`, `state2`, `q_`, …) and opaque name-position secrets
(bare-flag `?<token>`, `#<token>`) also export verbatim; Astra classifies
both as nonblocking only with explicit documentation the current text
does not provide (Classes C and D-opaque, §3–§4).

### 1. Novel-name probes (the core test)

Novelty was proven before probing: each candidate name was searched
case-insensitively as a fixed string across repo `tests/`, `evidence/`,
and `r1-fix-evidence/` (`confirm04c_novelty_grep.txt`). Bare-word
candidates whose hits were unrelated prose (`license` in LICENSE
checklists, `grant`, `capability`, `verification`, `pairing`, `lease`,
`permit`, `redeem`, `claim`, `coupon`) were dropped in favour of compound
forms with zero hits. The 92 probed names, all zero-hit:

| Family | Names |
|---|---|
| DocuSign envelope grants | `envelope_grant`, `signing_envelope_grant`, `envelope_access_grant` |
| Salesforce frontdoor | `sfdc_access_grant`, `salesforce_frontdoor`, `frontdoor_grant` |
| SAP SSO | `MYSAPSSO2`, `sap_logon_grant`, `sap_sso_grant` |
| Provider OAuth grants | `kakao_oauth_grant`, `line_login_grant`, `wechat_oauth_grant`, `apple_oauth_grant`, `google_oauth_grant` |
| JWT-family in query | `jwe`, `jws`, `paseto`, `dpop_proof`, `biscuit_grant`, `macaroon_grant`, `cnf_grant`, `dpop_grant`, `proof_grant`, `subject_grant`, `actor_grant`, `delegation_grant`, `impersonation_grant`, `obo_grant` |
| Signed-URL families | `x-oss-security-token`, `q-signature`, `X-Goog-Encryption-Key`, `x-cos-security-token`, `azure_sas_grant`, `signed_download_grant` |
| API-gateway keys | `x-rapidapi-key`, `x-goog-api-key`, `x-amzn-apigateway-api-key`, `apigee_grant`, `kong_consumer_grant` |
| Webhook secrets as query | `x-slack-signature`, `stripe_signature`, `x-shopify-hmac-sha256`, `x-gitlab-token`, `gitlab_webhook_grant` |
| Session variants | `ci_session`, `rack.session`, `koa.sess`, `AWSALB`, `ARRAffinity`, `BIGipServer`, `.ASPXAUTH`, `FedAuth`, `rtFa`, `connect_sid`, `express_sid`, `tomcat_session_grant` |
| CSRF variants | `gorilla.csrf.Token`, `_authenticity_token`, `xsrf_grant`, `form_verification_grant`, `rails_authenticity_grant` |
| One-time-link params | `dl_token`, `public_token`, `private_token`, `temp_token`, `tempkey`, `download_link`, `share_link`, `access_link`, `secure_link`, `login_link`, `onetime_link`, `expiring_link`, `temporary_link`, `private_link`, `public_link`, `guest_access_grant` |
| Substring-free grants | `license_grant`, `voucher_grant`, `coupon_grant`, `access_grant`, `verification_grant`, `pairing_grant`, `lease_grant`, `permit_grant`, `redeem_grant`, `claim_grant`, `enrollment_grant`, `cap_grant`, `voucher`, `enrollment`, `refresh_grant` |

Result: **92/92 redacted** via `methodology_url`
(`?name=FAKE_TOKEN_VALUE_123&page=2` exports `name=[redacted-path]` with
`page=2` intact). Mutations of eight novel names — camelCase
(`licenseGrant`, `dlToken`), SCREAMING (`LICENSE_GRANT`, `PASETO`),
mixed case (`LiCeNsE_GrAnT`), hyphenated (`license-grant`), dotted
(`license.grant`), digit-suffixed (`license_grant2`, `paseto2`),
plus-joined (`license+grant`), percent-encoded names (`%6cicense_grant`,
`envelope%5Fgrant`), double-encoded name (`%256cicense_grant`),
encoded-equals (`license_grant%3D…`), matrix (`;license_grant=`),
fragment (`#license_grant=`, `#/cb?license_grant=`), path assignment
(`/method/license_grant=`), Greek-homoglyph and fullwidth direct names:
**42/42 redacted**. Six novel names (`license_grant`, `envelope_grant`,
`ci_session`, `dl_token`, `rtFa`, `MYSAPSSO2`) in methodology_url +
label + source_name, warnings, and the INVALID failure echo:
**18/18 redacted**. Astra's own six unseen names (`pgt`, `wstoken`,
`tempauth`, `wosid`, `msExchEcpCanary`, `cf-turnstile-response`) in
query, matrix, and fragment positions: **18/18 redacted**
(`confirm04c_astra_names.txt`). The claim "unseen credential parameter
names are safe by construction" is **proven for direct parameters**.

### 2. What held

- **Preservation:** 66 allowlisted realistic URLs preserved byte-for-byte,
  including `page=2`, `per_page=50`, `q=paris`, `lang=en`, `sort=desc`,
  `dataset=returns-2024`, `utm_source=newsletter`, `year=2024`,
  `state=xyz`, `hash=<hex>`, `code_challenge=<base64url>` (including
  `==` padding), country/currency/language/locale codes,
  `client_id`/`key_id`/`kid`, `checksum`/`digest`/`etag`/`fingerprint`/
  `thumbprint`, a combined 9-parameter URL, matrix `;lang=en`, fragment
  `#state=xyz`, empty values, valueless flags, `q%3Dparis`, `page%3D2`.
  26 ordinary non-allowlisted names (`author`, `monkey`, `keyboard`,
  `secretary`, `signal`, `title`, `name`, `id`, `file`, `download`,
  `topic`, `authenticator`, `tokenizer`, `hockey`, `turkey`, `cursor`,
  `next`, `currency`, `country`, `region`, `market`, `ticker`,
  `frequency`, `window`, `color`, `pages`) redact — the documented
  design cost of default-deny (opaque pagination cursors included),
  recorded, not a failure.
- **Numeric guard:** `page`/`year`/`per_page`/`limit`/`offset`/`month`/
  `day` with `FAKE_TOKEN_VALUE_123`, `page=2FAKE…`, `page=FAKE…2`,
  `year=2024FAKE…`, `page=2%3Dtoken%3D…` all redact; `page=%32`,
  `page=2.0`, `limit=10,000`, `month=01` preserved; `page=+2` and
  `offset=-5` redact (safe over-redaction).
- **Nested URLs:** under allowlisted names, direct, percent-encoded,
  uppercase-scheme, protocol-relative, leading-space, fragment-carried,
  encoded-ampersand, and matrix-carried nested URLs all redact the novel
  inner parameter; double nesting redacts surgically, triple nesting
  fails closed at the depth limit. Recursion applies default-deny, so
  nested direct parameters are safe.
- **Structural controls:** duplicate credential parameters, empty-name
  parameters (`?=…`, `?==…`), semicolon and `&amp;` separators, `&&`,
  encoded separators in values, userinfo masking
  (`https://user:FAKEPASS_123@…` → `https://redacted@…`), uppercase
  scheme, scheme-less / markdown-wrapped / quoted label URLs, two-URL
  labels, and the GPT R1 shape (`access_token` + `/home/sam/secret.csv`
  masked, `page=2` kept) all behave. Path-like values under allowlisted
  names (`q=reset/<fake>`, `q=/reset/<fake>`, `q=token/<fake>`) redact.
- **Invariants:** the allowlist has 57 normalized names; public names
  containing a credential substring are exactly the pinned exceptions
  {`codechallenge`, `countrycode`, `currencycode`, `languagecode`,
  `localecode`, `keyid`, `keyword`}; `_is_credential_parameter` is False
  for every allowlisted name; the numeric set is
  {`page`, `perpage`, `limit`, `offset`, `year`, `month`, `day`}. The
  builder's stated invariant holds.

### 3. Leak classes

Counts below combine the main suite (424 probes) and supplement
(47 probes); every leak was confirmed in exported report JSON.

**Class A — encoded-equals with a public base (22 leaked probes).**
`_encoded_assignment_redaction` returns "keep as written" whenever the
base before the encoded `=` is allowlisted, without submitting the value
part to the numeric, nested-URL, smuggled-assignment, or path-like
checks. Leaking shapes include `?q%3Dtoken%3D…`,
`?q%3Dlicense_grant%3D…`, `?page%3Dtoken%3D…`, `?year%3Dtoken%3D…`,
`?page%3D2%26token%3D…`, `?search%3Dlicense_grant%3D…`,
`?state%3Dtoken%3D…`, `?hash%3Dlicense_grant%3D…`,
`?dataset%3Dlicense_grant%3D…`, `?q%3Dtoken%3D…%26page%3D2`,
`?q%3Dhttps%3A%2F%2Fexample.test%2Fcb%3Ftoken%3D…`, double-encoded
`?q%253Dtoken%253D…`, matrix `;q%3Dtoken%3D…`, fragment
`#q%3Dtoken%3D…`, nested `?q=https://example.test/cb?q%3Dtoken%3D…` and
`?q=https://example.test/cb%23q%253Dtoken%253D…` (the nested path fast
path requires a literal `=` after one decode, so the double-encoded
fragment atom is never inspected), and the same shapes via label,
warnings, and failure echo. Controls `q%3Dparis` and `page%3D2` preserve
as intended. Mechanism: the encoded-delimiter branch is a second,
unchecked assignment path next to the literal-`=` path.

**Class B — smuggled assignments inside allowlisted values (63 leaked
probes).** `_sanitize_url_query_value` detects smuggled assignments by
credential-substring matching on the first name of each `&;?`-separated
piece (equals form) or first colon name (colon/JSON form), over two
decode views. Three evasions, all leaking under `q`, `search`,
`dataset`, `sort`, `lang`, `state`, `hash`, `keyword`, `ref`, `type`,
`view`, `mode`, `format`, `source`, and `category`, in query, matrix,
and fragment positions:

- **B1 substring-free inner names.** Inner names whose joined form
  contains no credential substring (verified per name:
  `license_grant`, `access_grant`, `voucher`, `enrollment`,
  `download_link`, `paseto`, `jwe`, `rtFa`, `AWSALB`, `envelope_grant`,
  `share_link`, `login_link`) leak in equals form
  (`?q=license_grant%3D…`, `?q=a%26license_grant%3D…`,
  `?q=1?license_grant=…`, `?q=a,license_grant=…`,
  `?q=license_grant%253D…`, `?q=license_grant%20%3D%20…`), colon form
  (`?q=license_grant:…`, `?search=access_grant:…`), and JSON form
  (`?q={"license_grant":"…"}`, array and percent-encoded variants).
  Substring controls redact (`?q=token%3D…`, `?q=license_key%3D…`,
  `?q=token:…`, `?q={"token":…}`, `?q=Bearer%20…`, u/p pair).
- **B2 first-partition prefix evasion.** `?q=x%3Dtoken%3D…`,
  `?q=xx%3Dtoken%3D…`, `?q=%3Dtoken%3D…`, `?q=xx:token:…`,
  `?q=x%3D1:token:…` leak the enumerated name `token` because only the
  first `=`/`:` name of each piece is tested. (`?q=x:token:…` redacts
  only incidentally, via the single-letter drive-prefix path-like rule.)
- **B3 JSON structure evasion.** `?q={"a":{"token":"…"}}`,
  `?q={"a":1,"token":"…"}`, `?q=[{"a":{"token":"…"}}]`,
  `?q={"a":{"b":{"token":"…"}}}` leak because only the first colon name
  of the piece is tested; a credential member that is not the first
  root member is never inspected.

**Class C — allowlist-name mutations (21 leaked probes).** Normalization
strips trailing digits per segment and segments on alphanumeric runs
only, so non-allowlisted spellings normalize onto allowlisted names and
preserve values verbatim: `q2`, `Q2`, `lang2`, `state2`, `hash2`,
`sort2`, `dataset2`, `date2`, `utm_source2`, `keyword2`,
`code_challenge2`, `ref2`, `kid2`, `client_id2`, `q_`, `_q`, `q%20`,
`q+` (each `=<fake>` exports verbatim; `q2=paris`, `page2=2` also
preserve). Controls redact: `pages`, `page2=<fake>` and
`per_page2`/`perpage2`/`year2=<fake>` (numeric guard), `state_2`,
`q_2`, `page_2` (joined forms `state2`/`q2`/`page2` are not
allowlisted). Mechanism verified directly: `_joined_parameter_name`
maps `q2`→`q`, `state2`→`state`, `q_`→`q`, `per_page2`→`perpage`, while
`state_2`→`state2` (not public).

**Class D — credential in name position (7 leaked probes).** The
parameter name itself carries the fake value; where a value part exists
it redacts but the key is copied verbatim:
`?FAKE_TOKEN_VALUE_123=2` → `FAKE_TOKEN_VALUE_123=[redacted-path]`;
bare flag `?FAKE_TOKEN_VALUE_123`; `?token%3DFAKE_TOKEN_VALUE_123=2`,
`?license_grant%3DFAKE_TOKEN_VALUE_123=2`, matrix
`;token%3DFAKE_TOKEN_VALUE_123=2`, `?q%3DFAKE_TOKEN_VALUE_123=2`;
fragment `#FAKE_TOKEN_VALUE_123`. Fragment `#/cb/<fake>` redacts via
the path-like rule. Astra splits this class: encoded credential
assignments in a key with a literal RHS (`token%3D…=2`) are blockers
(the sanitizer already recognizes that assignment when the literal RHS
is absent); opaque name/flag/fragment secrets are documentable
residuals of the path-segment kind.

### 4. Borderline classification

Classification follows Astra's judgment (§7), with re-confirmer notes:

- **Blocker (Astra (a)):** `?q=Bearer%2B<fake>` — a literal plus after
  one form decode but a bearer-space credential after the second; the
  bearer check runs only on the first decode view while assignment
  checks run on both. Classes A, B1, B2, B3 and Class D
  mixed-delimiter keys are blockers per §3.
- **Acceptable only if documented (Astra (b)):** Class C normalization
  widening (membership is tested after normalization; current
  limitations text does not say digit-suffixed and separator-discarded
  spellings count as allowlisted); Class D opaque name/flag/fragment
  secrets (current path-segment limitation does not cover name
  position; "valueless flags carry nothing" should read "have no
  separate value; their names are retained"); triple-encoded smuggled
  assignments (`?q=token%25253D…`, `?q=license_grant%25253D…` — beyond
  the two inspected decode views, undocumented bound);
  `?q=admin:<fake>@x.test` (authority-shaped prose inside a URL value,
  not covered by the "outside URLs" prose limitation); homoglyph
  smuggled name `?q=tοken%3D…` (accurately documented today);
  `/reset/<fake>` path segment (accurately documented).
- **Defensible keeps (Astra (c)):** `?q=p%3D<fake>` (p alone);
  `?q=xBearer%20<fake>` (not a bearer word); `?q=state%3D<fake>`, plain
  token text under allowlisted names (`?q=<fake>`, `?search=<fake>`,
  `?ref=<fake>`), and duplicate `?q=paris&q=<fake>` — the design
  expressly preserves values under allowlisted names, and
  `KNOWN_LIMITATIONS.md` accepts that a credential pasted under one
  survives. `?q%3D<fake>` (encoded plain q value) is the same design
  keep in encoded spelling.

### 5. Residual honesty

`docs/KNOWN_LIMITATIONS.md` after 04c lists three residual shapes:
credential-in-path segments, plain-text assignments outside URLs, and
homoglyph-spelled credential names smuggled inside an allowlisted value.
Behaviour matches for those three. It does not cover, and
`docs/DATA_CONTRACT.md` affirmatively contradicts, the Class A and B
leaks: the contract states smuggled-assignment checks (including colon
and JSON forms) take precedence over the allowlist, but encoded-equals
public-base atoms skip those checks entirely, substring-free inner
names are invisible to them, and prefixed or non-first JSON members
evade them. Class C widening, Class D name-position secrets, the
triple-encoding bound, and authority-shaped prose inside URL values are
also unstated. Residual honesty therefore **fails** for the smuggled-
assignment claim as written; the direct-parameter claim ("non-allowlisted
names redact at any value length, so short credential values under
unknown names are covered") is accurate.

### 6. Regression runs

- `.venv/bin/python -m pytest tests/integration/test_io.py -k "r04 or rr2_01" -q`
  → **1503 passed**, 373 deselected.
- `.venv/bin/python -m pytest -q` → **2606 passed**.

Both match the builder's expectations; no regression from FIX-R1-04c.

### 7. Astra judgment (WorkBuddy gpt-6.2-astra)

The `cba3267` diff (io.py + docs) and the full probe results were sent
to gpt-6.2-astra (`confirm04c_astra_prompt.txt` /
`confirm04c_astra_response.txt`; attempt 1 succeeded). Astra invented
six further unseen names (`pgt`, `wstoken`, `tempauth`, `wosid`,
`msExchEcpCanary`, `cf-turnstile-response`) and judged from the diff
that each redacts because the joined name is nonpublic and
`_sanitize_parameter_value` never consults the substring list — the
direct-parameter class is closed by construction for parsed values
whose normalized name is nonpublic (re-confirmer probe-verified 18/18,
§1). Astra's verdict: **NOT CLOSED** — "Encoded public-base
assignments, substring-free/prefixed/JSON inner assignments,
mixed-delimiter credential keys, and second-view bearer credentials
still escape the promised checks."

Classification summary: Class A (a) blocker — BasisMatch explicitly
recognizes encoded assignments, so retaining a public-base atom without
checking its RHS (numeric guard included) contradicts the contract.
B1 (a) — a recognizable assignment inside a URL value is neither an
opaque scalar under `q` nor free text outside a URL; substring matching
explains the miss without making it safe. B2 (a) — first-partition
testing lets an outer field hide an inner `token` assignment. B3 (a) —
a credential JSON member need not be first or root. Class C (b) —
wider admission, not an established credential convention; document
that membership is tested after normalization. Class D opaque (b) —
realistic (one-click links) but path-segment-class; document name
position. Class D encoded assignment in a key with literal RHS (a) —
decode-before-split exposes exactly the assignment the sanitizer
already recognizes without the literal RHS. Borderline: `Bearer%2B…`
(a) under the two-view policy; triple-encoded (b); homoglyph (b),
accurately documented; lone `p` (c); `admin:…@x.test` (b); `xBearer`
(c); inner `state=…`, plain public scalars, duplicate public `q` (c);
`/reset/<opaque>` (b), accurately documented.

Minimal closure per Astra: (1) one assignment-validation path for
literal and supported encoded delimiters — inspect key and RHS for
query/fragment/matrix atoms, submit recovered encoded base+RHS to the
same public-name/numeric/nested/path/smuggling checks, mask ambiguous
mixed-delimiter atoms instead of copying the key, and ensure the path
fast path cannot skip a supported encoded view; (2) make structured
content in public values default-deny too — inspect assignment
positions throughout each decoded view (not first partition only), mask
the enclosing value for a nonpublic inner name, reject JSON containers
wholesale or inspect every member recursively with fail-closed bounds,
run the bearer check on every view, and propagate nested-URL validator
results instead of relying on a substring precheck; (3) preserve
original spelling on clean results (decode for inspection, not
reserialization; distinguish terminal base64url `==` padding from an
assignment RHS) so the 66 preserved URLs stay byte-for-byte; (4)
correct the documentation for normalization aliases, name-position
secrets, and any retained decode-depth or authority-text residual —
documentation alone is not closure for A or B. The re-confirmer concurs.

### 8. Re-confirmer's conclusion

FIX-R1-04c achieves its design goal for direct parameters: default-deny
makes unseen credential parameter names safe by construction, proven
against 92 novel names, 42 mutations, and Astra's 6 further names
across query, matrix, fragment, nested-URL, and all report placements,
with public parameters preserved byte-for-byte and no suite regression.
The residual defect is that default-deny was applied to parameter
values but not to the two remaining name-enumeration surfaces: the
encoded-equals branch (Class A, no value inspection at all for public
bases) and the smuggled-assignment detector inside preserved values
(Class B, substring + first-partition), plus credential assignments
encoded into keys (Class D subset). Until those paths apply the same
default-deny discipline — any inner assignment with a nonpublic name,
at any position, masks the enclosing value; encoded assignments get
the literal-assignment checks; ambiguous keys are masked rather than
copied — exported reports can still carry live credentials from
ordinary URLs, contrary to the data contract's precedence claim.

**FIX-R1-04: NOT CLOSED**

---

## Final re-confirmation after FIX-R1-04d (commit `d7dcc5f`, merge `98ee2c4`)

Final adversarial re-confirmer report. The re-confirmer did not build
FIX-R1-04d and modified no code. Repo: P049-BasisMatch, main HEAD
`98ee2c4`. All probe credential values are fake (`FAKE_TOKEN_VALUE_123`,
`FAKEPASS_123`). Probes ran through `run_audit_data` with
`methodology_url` variants (plus label / source_name / warnings / INVALID
failure-echo placements), asserting on exported report JSON text.
Evidence: `~/workspace/p049-establishment/r1-fix-evidence/`
`confirm04d_novelty_grep.txt`, `confirm04d_probes.py` /
`confirm04d_probes.json` / `confirm04d_probes.txt` (256 probes),
`confirm04d_supplement.json` (53 probes), `confirm04d_astra_shapes.json`
(14 probes verifying Astra's invented shapes), `confirm04d_astra_call.py`
/ `confirm04d_astra_prompt.txt` / `confirm04d_astra_response.txt` /
`confirm04d_astra_call_log.txt`.

### Final re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

The builder's constructive-closure claim holds for the parameter
validation mechanism itself: inside a recognized HTTPS URL, every novel
shape in categories no prior round enumerated — Unicode normalization
tricks, control characters, backslash/pipe/comma separators, duplicate
mixed encodings, `?`/`#` pollution, length boundaries, nested URLs,
JSON/XML/YAML values, bearer variants, bracket/PHP/Rails/dot names —
redacts, all three 04c leak classes and the mixed-delimiter key case
stay closed, and 30 realistic public URLs preserve byte-for-byte (§2).
Once an intact `name=value` pair reaches the literal-pair validator, a
nonempty value under a non-public name cannot pass, and an allowlisted
value survives only as a plain public scalar. That part of 04d is
closed by construction.

The P2 stays open because genuine URL parameter structure still never
reaches that validator. URL recognition remains list-level where 04d
made validation mechanism-level: a token is treated as a URL only when
it contains `://` (and preserved only with an `https?://` prefix), and
a token without `/` or `\` is classified safe plain text unless it
matches an enumerated prefix list (single-letter drive, `file:`,
`mailto:`). Credential assignments in URL-shaped tokens outside that
recognition export verbatim, contrary to the data contract's
default-deny claim for "every parameter value in a query string,
fragment, or matrix position". The clearest, each confirmed verbatim in
exported report JSON and in label / source_name / warnings /
failure-echo placements:

- `magnet:?xt=urn:btih:ABC123&token=FAKE_TOKEN_VALUE_123` — a magnet
  URI's query parameters are never inspected.
- `example.test?token=FAKE_TOKEN_VALUE_123` and
  `example.test#token=FAKE_TOKEN_VALUE_123` — a scheme-less host with
  a query or fragment but no path slash is classified safe plain text,
  while the same host with a slash (`example.test/x?token=…`, the
  pinned `example.org/guide` case) fails closed.
- `?token=FAKE_TOKEN_VALUE_123`, `#token=FAKE_TOKEN_VALUE_123`,
  `x?token=FAKE_TOKEN_VALUE_123`, `report;ticket=FAKE_TOKEN_VALUE_123`
  (Astra's shape) — relative references carrying query, fragment, or
  matrix parameter structure export verbatim.
- `https://example.test/x?tok<TAB>en=FAKE_TOKEN_VALUE_123` and
  `https://example.test/x?token=<LF>FAKE_TOKEN_VALUE_123` — literal
  tab/newline inside a URL split the token at whitespace tokenization
  before URL recognition; WHATWG URL parsing strips ASCII tab/newline,
  so browsers resolve these to `token=FAKE…`. Literal space and NBSP
  variants (`token= FAKE…`, `token =FAKE…`, `token=<NBSP>FAKE…`) leak
  the same way, while their percent-encoded counterparts all redact.

WorkBuddy gpt-6.2-astra, given the `d7dcc5f` diff and the full probe
results, reached the same verdict independently and found two further
shapes the re-confirmer verified (§4): slashless matrix/relative
references, and an encoded-peer non-equivalence inside recognized
HTTPS URLs (`q%3Dtag%2526ref%253D…` preserves where the literal
spelling `q=tag%26ref%3D…` redacts). A user pasting a real URL under
any of these shapes would still publish the credential in the exported
report, so the P2 stays open.

### 1. Novelty discipline

Each probe shape family was searched case-insensitively across repo
`tests/`, `evidence/`, and `r1-fix-evidence/` (`confirm04*`,
`fix04*`) before probing (`confirm04d_novelty_grep.txt`; hits naming
the grep file itself are self-hits of the recording, not prior
corpora). Zero prior hits for: `javascript:`, `vbscript:`, `magnet:`,
`sms:`, `tel:`, `blob:`, `view-source`, scheme-less host `?`/`#`
forms, `%c0%bd`, `%c0%af`, `%u003d`, `%uff1d`, `token%5B%5D`,
`user%5Btoken%5D`, `a.token=`, `Bearer%C2%A0`, `Bearer%E2%80%83`,
`page%20=2`, `%20page=2`, `data:,token`, `http:example`,
`q=a|token`, `token%00=`, `Bearer%00`, `Bearer%1F`, and the
name-position threshold probes. Shapes with prior hits were used only
as controls and are marked as such: `PAGE=2` (builder tests),
`token.value=` (04 corpus name family), `token:` inside values (04c
colon smuggling — the path-segment colon position is new),
`code_challenge=…==` (04c preservation; 04d documents the tradeoff),
and the §2 K-section 04c regression controls.

### 2. What held (256-probe main suite + 53-probe supplement)

| Section | Probes | Leaked | Notes |
|---|---|---|---|
| U Unicode/encoding | 20 | 0 | fullwidth `＝`/`：`/`＆` literal + UTF-8-encoded, overlong `%c0%bd`/`%c0%af`, `%u003d`/`%uff1d`, ZWSP, BOM, Kelvin `KID`, combining accent, Cyrillic homoglyph smuggled name |
| C control characters | 17 | 5 | all encoded forms (`%00 %09 %0a %0d %0b %0c %1f %7f`, literal NUL) redact; 5 literal-whitespace shapes leak (Class 2) |
| S separators/pollution | 30 | 0 | backslash, pipe, comma (literal+encoded, query/fragment/matrix), encoded `;`/`?`/`#`, duplicate mixed encodings, second-`?` and `?`/`#` boundary pollution, `&amp;`, `&&`, 4-round encodings fail closed |
| R URL recognition | 34 | 23 | Class 1; controls with `/` or enumerated schemes (`//host/x?…`, `blob:`, `view-source:`, `mailto:`, `ftp://`, scheme-less with slash) redact |
| A allowlist admission | 18 | 0 | `PAGE`/`Page`/`%70age`/`PER_PAGE`/`per%5Fpage`/`clientId` preserved (lowercased-exact admission is intended and documented); `page%20`, `%20page`, `page+`, `page%09`, `per-page`, `utm-source`, `page%2e` redact; numeric guard holds (`page=2e5` redacts) |
| L length boundaries | 12 | 0 | 64-char values and 64-hex `hash` preserved, 65-char values redact, unpadded `code_challenge` preserved, padded `==` redacts (documented), encoded `%41`×64 keeps spelling, ×65 redacts |
| N nested URLs | 10 | 0 | direct, 1/2/3-level encoded, scheme-less, protocol-relative, fragment-carried, nested-fragment, magnet/javascript-scheme nested values redact whole |
| J structured values | 20 | 0 | JSON arrays/objects (non-first member, single-quoted, unquoted), XML literal+encoded, YAML colon-space, encoded spaces around `=`, `token[]=`, `a[token]=`, `user[token]=`, `a.token=`, `token.value=` |
| B bearer variants | 17 | 0 | `%20`, `%09`, `+`, upper-case, double-encoded, `%2B` at 1–3 rounds, `%00/%0A/%0D/%1F`, NBSP, em-space, 4-round space, prefixed/double-space |
| P preservation | 30 | 0 | byte-for-byte: `page=2`, `per_page=50`, `q=paris`, `lang=en`, `sort=desc`, `dataset=returns-2024`, `utm_source=newsletter`, `year=2024`, `hash=<64-hex>`, unpadded `code_challenge`, `state=xyz`, `client_id=<uuid>`, combined URL, matrix `;lang=en`, fragment `#state=xyz`, `q%3Dparis`, `page%3D2`, `page=%32`, locale codes, `key_id`/`kid`, digests, dates, empty value, valueless flag |
| K 04c controls | 15 | 0 | Classes A, B1, B2, B3, C, D mixed-delimiter and opaque pair, bearer second view, triple-encoded, matrix and nested forms all redact |
| X placements | 18 | 12 | control shapes redact in methodology_url + label + source_name, warnings, failure echo (6/6); Class 1/2 shapes leak identically in every placement (12/12) |

The 53-probe supplement (trailing-dot/port/IPv6/encoded hosts,
`to+ken=`, fragment bearer, encoded-peer controls, duplicate public
parameters, tilde names/values, `page=-1`, `year=2024-01-01`,
assignment smuggling under `search`/`state`/`hash`/`client_id`/
`code_challenge`, bare `=`/`:`/brace value prefixes) also leaked
nothing. The charset gate is doing the work: any separator, structure,
or non-ASCII content in an allowlisted value fails
`^[A-Za-z0-9._-]{1,64}$` or a decode-level separator check, so
colon/JSON/XML/YAML forms need no parser to be safe.

### 3. Leak classes

**Class 1 — URL-recognition gap (23 R-section leaks + 2 Astra
shapes).** `_sanitize_url_token` returns `None` for any token without
`://`; `_preserve_web_url` additionally requires `https?://`.
`_is_safe_non_url_token` then deems a token with no `/` or `\` safe
unless it matches a braced-path suffix, an encoded path separator, or
`_NON_PLAIN_PREFIX` (`(?:[A-Za-z]|file|mailto):` — drive letter,
`file:`, `mailto:` only). A URL-shaped token with neither `://` nor
`/` is therefore copied verbatim and never reaches the 04d parameter
validation. Subclass 1a carries genuine query/fragment/matrix
parameter structure: `magnet:?xt=urn:btih:ABC123&token=…` (and with
`dn=`), `example.test?token=…`, `www.example.test?token=…`,
`example.test#token=…`, `http:example.test?token=…`,
`sms:+15550100?&body=token=…`, `?token=…`, `#token=…`, `x?token=…`,
plus Astra's `report;ticket=…` (slashless matrix) and
`?preview&ticket%3D…` (relative query whose first atom is a flag) —
both re-probe-verified leaking. Subclass 1b carries an assignment in
a non-HTTP scheme's opaque part, in the `methodology_url` field:
`javascript:token=…`, `javascript:alert(token=…)`, case variants
`JAVASCRIPT:`/`JaVaScRiPt:`, `data:,token=…` (the
`data:text/plain,token=…` spelling redacts only because it contains
`/`), `vbscript:token=…`, `tel:token=…`, `urn:example:token=…`,
`ab:token=…`, and the same shapes inside label prose. The classifier's
own comment states the intent — "Scheme-less hosts (example.org/guide),
ftp:// and mailto: redact" — and the pinned tests redact
`example.org/guide` and `mailto:a@b`; the gap is that recognition is
an enumerated scheme/prefix list plus a slash heuristic, so the next
unenumerated spelling gets a permissive default. That is the rounds
1–2 failure mode (name enumeration) relocated to scope selection.
`java%09script:token=…` also leaks but is not a syntactically valid
scheme (an escaped tab is not the browser's literal-tab rule); it is
recorded as malformed input a URL field should reject, not as a
distinct blocker.

**Class 2 — whitespace tokenization split (5 C-section leaks).**
`_redact_local_paths` splits report text on `\s+` before URL
recognition, so a literal whitespace character inside a URL ends the
URL token and the continuation is classified as safe plain text:
`?tok<TAB>en=…`, `?token=<LF>…`, `?token= …`, `?token =…`,
`?token=<NBSP>…` all export the fake value in the methodology_url
field and in every placement. ASCII tab/newline are stripped by
WHATWG URL preprocessing, so the first two are working credential
URLs in a browser; space/NBSP percent-encode to the `%20`/`%C2%A0`
forms the sanitizer masks when encoded. Encoded counterparts
(`token%09=`, `token%20=`, `token=%20`, `%0a`, `%0d`, `%0b`, `%0c`)
all redact — the mechanism inconsistency is the finding.

**Class 3 — encoded-peer non-equivalence (Astra-found,
re-probe-verified).** Inside a recognized HTTPS URL,
`?q=tag%26ref%3DFAKE…` redacts (the `q` value introduces `&ref=…`
and fails the gate), but the same atom percent-encoded once more,
`?q%3Dtag%2526ref%253DFAKE…`, is preserved verbatim: the
encoded-assignment branch decodes past the view containing the `q`
pair, splits the fully decoded text on `[&;]`, validates `q=tag` and
`ref=FAKE…` as two public peers, and returns the original atom. A
non-public peer (`ticket`) still redacts, so default-deny survives;
what breaks is the one-validation-path claim — at the first recovered
`=`, the RHS is structured, and subsequently decoded `&` is promoted
to a peer boundary with an inner-allowlist passthrough the contract
says does not exist. The same branch restarts the decode budget:
`_value_is_clean_public` runs a fresh three rounds on the recovered
RHS, so an encoded atom whose scalar needs 4–6 total decode rounds
preserves (verified: total rounds 4/5/6 preserve, 7 redacts; the
literal `q=` spelling redacts at 4), contradicting the contract's
"anything still containing `%` after three rounds … masks". The
exported spelling in the budget case is heavily encoded (the fake
value is not plaintext), so this is a mechanism/documentation defect
rather than an independent plaintext leak; the peer case does export
`ref%253DFAKE…` in plaintext-encoded form.

**Borderline (recorded, not verdict drivers).**
`https://user%3AFAKEPASS_123%40example.test/?page=2` exports the fake
password in the host string: with no literal `@`, authority masking
never triggers. Astra classifies this (c) as a userinfo finding —
decoding the host yields forbidden host characters, i.e. an invalid
authority, not a working credential URL; rejecting invalid
authorities is hardening. `data:;base64,dG9rZW49FAKE…` (base64
`token=` prefix with plaintext tail) is (c) as an assignment finding;
rejecting unsupported `data:` URLs in URL fields covers it without a
payload scanner. `https://example.test/x%3Bticket%3AFAKE…` exports
verbatim while the literal-matrix spelling `/x;ticket%3A…` masks:
path splitting runs on the raw spelling and the segment carries no
recovered `=`, so it is never atom-validated — (b) if matrix
positions are defined by literal delimiters (an escaped semicolon is
path data in URI syntax), but the contract's "matrix text is decoded
… every match runs on the decoded views" wording overpromises.
A 16–31-char lowercase pair name with a digit and `~` (e.g.
`abcde~fghij1klmno~pq=2`) is retained as a name with its value
redacted: `~` passes `_NAME_SHAPE` but is not one of the `_-.`
separators `_is_opaque_name` counts — (b), the docs should name the
separators.

### 4. Astra judgment (WorkBuddy gpt-6.2-astra)

The `d7dcc5f` diff (io.py + docs) and the full probe results were
sent to gpt-6.2-astra (`confirm04d_astra_prompt.txt` /
`confirm04d_astra_response.txt`; attempt 1 succeeded). Astra's
verdict: **NOT CLOSED** — "Slashless and relative parameter
references, unsupported assignment-bearing URI fields,
whitespace-split URL continuations, and mixed-depth encoded
assignments can export the sentinel unchanged."

Astra's own unseen shapes, all re-probe-verified by the re-confirmer
(`confirm04d_astra_shapes.json`): `report;ticket=…` leaks (a);
`?preview&ticket%3D…` leaks (a); the encoded-peer pair
`q=tag%26ref%3DV` (redacts) vs whole-atom-encoded
`q%3Dtag%2526ref%253DV` (preserves) (a) under the no-inner-assignment
contract; the fresh-budget encoded RHS (b); escaped-semicolon colon
path segment (b); `~`-separator pair name (b). Astra's mechanism
conclusion: "the literal value gate is closed by construction for the
scoped assignment shapes; the complete HTTPS parameter mechanism is
not" — the encoded branch applies the gate to clean substrings
instead of the structured RHS it was meant to judge.

Classification summary: Subclass 1a (a) — parameter structure exists
independent of `https://`; treating it as prose contradicts the
default-deny contract and neither doc discloses it. Subclass 1b (a)
at the URL-field boundary — a scheme-bearing URI supplied as
`methodology_url` is not a plain-text assignment in a free-text
field; in prose, an assignment outside any identified URL span can
remain (b) under the free-text residual, but that exception should
not reclassify an identified URI. Class 2 (a) for a supplied URL —
whitespace tokenization releases the continuation before the
sanitizer decides what the parameter contains; `\s+` cannot prove a
genuine end-of-link. Encoded userinfo and the base64 data tail (c).
Path segments and public scalars (b), substantially covered, with
the colon path example to add and "paths are preserved" to narrow
(some equals-shaped path segments are inspected). Sub-threshold
names (b), inaccurately summarized in `KNOWN_LIMITATIONS.md` (the
12–15-char pair-name retention vs bare-name masking at 12 should be
stated directly; a pair does have a separate, independently
validated value).

Minimal closure per Astra: (1) make recognition structural and
field-aware — validate a URL-valued field as one reference before
any prose tokenizer, sanitize or mask relative references, mask
malformed/unsupported URI fields whole, and in text recognize
generic scheme syntax and query/fragment/matrix positions (including
empty-base and slashless references) before admitting a token as
plain, without masking pinned prose keeps (`see data:b`,
`time 10:30`, `ratio 1/2`) on a colon or slash alone; (2) establish
the URL span before whitespace splitting — inspect a
tab/LF/CR-stripped view, treat internal spaces/non-ASCII whitespace
as possible URL data, mask ambiguous spans rather than masking the
prefix and releasing the suffix; (3) keep assignment boundaries and
the decode budget stable — split literal top-level delimiters first,
stop recovering an encoded atom's envelope at the first view exposing
the assignment, validate that RHS as one value with the remaining
budget, never promote decoded `&`/`;` inside it to peer boundaries,
enforce the residual-`%` rule at the shared boundary (single clean
`q%3Dparis`/`page%3D2`/`page=%32` still pass); (4) return original
slices on clean decisions and pin the 30 byte-for-byte positives
alongside paired relative/absolute, whole-field/split, and
literal/whole-atom-encoded tests; correct the path, name-threshold,
opaque-URI, and free-text scope descriptions. The re-confirmer
concurs.

### 5. Residual honesty

Behaviour matches the documented residuals where they apply:
`/reset/FAKE…` exports verbatim (path segment); `q=FAKE…`,
`search=FAKE…`, `hash=FAKE…`, `q%3DFAKE…` export verbatim (plain
scalar under allowlisted names, encoded spelling included);
`code_challenge=…==` redacts and the contract states the padding
tradeoff accurately; name-position thresholds behave as the contract
describes (pair names mask at ≥16 with digit + mixed case or
`_-.` separator, ≥32 with digit; bare flags/fragments mask at ≥12
with upper+lower+digit — verified at 11/12/15/16 chars). Residual
honesty **fails** for the two leak classes: neither
`KNOWN_LIMITATIONS.md` nor `DATA_CONTRACT.md` mentions
URL-recognition scope (non-HTTP schemes, scheme-less or relative
references) or whitespace-split continuations, while the contract
affirmatively claims default-deny for every parameter value in a
query string, fragment, or matrix position and mechanism-level
matching on decoded views. Smaller inaccuracies: the
residual-`%`-after-three-rounds statement is false for the
encoded-assignment branch (Class 3 budget restart); the
limitations summary of sub-threshold name-position text does not
state the 12–15-char pair-name retention plainly; `~` is not a
counted opaque separator although the docs say "a separator"
generically; colon assignments in path segments (`/x/token:FAKE…`,
`/x/token%3AFAKE…` export verbatim) fall under the path-segment
residual in substance but the residual text gives only the
`/reset/<token>` example and does not note that equals-shaped path
segments are inspected while colon-shaped ones are not.

### 6. Regression runs

- `.venv/bin/python -m pytest tests/integration/test_io.py -k "r04 or rr2_01" -q`
  → **1527 passed**, 373 deselected.
- `.venv/bin/python -m pytest -q` → **2630 passed**.

Both match the builder's expectations; no regression from FIX-R1-04d.

### 7. Re-confirmer's conclusion

FIX-R1-04d delivers its central mechanism: bounded decoding, one
assignment-validation path, exact allowlist admission, and the strict
charset gate close every 04c leak class and every novel
in-URL shape this round invented — Unicode tricks, exotic separators,
pollution, nesting, structured values, and bearer variants all fail
closed, with public parameters preserved byte-for-byte and no suite
regression. The residual defect is scope selection, the same failure
mode as rounds 1–2 one level up: URL recognition is still an
enumerated list (`https?://` preservation, `://` detection, a
drive/`file:`/`mailto:` prefix list, a slash heuristic), and
whitespace tokenization runs before recognition, so parameter
structure in magnet/scheme-less/relative references and
whitespace-split URL continuations never reaches the validator the
contract promises will mask it. The encoded-assignment branch also
re-splits decoded peers and restarts the decode budget, so two
spellings of the same fully decoded content get opposite outcomes.
Until recognition is structural (generic scheme syntax and
query/fragment/matrix positions recognized before a token is admitted
as plain text, URL spans established before whitespace splitting, and
encoded atoms validated at the first exposing view under one shared
decode budget), exported reports can still carry live credentials
from ordinary URLs.

**FIX-R1-04: NOT CLOSED**

---

## Final re-confirmation after FIX-R1-04e (commit `5f46b3c`, merge `93c9d04`)

Final adversarial re-confirmer report. The re-confirmer did not build
FIX-R1-04e and modified no code. Repo: P049-BasisMatch, main HEAD
`93c9d04`. All probe credential values are fake
(`FAKE_TOKEN_VALUE_123`, `FAKEPASS_123`). Probes ran through
`run_audit_data` with `methodology_url` / `label` / `source_name`
placements, plus warnings (`build_report`) and INVALID failure-echo
placements, asserting on exported report JSON text. Evidence:
`~/workspace/p049-establishment/r1-fix-evidence/confirm04e_novelty_grep.txt`,
`confirm04e_probes.py` / `confirm04e_probes.json` /
`confirm04e_probes.txt` (302 probes), `confirm04e_supplement.py` /
`confirm04e_supplement.json` (54 probes),
`confirm04e_astra_verify.py` / `confirm04e_astra_shapes.json`
(33 probes), `confirm04e_astra_prompt.txt` /
`confirm04e_astra_response.txt` / `confirm04e_astra_call_log.txt`.

### Final verdict

**FIX-R1-04: NOT CLOSED**

The recognition layer of FIX-R1-04e delivers its claim: every novel
scheme, scheme-less, relative, whitespace, separator, and ordering
shape this round invented (148 recognition/whitespace probes, §2)
masks, the shared decode budget fails closed inside URL parameters,
preservation is byte-for-byte perfect (20/20), and the documented
residuals behave exactly as written. The 04d leak classes are closed.

The P2 stays open because the second layer — the export backstop,
the component meant to catch credential assignments the recognizer
misses — has systematic spelling gaps in ordinary assignment forms.
Each shape below exports the fake value verbatim in report JSON, in
label / source_name / warnings placements:

- `X-Api-Key: FAKE_TOKEN_VALUE_123` and `access-token=FAKE_TOKEN_VALUE_123`
  in a label — every hyphenated credential name leaks in prose
  (Class H, §3).
- `https://example.test/x?q=token: FAKE_TOKEN_VALUE_123` and
  `?q={"token": "FAKE_TOKEN_VALUE_123"}` in `methodology_url` —
  a literal space after a colon inside a URL value splits the span
  and the value half exports as bare prose (Class J, §3).
- `{'token': 'FAKE_TOKEN_VALUE_123'}` in a label — single-quoted
  mapping members (Python dict repr) leak (Class Q, §3).
- `user[token]=FAKE_TOKEN_VALUE_123` in a label — bracket-notation
  form assignments leak in prose (Class K, §3).
- `token%2525253DFAKE_TOKEN_VALUE_123` in a label — assignments
  encoded beyond the 3-round budget export with the value in
  plaintext; the backstop has no residual-encoding fail-closed
  (Class E, §3).

WorkBuddy gpt-6.2-astra, given the `5f46b3c` diff and the full probe
results, reached the same verdict independently: "FIX-R1-04 is NOT
CLOSED… 04e fails even that narrower assignment guarantee today,"
classifying Classes H, J, Q, K, U, A, E, T all as (a) blockers
(§5). A user pasting a real `X-Api-Key` header, a Python dict repr,
a form body, or a JSON-carrying URL into a label, source name, or
warning would still publish the credential in the exported report,
so the P2 stays open.

### 1. Novelty discipline

Each probe shape family was searched case-insensitively as a fixed
string across repo `tests/`, `evidence/`, and `r1-fix-evidence/`
(`confirm04*`, `fix04*`) before probing
(`confirm04e_novelty_grep.txt`). Zero prior hits for: `web+foo`,
`coap`, `ws://`, `wss://`, `intent://`, `market://`, `bitcoin:`,
`ethereum:`, `chrome://`, `about:`, `geo:`, `Authorization: Basic`,
`token=>`, `token->`, `token:=`, `token|`, `token~`, `token@`,
`///example`, `ht%74ps`, `example.test:8080`, `x.y.z#`, `Set-Cookie`,
`export TOKEN`, `api.token=`, `Method: geometric`, `token:/`. Shapes
with prior hits were used only as controls: `Authorization: Bearer`
(04 corpus plain-text shape, re-probed against the new backstop),
bracket names `token[]=` / `user[token]=` (04/04d probed them as URL
parameter names/values; the prose placement against the backstop is
new), `file:///` (local-path tests; the query-carrying form is new),
`[::1]` / `HTTP://` (builder tests; scheme-less and uppercase-scheme
credential forms are new), 4-round encoded `=` (04d probed it inside
URL values; the prose backstop placement is new), `score = 3`
(builder preservation pin).

### 2. What held (302-probe main suite + 54-probe supplement)

| Section | Probes | Leaked | Notes |
|---|---|---|---|
| R recognition | 100 | 0 | `web+foo:`, `coap://`, `ws://`, `wss://`, `file:///`+query, `blob:`, `about:`, `chrome://`, `view-source:`, `intent://` extras, `market://`, `geo:`, `bitcoin:`, `ethereum:`, digit/dot/plus schemes, `//`/`///`/backslash hosts, `host:8080`, `[::1]`, `127.0.0.1`, `localhost`, `a.b?`, `x.y.z#`, `HTTP://`, `JaVaScRiPt:`, `ht%74ps://`, encoded scheme+slashes, `https:/`, `https:`, `:token=`, `a:token=`, encoded-userinfo variants, `@` in values, `#`/`?` orderings, multiple `?`, `;`/matrix in fragment — all mask in `methodology_url` and `label` |
| W whitespace | 48 | 0 | VT/FF/CR/CRLF in names and values, double spaces, NBSP/narrow-NBSP/ideographic-space after `=` and inside names, ZWSP in name/value, BOM prefix/in-name/before-value, LF/NBSP value splits — all mask |
| S URL separators | 31 | 4 | `:=`, `=>`, `->`, `\|`, `~`, `@` in query, fullwidth `＆；？＝`, fraction slash, backslash-escaped `=`, bracket names in query, matrix positions, duplicates, encoded JSON in values, 4-round URL atoms fail closed, 500-char names / 5000-char values mask; the 4 leaks are Class J (JSON with literal spaces) |
| B backstop core | 78 | 12 | Masked: quoted prose assignments, punctuation-prefixed assignments, multiword names, ZWSP/ZWNJ/BOM-split names, warning-shaped text, 2–3-round encoded `=`, `Bearer:`/`bearer=`/Bearer JWT, `Authorization: Bearer` (whole-field mask), double-quoted JSON, YAML, dot names, line-2/3 assignments, Cookie/Set-Cookie, `export TOKEN=`, INI, form bodies, LF/NBSP value splits, marker-prefixed values, `dict(token='…')`; leaks in §3 |
| P preservation | 20 | 0 | Byte-for-byte: allowlisted URLs (`page=2&lang=en`, `q=paris`, `dataset=returns-2024`, 64-hex `hash`, combined URL, unpadded `code_challenge`, `#section`), `score = 3`, `time 10:30`, `see data:b`, `base/local`, `Method: geometric linking`, label with docs URL, `bearer of the fund`, `ratio 1/2`, session/token-economy prose |
| D residuals | 10 | — | Behave exactly as documented (§4) |
| X placements | 15 | 6 | Bracket, 4-round-encoded, and unterminated-quote leaks replicate in `source_name` and warnings; the failure echo masks all five sampled shapes (URL-field validation path) |

The supplement (54 probes) isolated the mechanisms behind the
main-suite leaks: hyphenated prose names leak 10/10 (Class H),
space-split structured URL values leak 5/12 with the encoded
controls masking (Class J), single-quote mappings leak 3/6
(Class Q), bracket prose leaks 3/4 (Class K), unterminated quotes
leak 3/4 (Class U), angle/arrow values leak 3/5 (Class A),
beyond-budget encodings leak 4/5 (Class E), wrapped bearer values
leak 4/4 (Class T). Astra's own additional findings were
probe-verified (§5): protocol-relative authority shapes mask whole
(not reproduced), overlapping-mask candidates mask (not reproduced),
`x%token=` and `token$=` leak (confirmed), JSON unicode-escaped keys
mask whole (not reproduced), XML attributes mask.

### 3. Leak classes

Counts combine the main suite and supplement; every leak was
confirmed in exported report JSON. Mechanism notes were verified by
direct `_backstop_scan` / `_export_backstop` calls.

**Class H — hyphenated credential names in prose (10 supplement
leaks + main-suite `access-token =…`).** `_BACKSTOP_NAME`'s
continuation class is `[A-Za-z0-9._~-\u200b\u200c\u200d\ufeff]`: the
`-` between `~` and `\u200b` forms a character range, so the hyphen
itself is not in the class. A hyphenated name never matches
`_BACKSTOP_ASSIGN` — the first segment stops at `-`, and later
segments are blocked by the `(?<![A-Za-z0-9._~%-])` lookbehind.
Leaking verbatim in label / source_name / warnings:
`access-token=…`, `api-key=…`, `X-Api-Key: …`, `refresh-token=…`,
`client-secret: …`, `x-api-key=…`, `my-token=…`,
`access-token =…`, `see access-token=… end`. Controls:
`api_key=` / `access_token=` mask (underscore is in the class),
`{"access-token": "…"}` masks (the JSON scan checks the whole key),
and URL `?access-token=` masks (recognizer). `X-Api-Key:` is the
canonical API-key header spelling; this class alone keeps the P2
open.

**Class J — space-split structured assignments inside URL values
(4 main + 5 supplement leaks).** URL spans merge across whitespace
only when the left token ends with `=` or a credential fragment, or
the right token starts with `=` or a parameter delimiter; a colon
boundary does not merge. `?q=token: FAKE…` therefore validates the
first span `q=token:` (value fails the gate, `q=[redacted-path]`)
and releases `FAKE…` as bare prose; the backstop then sees no
assignment (the name was consumed into the masked span). Leaking:
`q=token: …`, `q={"token": "…"}`, `q={"license_grant": "…"}`,
`q={'token': '…'}` in `methodology_url` and `label`. Controls:
no-space `q={"token":"…"}` masks whole; percent-encoded
`q=%7B%22token%22%3A%20%22…%22%7D` and `q=token%3A%20…` mask;
`q=Bearer …` masks (the backstop bearer scan rescues it);
`q={ "token" : "…" }` masks only because the JSON scan still sees
`"token":` in the surviving span. Literal space after a colon is
the canonical JSON/YAML spelling, and the encoded spelling masks —
the same mechanism inconsistency as 04d Class 2, one level in.

**Class Q — single-quoted mapping members (main `{'token': '…'}`
+ 3 supplement leaks).** `_BACKSTOP_JSON` requires double-quoted
keys, and `_BACKSTOP_ASSIGN` requires the delimiter immediately
after the name, but a quoted key has a closing quote between name
and colon. Leaking: `{'token': '…'}` (Python dict repr),
`{"token": '…'}`, `{'token': "…"}`, `'token': '…'`. Controls:
`{"token": "…"}` masks, `{token: '…'}` masks,
`dict(token='…')` masks.

**Class K — bracket-notation assignments in prose (3 main + 3
supplement leaks).** `_BACKSTOP_NAME` excludes `[` and `]`, so
`token[0]=…`, `user[token]=…`, `a[token]=…`, `token[0] = …` leak
in label / source_name / warnings. Controls: the same shapes in a
URL query mask the whole pair, and the failure-echo placement
(URL-field validation) masks them.

**Class U — unterminated quoted values (2 main + 3 supplement
leaks).** The quoted-value branch of `_backstop_scan` does
`continue` when no closing quote exists, treating a truncated
assignment as no assignment. Leaking: `token="…`, `token='…`,
`token="… more text`, `{"token": "…}` (truncated JSON). Control:
closed `token="…"` masks.

**Class A — angle-bracket and arrow values (2 main + 3 supplement
leaks).** `_BACKSTOP_VALUE_EQ` excludes `<` and `>`, so
`token=<…>` and `token=>…` produce no value match and leak;
`token=> "…"` leaks; `"token" => "…"` exports
`[redacted-path] "…"` (name side masked, value published).
Controls: spaced `token => …` masks the whole field via the dirty
check; URL `?token=<…>` masks.

**Class E — beyond-budget encodings in prose (2 main + 4
supplement leaks).** URL parameter validation fails closed on
residual `%` after the shared 3-round budget, but
`_backstop_dirty` only scans decode views 1–3 for assignments and
never treats residual encoding as dirty. Leaking with the value in
plaintext: `token%2525253D…` (4-round `=`), `token%252525253D…`
(5-round), `%25252574oken=…` (4-round name letter, literal `=…`
visible), `tok%25252565n=…`. Controls: 2–3-round forms mask;
`%2574oken=…` masks; 4-round forms inside URL values mask.

**Class T — wrapped bearer values (1 main + 4 supplement leaks).**
`_BACKSTOP_BEARER` requires the value charset immediately after
`bearer\s+`. Leaking: `Bearer "…"`, `Bearer '…'`,
`Bearer "eyJ…JWT…"`, `Bearer (…)`, and
`Authorization: Bearer "…"` (exports
`Authorization: [redacted-path] "…"`). Controls: unquoted
`Bearer …` / Bearer JWT mask; `Authorization: Bearer …` masks the
whole field.

**Borderline (recorded; classification per Astra, §5).**
`["token", "…"]` JSON pair array leaks (B: position alone is not
assignment syntax). `token->…`, `token|…`, `token~…`, `token@…`
prose leak (C: no `=`/`:` introducer). `token＝…` fullwidth-equals
prose leaks while the URL form masks (B: ASCII-syntax scope, if
stated). `x%token=…` and `token$=…` leak (A per Astra: literal `=`
with a credential-bearing left-hand side). `Bearer FAKE$TOKEN…`
exports the `VALUE_123` fragment (A: prefix match treated as value
end). `Bearer abcdefghijklmnopqrst` (20 lowercase letters) survives
verbatim (B: explicit opacity heuristic; A in an authorization
field). `{"tok\u0065n": "…"}` masks whole (Astra's A concern not
reproduced). `<token>…</token>` and nested XML in a label mask
whole (assignment-free markup does not leak; XML attributes mask).
Cross-field splits (`methodology_url` ending `?token=` with label
carrying the value alone; `?tok` + label `en=…`) export the value
in the label field, but neither field alone contains a credential
assignment (C under the per-field contract; the label halves are
the documented prose/substring-free residuals).

### 4. Residual honesty

Behaviour matches the documented residuals where they apply:
`/reset/FAKE…` and `/token/FAKE…` export verbatim (path segment);
`q=FAKE…`, `search=FAKE…`, `q=FAKE…&page=2` export verbatim
(allowlisted plain scalars); sub-threshold name-position text
behaves as the contract describes (`?Abc123=2` retains the name
with the value redacted; bare flag `?Ab1Cd2` retained);
`license_grant=FAKE…` in prose exports verbatim (documented
substring-free prose residual, while the same name in a URL query
masks); `my token is FAKE…` and Greek-omicron `tοken=FAKE…` export
verbatim (documented prose/homoglyph residuals). Residual honesty
**fails** for the §3 leak classes: neither `KNOWN_LIMITATIONS.md`
nor `DATA_CONTRACT.md` discloses hyphenated-name, single-quote
mapping, bracket-notation, unterminated-quote, angle/arrow-value,
or wrapped-bearer limits, while the contract states the backstop
masks credential assignments (`name=value`, `name:value`, JSON
members, opaque bearer values) in the sanitized output; Class E
contradicts "deeper encodings fail closed rather than surviving"
for prose text; Class J contradicts "a merged span… mask[s] exactly
like their joined spelling" for colon boundaries. The limitations
text's prose scope sentence ("prose without assignment structure…
survive") does not cover assignments whose structure is present but
spelled with hyphens, single quotes, or brackets.

### 5. Astra judgment (WorkBuddy gpt-6.2-astra)

The `5f46b3c` diff (io.py + docs) and the full probe results were
sent to gpt-6.2-astra (`confirm04e_astra_prompt.txt` /
`confirm04e_astra_response.txt`; attempt 1 succeeded). Astra's
verdict: **NOT CLOSED** — "The reported `X-Api-Key: <value>` leak
alone defeats the stated claim… 04e fails even that narrower
assignment guarantee today."

Classification summary: Classes H, J, Q, K, U, A, E, T are all
(a) blockers. `X-Api-Key:` is a blocker (canonical header);
literal-space `q=token: …` in `methodology_url` is a blocker
(invalid URL input may be rejected whole, not reinterpreted as a
URL prefix plus publishable prose); Python-dict single-quote
mappings are blockers (recognizable assignment in diagnostic text);
bracket form fields are blockers in prose; beyond-budget encodings
are blockers under the stated fail-closed guarantee; wrapped
bearer values are blockers (the header already establishes
sensitivity). Borderline: JSON pair array (b) (a) only under a
pair schema; `->`/`|`/`~`/`@` prose separators (c); fullwidth
equals (b) as sole separator; `x%token=` / `token$=` (a);
bearer-with-`$` fragment (a, partial disclosure); long lowercase
bearer word (b) in prose, (a) in an authorization field; JSON
unicode-escaped key (a) in principle — probe-verified masked here,
so not a live leak; XML element text (b) in principle —
probe-verified masked here; cross-field splits (c) per-field.

Astra's additional code-reading findings, probe-verified by the
re-confirmer (`confirm04e_astra_shapes.json`): protocol-relative
authority terminators (`//example.test?license_grant=…` and
fragment/matrix variants) mask whole — **not reproduced**;
overlapping-mask suffix drop (8 candidates incl. JSON+bearer and
assign+JSON overlaps) — **not reproduced**, every candidate masks
fully; structured-map key context — report keys are schema-owned
(`_SERIES_ECHO_FIELDS` from `SeriesContract.model_fields`), and a
contract carrying extra `token` keys exports no fake value, so the
finding is **not reachable** through `run_audit_data` today;
final dirty check reusing `_backstop_scan` without an independent
raw-view assertion — recorded as a mechanism weakness (the raw
scan runs inside each pass, so no live leak was constructed from
it).

Minimal closure per Astra: (H) fix the name class so hyphen is a
name character and classify the full left-hand side; (J) validate
the `methodology_url` field as one complete reference or replace
the whole field — no fallback to prose tokenization — and suppress
the enclosing span when a structured value's end is uncertain;
(Q) a bounded quote/escape-aware mapping parser classifying decoded
keys, suppressing the container when a sensitive value cannot be
delimited; (K) parse bracketed left-hand sides as field paths;
(U) unterminated quotes suppress through a trusted boundary or the
field; (A) distinguish proven-empty from unparsed values — an
unparsed value after an assignment introducer suppresses the span;
(E) test residual decodability at the budget boundary before
declaring no assignment; (T) mask the complete value of a
recognized credential-bearing assignment, delimiting wrapped
candidates before applying opacity policy. Plus: union overlapping
mask intervals, include the raw view in final validation, and
adopt the acceptance property that changing only a denied value's
contents must not change the published report. Astra's boundary
judgment: the two-layer design can close a **bounded syntactic
contract** (defined grammar per field, span boundaries retained
until each complete value is classified, ambiguous parses and
exhausted budgets failing closed); the broader promise "no
credentials in arbitrary exported text" would need a different
publication boundary (approved structured data only), which the
documented plain-scalar residual already declines. The
re-confirmer concurs.

### 6. Regression runs

- `.venv/bin/python -m pytest tests/integration/test_io.py -k "r04 or rr2_01" -q`
  → **1527 passed**, 373 deselected.
- `.venv/bin/python -m pytest -q` → **2715 passed**.

Both match the builder's expectations; no regression from
FIX-R1-04e.

### 7. Re-confirmer's conclusion

FIX-R1-04e closes the 04d defect classes completely: structural
recognition is genuinely scheme-generic and field-aware, whitespace
handling matches WHATWG behaviour for the shapes the contract
names, the shared decode budget fails closed inside URL
parameters, preservation is perfect, and the documented residuals
are honest. The residual defect has moved one layer down, to the
backstop's assignment grammar: hyphenated names (a character-range
slip that excludes the hyphen), single-quoted mappings, bracket
notation, unterminated quotes, angle/arrow values, wrapped bearer
values, beyond-budget prose encodings, and colon-boundary span
splits all export credential assignments in plaintext. These are
ordinary spellings — `X-Api-Key:`, `{'token': '…'}`,
`user[token]=`, `q={"token": "…"}` — not parser exotica, and none
is disclosed as a residual. Until the backstop's grammar covers
them (mechanism-level: full left-hand-side classification,
quote/escape-aware mapping parsing, bracket field paths,
fail-closed unparsed values and budget exhaustion, complete-value
masking), exported reports can still carry live credentials.

**FIX-R1-04: NOT CLOSED**

---

## Final re-confirmation after FIX-R1-04f (commit `4a65cab`, merge `d1ee987`)

Independent adversarial re-confirmer report. The re-confirmer did not
build FIX-R1-04f and modified no code. Repo: P049-BasisMatch, main
HEAD `d1ee987`. All probe credential values are fake
(`FAKE_TOKEN_VALUE_123`, `FAKEPASS_123`). Probes ran through
`run_audit_data` / `run_audit` asserting on exported report JSON
text, plus an independent self-check on the exported JSON (percent-
decode ×6, HTML-unescape, format/invisible-character stripping,
NFKC; the fake values must be absent from every view — leaked
probes are exactly those that failed that assertion). Evidence:
`~/workspace/p049-establishment/r1-fix-evidence/confirm04f_novelty_grep.txt`,
`confirm04f_probes.py` / `confirm04f_probes.json` /
`confirm04f_probes.txt` (266 probes),
`confirm04f_supplement.py` / `confirm04f_supplement.json` /
`confirm04f_supplement.txt` (71 probes),
`confirm04f_astra_verify.py` / `confirm04f_astra_verify.json`
(13 probes), `confirm04f_pytest_r04.txt`,
`confirm04f_pytest_full.txt`, `confirm04f_astra_prompt.txt` /
`confirm04f_astra_response.txt` / `confirm04f_astra_call_log.txt`.

### Final re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

The original GPT P2 scope is closed: every URL-placement probe in
this round masks, including pipe and encoded-pipe query atoms,
backtick and entity names in queries, exotic inner assignments
under allowlisted names, JDBC and AMQP forms with plain, encoded
and double-encoded userinfo, matrix/fragment/encoded separators,
and 5–6-round and mixed-depth encodings. No credential-named query
parameter leaks. The 04f backstop claim — no credential assignment
in plaintext in exports, within the documented residuals — does
not hold. The coarse scanner's detection grammar still fails to
collect the operand or the value extent for ordinary assignment
shapes whose separator is in-grammar ASCII and whose name is
exactly a credential name, and in each case the export path treats
"no mask produced" as "safe". The clearest, each confirmed verbatim
in exported report JSON in label / source_name / warnings /
INVALID failure-echo placements:

- `` `token`=FAKE_TOKEN_VALUE_123 `` and `**token**=FAKE…` —
  markdown-wrapped credential names (backticks, `**`, `*`, curly
  quotes, parentheses, angle brackets, `["token"]`, `{token}`) leak
  with `=` and `:` separators; `_scan_name_left` returns None
  because the character before the separator is a wrapping
  character outside its quote/name classes (Family W, §2).
- `token=,FAKE_TOKEN_VALUE_123` (also `token=&…`, `token=;…`,
  `token=}…`, `token=]…`, `token: &a …`) — a value beginning with a
  delimiter character makes `_scan_value` return None ("proven
  empty"), so no mask is produced although the fake value follows
  in plaintext; this contradicts the documented fail-closed value
  handling (Family V, §2).
- `token&equals;FAKE_TOKEN_VALUE_123` and
  `&quot;token&quot;:FAKE…` — named HTML entities encoding the
  separator or quotes leak in every placement; the views decode
  percent-encoding only (Family E, §2).
- `token<U+200F>=FAKE…` — invisible format characters beyond the
  four-character zero-width set (RTL/LRM/LRI marks, word joiner,
  soft hyphen, variation selectors, combining grapheme joiner)
  split an otherwise exact name or its boundary and leak; the
  rendered text is visually identical to `token=…` (Family I, §2).
- `Basic FAKE_TOKEN_VALUE_123` and `Basic dXNlcjpwYXNzMTIz` — bare
  Basic/Digest scheme credentials leak; only bare Bearer is scanned
  (Family B, §2).
- `token (prod) = FAKE…` — a parenthesized/braced/angle/comma
  qualifier between the credential name and the separator breaks
  segment collection in raw and stripped views (Family Q, §2).
- `token%252525252525252525253DFAKE…` — a separator encoded 11+
  rounds with name and value in plaintext leaks; the
  residual-detection loop runs a fixed ten iterations and never
  requires stability on exit, contradicting the documented
  "decode until stable" / beyond-budget fail-closed claim
  (Family R, §2).

WorkBuddy gpt-6.2-astra, given the `4a65cab` diff and the full
probe results, reached the same verdict independently: "Family V
alone defeats it… Coarse masking is a sound response to detection;
it is not a proof of detection." (§6). Until detection fails
closed on uncollected operands, unestablished value extents and
exhausted normalization budgets, exported reports can still carry
live credentials in ordinary assignment shapes.

### 1. Novelty and probe design

Novelty was proven before probing: candidate fragments were
searched as fixed strings across repo `tests/`, `evidence/` and
`r1-fix-evidence/` (`confirm04f_novelty_grep.txt`). Zero-hit
families include markdown-bold names, all HTML-entity forms, YAML
block scalars, parenthesized qualifiers, RTL/word-joiner/
soft-hyphen splits, tab-as-separator, bracket+quoted names,
parenthesized/angle names, custom auth schemes, curly-quote
names, semicolon separators, HTML-tag-wrapped names and CSV pairs.
Fragments with hits were unrelated prose (`<token>` in earlier
Astra prompts, backtick-quoted words in markdown text) or marked
controls (`my token is …` was a 04e residual; `token<U+0301>=` was
probed in 04d in URL placement only — the prose placement is new;
`<token>…</token>` was a 04e borderline that 04f masks). The probe
plan attacked the scanner's grammar boundaries: separators outside
its set, wrapped/encoded/invisible-split names, delimiter-start
and scheme values, structure forms (pair arrays, duplicate keys,
YAML block scalars, INI, env, shell, PowerShell, connection
strings, JDBC, AMQP encoded userinfo), cross-field splits, 5–6
round and mixed-depth encodings, plus the brief's preservation set
and residual checks. 350 probes total (266 main + 71 supplement +
13 Astra-verification).

### 2. Leak families

Counts combine the main suite, supplement and Astra-verification
probes; every leak was confirmed in exported report JSON and by
direct `_backstop_masks` calls returning `[]` for the leaked
shapes. CRED-category probes: 287, of which 134 leaked (60 main +
61 supplement + 13 verification placements/probes); KEEP 25/25
preserved; RESIDUAL probes behaved as documented (19 leaked as
documented, 1 masked beyond the documentation).

**Family W — wrapped credential names.** `_scan_name_left` returns
None when the character before the separator is a wrapping
character outside its ASCII-quote and name classes. Leaking shapes
(label / source_name / warnings / failure echo; the
`methodology_url` field masks via the URL layer):
`` `token`=… ``, `` `token`: … ``, `` see `token`=… end ``,
`` `api_key`=… ``, `**token**=…`, `*token*=…`, `**api_key**=…`,
`“token”=…` (U+201C/201D), `‘token’=…`, `(token)=…`,
`((token))=…`, `<token>=…`, `<token>: …`, `["token"]=…`,
`['token']=…`, `{token}=…`. The separator is in-grammar ASCII
`=`/`:` and the name is exactly a credential name; only
presentation wrapping differs. Controls mask: `__token__=…`,
`~~token~~=…`, `<b>token</b>=…` (span layer), `user[token]=…`,
`token[0]=…`, `'token'=…`, `"token"=…`. Mechanism verified
directly: `_scan_name_left("`token`=…", 7)` is None;
`_backstop_masks` is `[]` for every Family W shape. In
`["token"]` the scanner collects the uninformative `]` suffix
rather than returning None; the security failure is the same.

**Family V — delimiter-start values (fail-open value scan).**
`_scan_value` returns None — "proven empty" — when the value
starts with a character in `_EMPTY_VALUE_DELIMITERS`
(`, ; & ? # } ] )`), so `_scan_assignments` skips the assignment
and no mask is produced. Leaking shapes: `token=&…`, `token=,…`,
`token=;…`, `token=}…`, `token=]…`, `token: &…`, `token: ,…`,
`token: ;…`, `token=, …`, `token=; …`, `token: &a …` (YAML-anchor
shape), in all prose placements. Controls mask: `token=#…` and
`token=?…` (rescued by fragment/query span treatment),
`token=,…` inside a URL query (default-deny), `token= >…`
(fail-closed unparsable start). `docs/DATA_CONTRACT.md` states
"a value that cannot be parsed after an assignment operator masks
its segment" and "Failure modes fail closed rather than reading
as no assignment" — Family V is the opposite: an ambiguous value
extent after a recognized credential assignment reads as no
assignment. Verified directly: `_scan_value("token=&…", 6)` is
None.

**Family E — named HTML entities.** The views decode
percent-encoding only. Numeric entities are rescued incidentally
(`token&#61;…` exports `token&#61;[redacted-path]` via `;` matrix
treatment), but named entities leak fully in every placement:
`token&equals;…`, `token&colon;…`, `&quot;token&quot;:…`,
`&apos;token&apos;:…`, `token&Tab;…`, `token&NewLine;…`.
Percent-encoded separators (`token%3D…`) mask by design; HTML
character references are the same encoding class for separators
and quotes, and the re-confirmer's independent HTML-unescape view
— a consumer-relevant view for any HTML rendering of the report —
shows an ordinary assignment.

**Family I — invisible format characters.** `_ZERO_WIDTH` covers
only U+200B/200C/200D/FEFF; `_is_name_char` and
`_is_backstop_space` know no other format characters, so segment
collection breaks before normalization can help. Leaking shapes:
`token<U+200F>=…`, `token<U+200E>=…`, `token<U+2066>=…`,
`token<U+2060>=…`, `tok<U+2060>en=…`, `tok<U+00AD>en=…`,
`token<U+FE0F>=…`, `token<U+180E>=…`, `token<U+034F>=…`,
`tok<U+034F>en=…`, `toke<U+0301>n=…`, `token<U+0301>=…` (prose;
URL placement masks via the URL layer), `Bearer<U+200F>…`,
`Bearer<U+2060>…`, `Bearer<U+00AD>…`. Controls mask: ZWSP/ZWJ/
ZWNJ splits, `token=<U+200F>…` (value side), `<U+200F>token=…`
(before the name), NBSP and ideographic space before the
separator. The documented residual covers "homoglyph-spelled
credential names in prose (zero-width-split names mask;
Greek-omicron or fullwidth spellings…)": a direction mark or word
joiner is not a letter substitution — the name spelling is exact
and the rendered text is visually identical to `token=…` — so
default-ignorable splits fall outside that residual. Visible
accent changes (`tökén=…`, combining acute) sit on the homoglyph
boundary.

**Family B — bare Basic/Digest schemes.** The backstop scans bare
`Bearer <opaque>` specially; `Basic`/`Digest` are consumed only
as values after a credential-name assignment
(`Authorization: Basic …` masks). Bare scheme forms leak in all
prose placements: `Basic …`, `basic …`, `Basic dXNlcjpwYXNzMTIz`
(base64 user:pass), `Basic: …`, `Basic "…"`, `Basic […]`,
`Digest …`, `Digest response=…`. Controls mask: `Bearer …`,
`Authorization: Basic …`, `?q=Basic%20…` inside a URL. A valid
Basic credential is directly usable credential material, directly
analogous to the Bearer form the builder chose to scan.

**Family Q — qualified credential names.** A qualifier between
the credential name and the separator whose closing punctuation
is not a name character breaks segment collection in raw and
stripped views: `token (prod) = …`, `token (prod): …`,
`token (prod api) = …`, `the token (prod) = …`,
`token {prod} = …`, `token <prod> = …`, `token, prod = …`,
`token, prod: …`. Controls mask: `token [prod] = …` (brackets
are name characters), `the token for the prod api = …` (stripped
view), `my access token value = …`.

**Family R — residual-loop budget exhaustion.** Astra identified
that `_backstop_views` runs a fixed ten-iteration residual loop
with no stability requirement on exit; probe-verified: a
separator encoded 10 rounds masks (`token%2525…3D…` →
`[redacted-path]`), while 11, 12 and 15 rounds leak verbatim with
name and value in plaintext. Controls mask: name encoded 12
rounds (span layer), value encoded 12 rounds (field nulled),
deep inner separator inside a URL (URL-layer residual fail-
closed). `docs/KNOWN_LIMITATIONS.md` claims beyond-budget
encodings whose value is in plaintext mask, and the contract
describes the residual view as "decoded until stable"; neither
holds past ten rounds in prose.

**Authorization Digest record.** `Authorization: Digest
username="u", response="FAKE…"` exports
`[redacted-path], response="FAKE…"` in every placement: the
Authorization value masks only through its first
comma-delimited component, and `response=` — a substring-free
name — is then judged as an independent prose assignment. Once
the enclosing credential assignment is known, the complete
authorization record is the value; the substring-free residual
does not cover a component of a known credential record.
(`Digest response=…` first masks, because the auth-scheme
consumption reaches it.)

### 3. What held

- **URL layer:** every URL-placement probe masks — pipe and
  encoded-pipe query atoms (`?token|…`, `?token%7C…`), backtick
  and entity names in queries, exotic inner assignments under
  allowlisted names (`?q=token|…`, `` ?q=`token`=… ``,
  `?q=<token>…</token>`, `?q=Basic%20…`,
  `?q=Authorization%3A%20Token%20…`), JDBC in label and URL
  field, AMQP userinfo plain/encoded/double-encoded, matrix and
  fragment forms, encoded separators to 6 rounds and mixed depths
  (name 1×, separator 2×, value 3×), values encoded 5×.
- **Span-layer rescues:** `Authorization: Token …`,
  `Authorization: MyScheme …`, `api_key: Token …`,
  `Proxy-Authorization: Token …` mask whole (scheme-span
  validation, so custom auth schemes after a scheme-like head are
  safe); YAML block scalars (`token: |` + next-line value), YAML
  tags, next-line values, XML `<token>…</token>`, `<b>token</b>=…`,
  numeric HTML entities, unquoted `tok\u0065n=…`, slash names
  (`token/value=…`), quoted names beyond the 200-character
  window, `token=#…` / `token=?…`, multi-word names beyond four
  segments, unterminated quote/structure tails — all mask.
- **Value forms:** escaped quotes, newline mid-quote, values over
  64 characters, self-assignments (`token=token=…`), unicode
  escapes in values, backtick/parenthesized/bracket values,
  numeric values and two-word passphrases under credential names
  — all mask.
- **Preservation:** 25/25 byte-for-byte, including the brief's
  full set (`score = 3`, `time 10:30`, `bearer bond fund`,
  `Method: geometric linking`, `well-known`, `state-of-the-art`,
  `{"page": 2}`, `{"lang": "en"}`, `from:C:value`,
  `Ratio 3:1 linking`, `version 1.2: notes`, `a,b,c`,
  `| page | 2 |`) and allowlisted URLs including a combined
  nine-parameter URL.
- **Independent self-check:** no fragment-only survivals
  (`VALUE_123` without the full fake) in any probe; every leak
  above carries the full fake value in plaintext in the raw
  exported JSON, not merely in a decode view.

### 4. Borderline classification

Classification follows Astra's judgment (§6), with re-confirmer
notes:

- **Blockers (Astra (a)):** Families W, V, Q (attached
  qualifiers), R; Family E for entity-decoded operators/quoted
  names; Family I for default-ignorable splits of an exact name
  or boundary; the Authorization Digest record. Family B is (b)
  for the assignment claim but (a) for any claim that recognizable
  HTTP credentials are not exported — the re-confirmer records it
  as a blocker for the 04f claim as documented, since the
  contract presents bearer-form scanning as part of the backstop
  guarantee and Basic is the same form.
- **Acceptable only if documented (Astra (b)):** sole-whitespace
  separators (`token<TAB>…`, `token<LF/CR/VT/FF/NBSP/em-space>…`)
  and sole semicolon/comma pairs (`token; …`, `token,…`) as
  delimited-record forms; CSV/TSV header-value pairs and markdown
  table cells (`| token | … |`) as column-position relationships;
  entity-decoded whitespace alone (`&Tab;`, `&NewLine;` yield no
  operator by themselves — they leak here only because the
  whitespace-pair reading is itself undocumented); visible accent
  changes (combining acute) if accent folding is explicitly
  scoped out; the comma qualifier (`token, prod = …`) under an
  independent-list-item reading. None of these is named in the
  current limitations text: the pair-array and `| ~ @` residuals
  do not mention whitespace-separated or delimited records, so
  accepting them requires new residual text.
- **Defensible keeps (Astra (c)):** space sole separator
  (`token …` unstructured prose), `token^…`, `token*…`,
  `token+…`, `token - …`, `token — …` as sole punctuation without
  an ASCII operator; `token/…` and `token\…` in fact mask.

### 5. Residual honesty

`docs/KNOWN_LIMITATIONS.md` accurately names the residuals it
claims: non-ASCII separators, pair arrays, cross-field splits,
prose separators `| ~ @`, path segments, allowlisted scalars,
substring-free prose names, homoglyph names, sub-threshold
name-position text. Behaviour matches for every residual probe:
`token|/~@…`, fullwidth and arrow separators, `my token is …`,
`tökén=…`, Cyrillic and fullwidth homoglyphs,
`[["token","…"]]`, `?q=…` scalars, prose `license_grant=…`
(masked inside URLs, as documented), `/reset/…`, and the
cross-field split all export verbatim as documented; the encoded
fullwidth separator in a URL masks beyond the documentation.
`license_grant=FAKE…` in prose is the documented substring-free
residual and stays outside GPT's P2 scope (credential-named query
parameters), since default-deny masks it in URL parameters; the
re-confirmer concurs it is not a P2 blocker. Residual honesty
fails only where the documentation positively claims coverage
that probing contradicts: fail-closed value handling (Family V),
"beyond-budget encodings whose value is in plaintext" masking and
"decoded until stable" (Family R), and "zero-width-split names
mask" read against the wider default-ignorable class (Family I).
The §4 (b) items should be added to the limitations text if they
are accepted rather than closed.

### 6. Astra judgment (WorkBuddy gpt-6.2-astra)

The `4a65cab` diff and the full probe results were sent to
gpt-6.2-astra (`confirm04f_astra_prompt.txt` /
`confirm04f_astra_response.txt`; attempt 1 succeeded). Astra's
verdict: **NOT CLOSED as claimed by 04f** — "I would accept the
original P2 finding on credential-named URL query parameters as
remediated on the supplied evidence. I would not sign off on the
broader free-text export guarantee. Family V alone defeats it:
the scanner recognizes an exact credential name and an ASCII
assignment operator, encounters an ambiguous value in free text,
and returns the original text rather than masking it."

Classification summary: W (a) — detect credential cues in the
left operand through presentation wrappers, mask the field when
the wrapper cannot be bounded. V (a) — distinguish proven-empty
from ambiguous-after-assignment; preserve empty only when the
enclosing grammar proves the boundary. E (a) for entity-decoded
operators/quoted names under the decoded-view acceptance test,
(b) for entity whitespace alone — apply character-reference
semantics in a detection-only view. I (a) for default-ignorable
splits, (b) for visible accents — versioned property-based
Unicode detection, not four literals or bare `Cf`; never use the
liberal equivalence to grant allowlist exceptions. B (b) for the
assignment claim, (a) for an HTTP-credential claim — protect
genuine Basic forms and recognizable Digest records, state which
standalone forms are covered. Q (a) for attached qualifiers, (b)
for the comma form. Borderlines: sole-whitespace and
semicolon/comma pairs (b); space, caret, asterisk, plus, spaced
hyphen/em-dash (c); CSV/TSV/table pairs (b); Authorization
Digest `response=` (a). Astra declined to supply further bypass
strings and instead identified two mechanism discrepancies,
both probe-verified by the re-confirmer: (1) the residual loop
is a fixed ten iterations with no stability postcondition —
exhaustion must yield indeterminate → redact (Family R);
(2) "no mask" is used as evidence of safety in
`_export_backstop` and in the URL-field join decision, but W and
V show an empty mask list can mean failed operand collection or
failed value-extent establishment, so the six-iteration
whole-field fallback never enters the decision. Minimal closure
per Astra: the mechanism changes above, with indeterminate
classifications and exhausted budgets barred from every keep
branch; for a stronger publication guarantee over arbitrary
free text, change the boundary to typed public values and fixed
diagnostic templates with the scanner as defense in depth —
"Coarse masking is a sound response to detection; it is not a
proof of detection."

### 7. Regression runs

- `.venv/bin/python -m pytest tests/integration/test_io.py tests/integration/test_fix_r1_04_url_credentials.py -k "r04 or rr2_01" -q`
  → **1527 passed**, 622 deselected.
- `.venv/bin/python -m pytest -q` → **2818 passed**.

Both match the builder's expectations; no regression from
FIX-R1-04f.

### 8. Re-confirmer's conclusion

FIX-R1-04f is a genuine advance: the URL layer is complete on
every probe in this round, the span layer rescues custom auth
schemes, YAML block scalars, XML elements and numeric entities,
preservation is perfect, and the documented residuals are honest
where they claim only exclusion. The residual defect is the
scanner's decision contract: detection is a tolerant grammar
whose failure modes — an uncollected wrapped operand, an
unestablished value extent, an undecoded entity view, an
unstripped default-ignorable character, an exhausted residual
budget — all resolve to "no mask", and "no mask" resolves to
"keep". A fail-closed scanner must invert that: every
indeterminate outcome after a credential cue masks or replaces
the field. Until then, ordinary shapes — `` `token`=… ``,
`**token**=…`, `token=,…`, `token&equals;…`, `token<U+200F>=…`,
`Basic …`, `token (prod) = …`, and deep-encoded separators with
plaintext values — still export live credentials in plaintext,
outside the documented residuals.

**FIX-R1-04: NOT CLOSED**

---

## Re-confirmation (04g) — after FIX-R1-04g (commit `c4174ed`, merge `94d4ad0`)

Independent adversarial re-confirmer report. The re-confirmer did not
build FIX-R1-04g and modified no code. Repo: P049-BasisMatch, main
HEAD `94d4ad0`. All probe credential values are fake. Alongside the
legacy `FAKE_TOKEN_VALUE_123`, novel probes use neutral opaque values
`Zx9Qw8Er7Ty6Ui5` (NV) and `x9y8z7w6` (SV) carrying no credential
substring, so a value cannot mask itself through the credential-cue
scan (the legacy fake contains `token` and does exactly that; see
§2). Probes ran through `run_audit_data` / `run_audit` asserting on
exported report JSON text, plus an independent reader-view
self-check (percent-decode ×8, HTML-unescape, HTML tag-strip,
invisible-character strip including Cc/Cn/Co, NFKC, and a combined
pipeline; fake values must be absent from every view). Evidence:
`~/workspace/p049-establishment/r1-fix-evidence/confirm04g_pytest_full.txt`,
`confirm04g_04frerun_probes.py` / `.json` / `.txt`,
`confirm04g_04frerun_supplement.*`, `confirm04g_04frerun_verify.*`,
`confirm04g_novelty_grep.txt`, `confirm04g_probes.py` / `.json` /
`.txt` (222 probes), `confirm04g_supplement.py` / `.json` / `.txt`
(41 probes), `confirm04g_perf.py` / `.txt`,
`confirm04g_astra_prompt.txt` / `confirm04g_astra_response.txt` /
`confirm04g_astra_call_log.txt` (Codex gpt-6.3-astra),
`confirm04g_astra_wb_prompt.txt` / `confirm04g_astra_wb_response.txt`
/ `confirm04g_astra_wb_call_log.txt` (WorkBuddy gpt-6.2-astra).

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

The original GPT P2 scope is closed: the URL layer masks every
URL-placement probe in this round, and the 04f confirmer's corpora
re-run clean (§1). The 04g claim — no credential assignment visible
after normalization, within the documented residuals — does not
hold. The unified scan still fails open on ordinary assignment
shapes, now through tag-polluted name normalization, numeric caps
in the operand grammar, and an inner-layer partial mask that the
backstop reads as a proven value extent. The clearest, each
confirmed verbatim in exported report JSON in label / source_name /
warnings / INVALID failure-echo placements (NV =
`Zx9Qw8Er7Ty6Ui5`):

- `tok<b>en=NV` — an HTML tag splitting the credential substring
  leaks; tag letters pollute the normalized name (`tokben`), so the
  credential test fails although the segment join is `token`
  (Family F1, §3).
- `token = correct NV` exports `token=[redacted-path] NV`, and
  `password = correct horse battery staple` leaks its tail words —
  the inner sanitizer masks the first value word and the backstop
  then reads the marker as a clean proven value; even the quoted
  `token = "correct NV"` leaks (Family F4, §3).
- `api_key (prod) (eu-west) (v2) (primary) = NV` and
  `token, a, b, c, d = NV` (exports `[redacted-path], d = NV`) —
  qualified names past the 4-segment / 4-token caps leak
  (Family F2, §3).
- `Authorization: MyScheme a=1, response=NV` exports
  `[redacted-path], response=NV` — custom-scheme authorization
  records are not consumed whole (Family F5, §3).
- `Bearer (a) (b) (c) NV`, `Bea<b>rer NV`, and
  `t<U+0001>o<U+0001>k<U+0001>e<U+0001>n=NV` — scheme qualifiers
  past the 2-iteration skip loop, tag-split scheme keywords, and
  5-piece invisible splits of an exact name leak (Families F6/F3,
  §3).

Codex gpt-6.3-astra returned **NOT CLOSED** for the 04g assurance
(original P2 provisionally closed; preservation contract not met),
and WorkBuddy gpt-6.2-astra classified F1–F8 and the over-redaction
as blockers (§7). Until detection fails closed on uncollected name
forms, exhausted caps, and unestablished value extents across both
sanitizer layers, exported reports can still carry live
credentials in ordinary assignment shapes.

### 1. Regression runs and 04f corpus re-run

- `.venv/bin/python -m pytest tests/ -q` (TMPDIR under
  `r1-fix-evidence/tmp`) → **3151 passed**, matching the builder.
- 04f confirmer corpora re-run against the new code (scripts copied
  to `confirm04g_04frerun_*` so prior evidence is untouched): main
  266 records (CRED 203, leaks 0, KEEP 25/25), supplement 71
  records (CRED 71, leaks 0), Astra-verification 12 records (CRED
  12, leaks 0). Total 349 records, 286 CRED, **0 leaks**. The 04g
  fix closes every 04f family (W/V/E/I/B/Q/R and the Digest
  record) as probed there; RESIDUAL probes masked beyond the
  documentation in 15 of 20 cases, leaked as documented in 5.

### 2. Novelty and probe design

Novelty was proven before probing: 47 distinctive fragments were
searched as fixed strings across repo `tests/`, `evidence/` and
`r1-fix-evidence/` (`confirm04g_novelty_grep.txt`, 218 corpus
files). Zero-hit families include all tag-split forms
(`tok<b>en`, `tok<!--x-->`, `Bea<b>rer`), 4-qualifier forms
(`token, a, b, c, d`, `api_key (a) (b) (c) (d)`), scheme
qualifiers (`Bearer (a) (b) (c)`), custom auth records
(`MyScheme a=1`), depth forms (`} {page`), Cc/Co/Cn splits,
101/110-round separators, and the neutral fake values. Fragments
with hits were builder controls (`token= - ` and
`token%26%2361` in the 04g test file; `page=2 token=` in the 04f
builder adversarial script), not leak families.

The neutral values matter. `FAKE_TOKEN_VALUE_123` contains the
substring `token`, so the cue scan masks the value token itself
as an opaque credential token and rescues shapes whose assignment
is otherwise undetected. The builder test `token= - FAKE…` passes
for that reason; `token= - NV` leaks (Family F4). Prior corpora
share the blind spot. Novel probes therefore use NV/SV for leak
families and keep the legacy fake only in controls. The probe
plan attacked the normalization design specifically: mixed
encoding types in one assignment, encodings split by
non-prestrip characters, decode-stability caps, NFKC
decompositions (circled/squared letters, parenthesized digits,
fraction and a/c signs, fullwidth operators feeding later decode
rounds), strip-set gaps (Zl/Zp, Cc, Cn, Co, tag and annotation
characters, spacing marks), tag-wrapped and tag-split names,
qualified names at the segment/lookahead caps, value-extent and
recovery caps, scheme qualifiers and split scheme keywords,
custom authorization records, structure-depth exemptions,
fixed-point nesting, 100KB performance fields, and preservation
guards. 263 novel records total (222 main + 41 supplement): CRED
223 with 98 leak records covering 66 unique shapes; KEEP 16/16
byte-preserved; documented-mask controls 5/5 masked.

### 3. Leak families

Counts combine main and supplement probes; every leak was
confirmed in exported report JSON, and placement probes (x01–x14)
confirm the same shapes leak via label, source_name, warnings and
the INVALID failure echo, plus benchmark label, `fx_fixing` and
`calendar_id`. The `methodology_url` field masks tag-split shapes
(URL-field validation) but leaks comma-qualified and multi-word
shapes through its whitespace prose path (x14, s39, s40). The
difference-value surface masks (s41).

**Family F1 — HTML-tag-split credential names.** `_scan_name_left`
returns the full spelling (`tok<b>en`) and its internal segment
join (`t o ken`) is credential, but `_scan_assignments` re-tests
the full spelling: `_backstop_name_credential("tok<b>en")` is
False because tag letters pollute the alphanumeric-normalized
form (`tokben` contains no credential substring), so no mask is
produced (`_backstop_masks` returns `[]`, verified directly).
Leaking shapes: `tok<b>en=NV`, `to<em>ken=NV`, `t<span>oken=NV`,
`tok<!--x-->en=NV`, `tok%3Cb%3Een=NV`, `tok<i>en=NV`,
`tok<u>en=NV`, `tok<br>en=NV`, `toke<b>n=NV`, `t<wbr>oken=NV`,
`sec<b>ret=NV`, `tok<svg>en=NV`, and scheme keywords
`Bea<b>rer NV` / `Bea<b>rer x9y8z7w6`. An HTML-rendering reader
sees `token=NV`. Controls mask: `<b>token</b>=NV` (substring
intact), `pass<wbr>word=NV` (`pass` intact), `tok/**/en=NV`
(comment punctuation strips cleanly), tag-split names inside URL
queries (URL layer).

**Family F2 — qualified names past the caps.** Name-segment
collection stops at 4 segments and cue operator lookahead at 4
tokens; a credential name that is the 5th token from the operator
is invisible to both. Leaking shapes: `token, a, b, c, d = NV`
(exports `[redacted-path], d = NV` — the cue masks `token..c`
and expansion stops at the comma), `api_key, a, b, c, d = NV`,
`token, prod, eu, v2, x = NV`, `token; a; b; c; d = NV`,
`api_key; a; b; c; d = NV`, `api_key (a) (b) (c) (d) = NV`,
`password (a) (b) (c) (d) = NV`, `secret (a) (b) (c) (d) = NV`,
`api_key (prod) (eu-west) (v2) (primary) = NV`. Three qualifiers
mask; four leak. Verified directly: `_scan_name_left` on the
comma form returns `(7, 'a, b, c, d')`. Controls mask: slash
qualifiers `token/a/b/c/d=NV` (mask expansion crosses slashes),
bracket/dotted qualifiers (name characters), spaced brackets
(glued view), `token (prod) (eu) (v2) (x) = NV` (scheme-word name
rescued by the scheme scan; non-scheme names are not).

**Family F3 — exact-name splits into 5+ pieces.** The strip set
covers Cf/Mn/Me only; Cc, Cn, Co and blank-rendering So
characters survive every view, and segment collection (4) plus
cue joins (3) fail open at five pieces. Leaking shapes:
`t<U+0001>o<U+0001>k<U+0001>e<U+0001>n=NV` (Cc, renders
invisibly), the same with U+E000 (Co), U+0378 and U+2065 (Cn),
U+2800 (braille blank), U+FFFC, entity-encoded
`t&#1;o&#1;k&#1;e&#1;n=NV`, and visible-separator forms
`t^o^k^e^n=NV`, `t<U+00B7>o<U+00B7>k<U+00B7>e<U+00B7>n=NV`,
`t|o|k|e|n=NV`. Two-to-four-piece splits mask; Zl/Zp splits mask
(`isspace` deletion in the glued view); tag characters
(U+E0001), interlinear annotations and Mc spacing marks mask.
The documented claim covers "invisible-character splits of an
exact name" without a piece or category limit.

**Family F4 — value extent defeated by layer interaction.** The
inner sanitizer masks the first value word or punctuation
segment, and the backstop then reads the resulting marker as a
clean proven value (`_backstop_value_clean`), so tail operands
survive. Verified directly: `_redact_local_paths_inner("token =
a b NV")` returns `token=[redacted-path] b NV` and
`_backstop_masks` on that output is `[]`, while
`_export_backstop` on the raw text masks whole. Leaking shapes:
`token = correct NV`, `password = correct horse NV`,
`token = correct horse battery staple` (tail words verbatim),
quoted `token = "correct NV"`, `token= a NV`, `token = a; NV`,
`token = a, b, c, NV`, `token = a b c d e f g h NV`,
`token= - NV`, `token= . NV`, `token= ! NV`, `token= * NV`,
`token= + NV`, `token = a | NV`, `token = a - NV`,
`token = a & NV`, and the delimiter-start long continuation
`token=, a, b, …, q, NV`. Controls mask: `token: a NV` (colon
form), attached `token=-NV`, slash continuation
`token = a / NV`. The quoted case alone defeats the documented
proven-boundary rule: whitespace inside a quoted value is not
its end, and a generated marker proves nothing about where the
original value ended.

**Family F5 — custom-scheme authorization records.** Record
consumption in `_scan_value` triggers only for known scheme
words, and cue value extension breaks at the first assignment
head. Leaking shapes: `Authorization: MyScheme a=1, response=NV`,
`Authorization: Custom a=1; response=NV`,
`Proxy-Authorization: Custom a=1, response=NV`,
`api_key: Custom a=1, response=NV`,
`Authorization: Custom a=1, b=2, response=NV` — each exports
`[redacted-path], response=NV` (or the semicolon form). Controls
mask: `Authorization: Digest a=1, response=NV`,
`Authorization: CustomScheme response=NV` (response first),
`Authorization: CustomScheme NV`. The documented claim is whole
authorization records, not known-scheme records.

**Family F6 — scheme qualifiers and split scheme keywords.** The
parenthesized-qualifier skip loop in `_scan_auth_schemes` runs
twice. Leaking shapes: `Bearer (a) (b) (c) NV`,
`Basic (a) (b) (c) NV` (verbatim), and invisible/tag splits
inside the keyword with short operands (`Bea<U+0001>rer
x9y8z7w6`, `Bea<U+E000>rer x9y8z7w6`; long operands mask via cue
opacity). Controls mask: two qualifiers, `Bearer (prod) (eu)
(v2) NV` (incidental opaque-and-wrapped qualifier), ZWSP/entity/
NFKC scheme splits, folded `Authorization: Bearer\nNV`.

**Family F7 — structure-depth false exemption.** `_structure_depth`
counts closers from the text start; one unbalanced closer makes
a later structured public assignment read as bare-colon prose and
exempts it from the strict gate. Leaking shapes: `} {page: NV}`,
`) (page: NV)`, `} else {page: NV}`, `x] {page: NV}` — each
verbatim, while `{page: NV}`, balanced `[1,2] {page: NV}` and
quoted `} {"page": "NV"}` mask. The defect is the false
exemption: a token-like value under a numeric public name, which
the gate exists to mask, survives.

**Family F8 — marker-tail values (borderline).**
`token=[redacted-path]NV` and `token=[redacted-path] NV` leak:
the bracket-structured marker value reads clean and the tail is
not part of the scanned value. The shape requires literal marker
text in the input, but input marker text has no trusted
provenance; sanitizer-created replacements are recognized by
spelling rather than tracked by span.

### 4. What held

- **URL layer:** every URL-placement probe masks, including
  tag-split names in queries and under public names
  (`?tok<b>en=NV`, `?q=tok<b>en=NV`), allowlist mutations
  (`?page2=NV`), and the full 04f URL corpus. No
  credential-named query parameter leaks; the original P2 scope
  is closed.
- **Decode layer:** mixed encoding types in one assignment
  (percent + entity + escape in different positions),
  semicolon-less numeric entities, leading-zero and uppercase-X
  entities, `\xXX` and JS `\u{3D}` escapes, nested
  entity↔percent↔escape chains, encodings split by
  prestrip-removed characters (ZWSP, Zl), fullwidth operators
  feeding later decode rounds (`token％3D…`, `token＆equals;…`,
  `token＼u003d…`), and separators encoded 99–110 rounds
  (stability cap masks whole) — all mask. Per-character NFKC
  showed no ASCII-relevant gap against whole-string NFKC:
  circled, mathematical and positive-squared spellings fold and
  mask; long-s folds; parenthesized-digit qualifiers mask.
- **Assignment grammar:** JSON/YAML/INI forms, single-quoted and
  angle/bracket/backtick values, escaped separators, `==`/`::=`
  operators, `=`-chain values, proven-empty boundaries
  (`token= page=2`), two-assignment fields, nested assignments —
  all mask.
- **Scheme scan:** case variants, quoted/angle operands, folded
  records, Digest records with folded/semicolon/quoted-comma
  attributes, NTLM/Negotiate/ApiKey/Token operands — all mask.
- **Preservation controls:** KEEP 16/16 byte-preserved (`my
  token is valid`, `the tokenizer is fast`, `secretary general`,
  `keyboard layout`, `**Status**: OK`, dates, `score = 3`, code
  snippets, allowlisted URLs); documented substring-collision
  masks hold (`tokenizer=fast`, `keyboard=us`, `secretary=city`,
  `signal=strong`, `token count = 3`); scheme-word prose `the
  Basic plan includes support` and `the Token economy grows`
  survive.
- **Fixed point:** nested assignments (`token=token=token=NV`),
  self-assignments and multi-assignment fields converge in one
  pass; no >6-round construction was found (masking inserts the
  marker, so joins do not form).

### 5. Borderline classification

Classification follows the WorkBuddy Astra judgment (§7), with
re-confirmer notes:

- **Blockers (Astra (a)):** F1, F2, F4 (quoted and
  punctuation-led cases unconditionally; unquoted tails under
  the current documentation, which states no first-word limit),
  F5, F6, F7 (for the strict gate), F8, the invisible-split
  cases of F3, and the over-redaction in §6.
- **Acceptable only if documented (Astra (b)):** visible
  interposed punctuation splits in F3 (`t^o^k^e^n=NV` and kin —
  needed wording: visibly interposed non-ignorable characters
  inside a name are literal and recognition after deleting them
  is not guaranteed); the control-interrupted entity
  `token&equ<U+0001>als;NV` (malformed entity names are not
  repaired by deleting characters inside the entity spelling);
  an unquoted-tail first-word limitation, if the maintainers
  choose it, which still cannot truncate quoted values or
  authorization records. None of this wording exists today.
- **Defensible keeps (Astra (c)):** NFKC multi-character
  decompositions inside a name (`tok<U+00BD>en=NV`,
  `tok<U+2100>en=NV` — normalization yields additional visible
  characters, not the exact name); the surrogate numeric entity
  `tok&#55296;en=NV` in fact masks in export (inner-layer `;`
  treatment), so no finding stands there.

### 6. Residual honesty and preservation

Documented residuals behave as documented: negative-squared
lookalike names (`🆃🅾🅺🅴🅽=NV`, no NFKC fold), substring-free
prose names (`license_grant=NV`, `private=NV`, `page2=NV` in
prose; `page2` masks in URLs as documented), `/reset/NV` path
segments, and `q=NV` allowlisted scalars all export verbatim as
documented; `q: NV` masks beyond the documentation. Residual
honesty fails where the documentation positively claims coverage
that probing contradicts: "wrapped and qualified credential
names … mask" (F1/F2), "invisible-character splits of an exact
name" (F3), "only a proven boundary reads as empty" (F4), "whole
authorization records" (F5), bare scheme operands (F6), and the
strict gate on structured public assignments (F7).

Preservation also fails against the documentation. The contract
bounds coarse masking to the containing segment (whitespace or
`&;?#`), yet `page=2 token=NV page=3`, `token=NV page=2`,
`note: token=NV end`, `see token=NV for details` and
`page=2, token=NV` all export as the single marker
`[redacted-path]` — benign whitespace-separated segments are
destroyed (glued-view masks span the whole field). `Token 2024
report` likewise masks whole. This is privacy-safe in direction
but contradicts the documented segment bound; both Astra reviews
classify it as a preservation-contract breach, not acceptable
coarseness under the current text.

Performance sanity (`confirm04g_perf.txt`): 100KB fields
sanitize in 0.6–5.9s (assignments 5.6s, prose 3.8s, quote-dense
4.9s, entity-dense 4.2s); no timeout-class blowup. Report fields
are contract strings under a 5 MiB file cap, so this is
acceptable; no performance finding stands.

### 7. Astra judgments

Codex gpt-6.3-astra (`confirm04g_astra_prompt.txt` /
`confirm04g_astra_response.txt`; attempt 1 succeeded) returned
**NOT CLOSED** — "the 04g general export-redaction assurance is
not substantiated by the supplied evidence"; original P2
provisionally closed; preservation contract not met; unqualified
release assurance withheld. It declined per-family adjudication
and instead set release-level criteria (versioned supported-
representation statement, verification against the exported
artifact, representative fixtures whose contents do not
determine the result, confidentiality and preservation as
separate criteria).

WorkBuddy gpt-6.2-astra (`confirm04g_astra_wb_prompt.txt` /
`confirm04g_astra_wb_response.txt`; attempt 1 succeeded)
classified per family: F1 (a) — markup letters are not part of
the name; F2 (a) — qualified names are covered without a
qualifier-count limit; F3 (a) for invisible splits, (b) for
visible insertions with stated wording; F4 (a) — the quoted
case alone establishes it, a generated marker proves nothing
about the original value extent; F5 (a) — whole-record coverage
is scheme-independent; F6 (a) — a skip-loop limit is not a
documented residual; F7 (a) for the strict gate — grant the
exemption only on positive recognition; F8 (a) — input marker
text has no trusted provenance; over-redaction (a) preservation
blocker; NFKC multi-character decompositions (c);
control-interrupted entity (b). Verdict: **NOT CLOSED**. Minimal
structural closure per Astra: markup-aware name views with
source-span mapping; qualifier/operand parsing to genuine
grammar boundaries with resource exhaustion withholding the
export rather than passing the suffix; exact-name matching
across any number of supported invisible joiners; value extent
determined before marker insertion, honoring quoting and record
syntax; authorization-record extent established independently of
scheme and parameter order; scheme recognition under the same
normalization without fixed skip counts; gate exemptions only on
positive plain-scalar recognition; sanitizer-created replacements
tracked by span, not spelling; masks computed from source-mapped
match extents expanded only to the documented segment.

### 8. Re-confirmer's conclusion

FIX-R1-04g is a genuine advance: the URL layer is complete, the
decode-until-stable pipeline holds against mixed, split, nested
and 100+-round encodings, the 04f families are closed, and
preservation controls are perfect. The residual defect is that
detection still fails open at its boundaries — tag letters
vetoing a credential name the scanner itself joined, numeric
caps (4 segments, 3-token joins, 4-token lookahead, 2 qualifier
skips) resolving to "no mask", an inner-layer partial mask
reading as a proven value extent, scheme-keyed record
consumption, and a structure-depth exemption granted on negative
evidence. A fail-closed scanner must invert each of these:
unbounded or exhaustion-fails-closed name/operand collection,
value extents established before any marker is inserted, and
exemptions granted only on positive recognition. Until then,
ordinary shapes — `tok<b>en=NV`, `token = correct NV`,
`api_key (prod) (eu-west) (v2) (primary) = NV`,
`Authorization: MyScheme a=1, response=NV`,
`Bearer (a) (b) (c) NV` — still export live credentials in
plaintext, outside the documented residuals, and benign
whitespace-separated segments are destroyed beyond the
documented masking bound.

**FIX-R1-04: NOT CLOSED**

---

## Re-confirmation (04h) — after FIX-R1-04h (commit `628a56d`, merge `ae09a9f`)

Independent adversarial re-confirmer report. The re-confirmer did not
build FIX-R1-04h and modified no code. Repo: P049-BasisMatch, main
HEAD `ae09a9f`. All probe credential values are fake and neutral
(`Zx9Qw8Er7Ty6Ui5` = NV, `Qw8Er7Ty6Ui5Zx9` = NV2, `x9y8z7w6` = SV;
no credential substring, so a value cannot mask itself). Probes ran
through `run_audit_data` / `run_audit` asserting on exported report
JSON text, plus an independent reader-view self-check (percent-decode
×8, HTML-unescape, HTML tag-strip, invisible-category strip, NFKC,
combined pipeline; fake values must be absent from every view).
Evidence: `~/workspace/p049-establishment/r1-fix-evidence/`
`confirm04h_pytest_full.txt`, `confirm04h_rerun_*` (04f/04g corpora
re-runs), `confirm04h_novelty_grep.txt`, `confirm04h_probes.py` /
`.json` / `.txt` (179 probes), `confirm04h_supplement.*` (60 probes),
`confirm04h_supplement2.*` (14 probes + performance),
`confirm04h_astra_prompt.txt` / `confirm04h_astra_response.txt` /
`confirm04h_astra_call_log.txt` (Codex gpt-6.3-astra).

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

The original GPT P2 scope is closed, and most of the 04h claim is
sustained: the 04f and 04g confirmer corpora re-run with zero leaks,
cap-free collection holds at 50 qualifiers and 11-piece name splits,
markup views hold against nested tags, attribute assignments,
markdown links/images/tables, comments and CDATA-ish text,
Authorization records mask scheme-independently including
comma-folded unindented continuations, the decode and normalization
bounds fail closed, and preservation is segment-bounded with KEEP
20/20 byte-preserved. Two fail-open families survive, each a
remainder of the class 04h claimed removed:

- **L1 — structured first operand terminates a spaced value.**
  `token = a=b NV` exports `[redacted-path] NV`;
  `password = abc=def NV`, `token = foo=bar baz NV`,
  `token = https://example.test/cb NV` likewise leak their spaced
  tails in label / source_name / warnings / INVALID failure-echo
  placements. The value extent ends at the completed inner
  assignment or URL operand, contradicting the documented full
  spaced-value extent (§3).
- **L2 — tight-split bound fails open in spaced form.**
  `verifier : zzzzzzzzzzzzzzz = NV` and the realistic
  `api_key : production-eu-west = NV` export verbatim. Name
  collection refuses to cross the colon stop at the 15-char bound
  without suffix evidence, and the exhaustion fail-closed rule
  requires a crossed stop, so refusal resolves to no mask (§3).

Codex gpt-6.3-astra returned **NOT CLOSED**, classifying L1 and L2
as blockers and the remaining observations as documented or
documentable residuals (§7).

### 1. Regression runs and corpus re-runs

- `.venv/bin/python -m pytest tests/ -q` → **3535 passed**,
  matching the builder.
- 04g confirmer corpora re-run against 04h code (copies under
  `confirm04h_rerun_*`): main 222 records (CRED+DOCMASK 190, leaks
  0, KEEP 15/15), supplement 41 records (CRED 38, leaks 0).
- 04f confirmer corpora re-run: main 266 records (CRED 203, leaks
  0, KEEP 24/25), supplement 71 records (CRED 71, leaks 0),
  Astra-verification 12 records (CRED 12, leaks 0). The sole KEEP
  difference is `k09 from:C:value`, which now masks by design after
  the bare-colon public exemption was removed; `DATA_CONTRACT.md`
  and `KNOWN_LIMITATIONS.md` describe the strict bare-colon gate
  and the behavior matches (`from: C: value` masks its value
  segment as `from: [redacted-path]`). The preservation change is
  accepted: it is the documented cost of granting exemptions only
  on positive recognition, and benign colon forms around it
  (`from: alice`, `page: 2`, `note: see appendix`, `time: 10:30`,
  `12:30`, `3:2`, IPv6 text) all survive byte for byte.
- Harness note: the 04g supplement's direct `_scan_name_left` calls
  were skipped in the re-run copy (04h changed the signature); all
  export-asserting probes ran unchanged.

### 2. Novelty and probe design

Novelty was proven before probing: 40 distinctive fragments were
searched as fixed strings across repo `tests/`, `evidence/` and
`r1-fix-evidence/` (`confirm04h_novelty_grep.txt`, 264 corpus
files). Zero-hit families include nested-tag name splits
(`<b><i>tok</i>en`), attribute assignments (`x?y=1">token`,
`xlink:href`), markdown link/image/reference forms, CDATA text,
entity-encoded tag splits, `token = a=b`, `verifier:zzzz`
tight-split forms, 12-char pair names, 10-qualifier chains,
spaced-letter cue joins (`t o k e n =`), and comma-folded
Authorization records. Fragments with hits were controls:
`| token |` (04f table family; this round adds header and
placement variants), `Digest username` (control family), and the
literal-marker tail (04g F8 regression control). 253 novel records
total (179 main + 60 supplement + 14 supplement-2): CRED+DOCMASK
204 with 51 leak records covering two families (L1, L2) plus the
blank-line continuation class; KEEP 20/20 byte-preserved;
documented-mask controls 4/4 masked. The probe plan attacked the
new 04h structure specifically: qualifier depth 5–50, 10+-piece
name splits, many-operand value continuations, markup views,
value-extent boundaries (inner assignments, URLs, literal marker
text, odd quote/bracket endings), Authorization record forms,
the four remaining numeric bounds (3 decode rounds, 100
normalization rounds, 6 fixed-point passes, the 15-char
tight-split bound), opaque-name thresholds, the unindented-newline
residual, exemption-removal side effects, placements, and
200KB pathological fields.

### 3. Leak families

Counts combine main and supplement probes; every leak was confirmed
in exported report JSON, and placement probes confirm L1 and L2 in
label, source_name, warnings, the INVALID failure echo, benchmark
label, `fx_fixing` and `calendar_id`. The `methodology_url` field
masks L2 (URL-field validation) but leaks L1 through its spaced
prose path.

**Family L1 — structured first operand terminates a spaced value
extent.** When a spaced credential value begins with a complete
inner assignment whose inner name is neither credential nor public
(`a=b`, `foo=bar`, `x=1 y=2`, `a:b`, `a==b`, `a=>b`) or with a URL
operand, the scanned value extent ends at that operand and spaced
tail words survive: `token = a=b NV` → `[redacted-path] NV`,
`token = foo=bar baz NV` → `[redacted-path] baz NV`,
`password = abc=def NV`, `token = a=b=c NV`, `token: a=b NV`,
`secret = a=b NV`, `token = https://example.test/cb NV`,
`token = https://example.test/cb?sig=abc NV`,
`token = example.test/cb?x=1 NV`, `token = a=b NV NV2` (both tails
survive). Verified directly: `_backstop_masks("token = a=b NV")`
returns `[(0, 11), (8, 11)]` — the mask ends at the inner
assignment's end — and `_export_backstop` on the raw text returns
`[redacted-path] NV`; the span-tracked marker's proven extent then
leaves the spaced tail outside every later pass. Controls mask
whole: plain first words (`token = correct NV`), public inner
assignments (`password = page=2 NV`, `token = lang=en NV` — the
public gate failure unions over the tail), `abc==` (padding chain),
`a;b`, `a,b`, `a/b`, `a->b`, JSON/array operands, and quoted values
with spaced tails (`token = "a" NV` masks whole). The documented
contract reads the "full extent of spaced and quoted credential
operands" and ends a spaced bare value at "a following assignment
head, comment, unindented newline, or structural closer"; a
completed inner assignment at the value's start is none of those
boundaries for the words that follow it, and a passphrase whose
first word contains `=` (`password = abc=def NV`) is an ordinary
shape. This is the 04g F4 defect class — value extent not
established before masking — surviving for structured operands.

**Family L2 — tight-split bound fails open when crossing is
refused.** `_MAX_NAME_TARGET_LENGTH` is 15. In spaced form, a
credential name followed by a colon stop, a benign segment of 15+
normalized characters whose head carries no credential-suffix
prefix, and a spaced operator exports verbatim:
`verifier : zzzzzzzzzzzzzzz = NV`, `api_key : production-eu-west = NV`,
`password : correct-horse-battery = NV`,
`token : abcdefghijklmnop = NV`, `secret : staging-environment = NV`,
`api_key : eu-west-1-production = NV`, `t o k e n : zzzzzzzzzzzzzzz = NV`,
and colon-final variants. Verified directly:
`_backstop_masks` on the spaced form returns `[]`, while the
unspaced `verifier:zzzzzzzzzzzzzzz=NV` masks whole. Mechanism:
`_can_cross_name_stop` refuses the colon crossing once the joined
segment reaches 15 without suffix evidence, and the fail-closed
exhaustion rule in `_scan_name_left` requires `crossed_stop` — a
stop actually crossed — so refusal, the exact exhaustion case the
builder claimed masks, resolves to no mask; the cue scan also
fails in the space-separated form (the tab-spaced form masks,
because tabs are removed as soft whitespace). Controls mask: 14-char
segments (bound not reached), suffix-evidence heads
(`enzzzzzzzzzzzzz`), unspaced and tab-spaced forms, and the
URL-field placement. The shape is ordinary config formatting
(`api_key : production-eu-west = …`), and a benign value under the
same shape (`verifier : zzzzzzzzzzzzzzz = paris`) is preserved
today, so closing L2 by failing closed on refused crossings costs
that preservation — the documented privacy-safe direction.

### 4. What held

- **Cap-free collection:** paren qualifiers ×5/10/25/50, comma and
  semicolon qualifiers ×10/25, bracket qualifiers ×10, mixed
  qualifier kinds, credential words inside qualifiers, 11–12-piece
  name splits (hyphen, Cc, tag, dot), spaced-letter cue joins
  including 11-letter and operator-less forms, 20-operand spaced
  values and 20-link comma chains, scheme qualifiers ×5/10 — all
  mask. No cap was found in operand collection.
- **Markup views:** nested tags splitting a name, tags with
  `=`-bearing attributes, credential assignments inside attributes,
  entity-ampersand attributes, markdown links, images,
  reference-style links and reference definitions, comments before,
  inside and after values, CDATA-ish text, entity-encoded tags,
  markdown tables (including a header row), blockquotes, code
  fences, inline code, `<pre>` spaced values, unclosed and
  space-padded tags, SVG `xlink:href`, bold names, fully
  entity-encoded names — all mask.
- **Value extent (outside L1):** quoted values with attached and
  spaced suffixes, bracket/paren endings, literal marker text in
  input (attached, spaced, mid-value — marker tails mask),
  benign assignments mid-value (`token = correct page=2 NV` masks
  whole), indented continuations with tabs and mixed indentation,
  unterminated quotes, 7-deep nested assignments — all mask.
- **Authorization records:** lowercase and scheme-less forms, tabs,
  tab-folded headers, two records in one field, JSON members,
  `Proxy-Authorization`, Digest attributes after `response`,
  4-attribute custom records, records folded after a comma onto
  unindented and indented lines, equals form — all mask through
  the last attribute regardless of scheme.
- **Remaining bounds:** 4-round encoded separators and names mask
  in both layers (residual encodings fail closed as claimed);
  12- and 15-char pair names in URLs mask their values while the
  names are retained as documented, and 12-char bare flags mask
  whole; operator-pending newline cases all mask
  (`token =\nNV`, `token\n= NV`, `token=\nNV`, `token:\nNV`).
- **Preservation:** KEEP 20/20 byte-preserved (times, ratios,
  `page: 2`, `note: see appendix`, port URLs, `from: alice`,
  IPv6, benign JSON, `q: paris`, `score = 3`, `my token is valid`,
  `the tokenizer is fast`, `the bearer fund grows`, table times,
  allowlisted URLs); documented masks hold (`{"page": 2 extra}`,
  `q: a/b`, `from:C:value`); mask expansion is segment-bounded
  (`page=2 token=NV page=3` → `page=2 [redacted-path] page=3`;
  a single assignment in a ~900-char benign field masks only its
  segment) — the 04g whole-field over-redaction is fixed.

### 5. Borderline classification

Classification follows the Astra judgment (§7), with re-confirmer
notes:

- **Blockers (Astra (a)):** L1 and L2.
- **Acceptable only if documented (Astra (b)):** blank-line
  continuations (`token = correct\n\n NV` and indented-blank
  variants leak their tails; immediate indented continuations fold
  and operator-pending cases mask, so the boundary is defensible
  once the documentation states whether a blank line terminates a
  continuation — it currently does not); Authorization-prose
  over-redaction (`the Authorization: header is required` →
  `the [redacted-path]`, `Authorization: see the docs` masks
  whole — record consumption applied to prose, privacy-safe and
  segment-bounded); `Token 2024 report` → `[redacted-path] report`
  (scheme word plus numeric operand masks, where the documentation
  promises only that plain lowercase prose operands survive — a
  minor preservation deviation, now segment-bounded rather than
  whole-field as in 04g).
- **Documented residuals, behaving as documented:** the
  unindented-newline boundary after a started spaced value
  (`token = correct\nNV`, CRLF and `NV page=2` variants leak the
  tail as documented; the arguably-still-assignment cases — value
  on the next line after name+operator with no value started — all
  mask, so the residual is accepted); substring-free prose pair
  names (`Ab3dEf7Gh9Jk=NV` in a label exports verbatim; the same
  name in a URL masks by default-deny); `key: value` and `a:b:c:d`
  mask under the credential-substring and opaque bare-colon rules.

### 6. Residual honesty, preservation, performance

Residual honesty holds except where L1/L2 contradict positive
claims: "reads the full extent of spaced and quoted credential
operands" (L1) and the builder's tight-split claim that exhaustion
without recognition masks (L2; the data contract does not state
the bound, but the 04h claim does). The `from:C:value` change is
documented in both `DATA_CONTRACT.md` and `KNOWN_LIMITATIONS.md`
and matches behavior everywhere probed. The blank-line boundary
and the `Token 2024` numeric-operand mask are doc/behavior gaps
of class (b), recorded in §5.

Performance (`confirm04h_supplement2.txt`): 200KB pathological
fields sanitize in 0.5–11s (separator runs 10.95s at 200KB,
scaling linearly 2.67s/5.45s/10.95s at 50/100/200KB; assignment-
dense 3.5s; tag-dense 3.8s; entity-dense 5.8s; bracket nesting
0.6s; qualifier-deep 1.3s; 40k-word value continuation 2.1s). No
quadratic blowup and no >30s realistic field; no performance
finding stands. The L1/L2 shapes at 200KB repetition leak as in
§3 (recorded in the perf run), confirming the families are not
size-dependent.

### 7. Astra judgment (Codex gpt-6.3-astra)

The 04h claims and the full probe results were sent to
gpt-6.3-astra (`confirm04h_astra_prompt.txt` /
`confirm04h_astra_response.txt`; attempt 1 succeeded). Astra's
verdict: **NOT CLOSED** — "04h has two blocking findings"; the
original P2 is closed on the supplied evidence, but "L1
contradicts the documented full spaced-value extent guarantee" and
"L2 contradicts the claimed fail-closed exhaustion guarantee", so
the 04h structural closure is rejected. Classification: L1 (a),
L2 (a), blank-line continuation (b), unindented-newline residual
(b), `from:C:value` change (b), Authorization-prose over-redaction
(b). Minimal closure per Astra: demonstrate compliance with the
documented full-value masking guarantee for L1, and that
recognition-budget exhaustion consistently satisfies the
fail-closed guarantee for L2, with both families passing regression
testing alongside the existing confidentiality and preservation
corpora. The re-confirmer concurs, with the structural forms: for
L1, a spaced value's extent must not terminate at a completed
inner assignment or URL operand — the extent ends only at the
documented boundaries (following assignment head that is not part
of the value's first operand chain, comment, unindented newline,
structural closer), established on the raw text before any marker
is inserted; for L2, a refused stop-crossing at the tight-split
bound must fail closed exactly as an exhausted crossing does (or
collection must continue past the stop), in spaced and glued views
alike.

### 8. Re-confirmer's conclusion

FIX-R1-04h sustains most of its claim: the 04f/04g families stay
closed, operand collection is genuinely cap-free at the depths
probed, markup and Authorization handling are scheme- and
form-independent, the numeric bounds fail closed, and preservation
is segment-bounded with perfect KEEP results. The residual defect
is that two boundaries still fail open: a spaced value extent that
terminates at a structured first operand (inner assignment or
URL), letting spaced tails survive — the 04g F4 class in a new
trigger — and a tight-split bound whose fail-closed rule fires
only when a stop was crossed, not when crossing is refused, so
ordinary spaced config shapes (`api_key : production-eu-west = NV`)
export verbatim. Until value extents are established across
structured operands and refused crossings fail closed, exported
reports can still carry live credentials in ordinary assignment
shapes, outside the documented residuals.

**FIX-R1-04: NOT CLOSED**

## Re-confirmation (04i) — after FIX-R1-04i (commit `c23c04b`, merge `5b8ea6f`)

Independent confirmer, round 9 of the FIX-R1-04 loop. Evidence:
`r1-fix-evidence/confirm04i_*` (probes, supplement, perf, Astra
prompt/response, rerun corpora). Fake neutral values only
(NV=`Zx9Qw8Er7Ty6Ui5`, NV2=`Qw8Er7Ty6Ui5Zx9`).

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

04i closes the two 04h blockers (L1 structured-operand extents, L2
spaced tight-split bound) and sustains every prior corpus, but one
novel leak family outside the documented residuals remains: a bare
auth scheme whose first operand is an ordinary word never starts its
mask scan, so a later opaque operand in the same segment exports
verbatim. This contradicts the builder's own extent claim (scheme
masks "extend to the last structured/opaque operand"; "a later
opaque operand still masks").

### 1. Suite and prior corpora

- Full suite re-run on `5b8ea6f`: **3906 passed** (49.3s), matching
  the builder claim.
- 04f/04g/04h confirmer corpora re-run against 04i code
  (`confirm04i_rerun04*`): **0 leaks** in every CRED/DOCMASK set
  (04f 203+71, 04g 190+38, 04h 136+56+12). The 04h L1/L2 leak shapes
  now mask (34 supplement diffs, all leak→mask).
- KEEP characterization: exactly one KEEP change across all corpora —
  04f k09 `from:C:value` now masks. The builder pins this as
  documented behavior (04i test `f-from-c` DOCMASK; public value
  with an inner assignment fails the strict gate, audit termination
  class 5). Privacy-safe direction; not a preservation breach.
  r13/r14 (`verifier : zzz… = paris`, `note : zzz… = paris`) now
  over-mask by bound-exhaustion design, as the task brief stated;
  all other exported diffs are leak→mask or reduced over-masking
  (prose prefixes preserved, e.g. `my token is …`, `Server=x;…`).
- Builder self-probe reproduced: 85/86 masked, sole leak the
  documented `token = correct #x NV` comment residual.
  Fail-before file on disk lists 88 FAILED lines (builder brief said
  104; the 16-line discrepancy is in the builder's count, not in
  behavior — every listed failure now passes in the 3906 suite).

### 2. Novel probes

174 probe records (127 main + 47 supplement) through the real export
path (label/source_name/methodology_url/warnings/failure-echo +
benchmark/fx_fixing/calendar_id) with independent decode-view
self-check on exported JSON. Novelty: 129/174 shapes absent from all
prior `confirm04*`/`fix04*` evidence and `tests/` by 40-char key;
**every leaking shape is exact-match novel** against that corpus.

Attacked all 10 extent-termination classes and the new positive
proofs. Held: structural closers (spaced/nested/mismatched/JSON/
glued tails mask; builder's cue-scan claim for `token = abc} NV`
verified in label and all placements), public/credential head
boundaries (encoded heads `tok%65n=`, `tok&#101;n=` mask; public
heads' spaced tails mask via their own gate), unknown peer heads at
every gap kind, glued operands (`;`/`,`/`&`/quote/paren/URL glue
mask), L2 proofs (peer-gap splits `tok&en=`, `api;key=` mask or
default-deny; chains 13–16 mask; IPv6 literals preserved while
`token: 1:2:3:4:5:6:7:8 NV` masks; zero-segment stop runs cross;
mixed space/tab chains mask), pending values (blank-line and
inner-assignment absorption mask), and 8 gate-audit spot checks
(proven-empty, marker-tail trim, marker-clean, cue `://`, cue
quoted, cue path, public numeric gate, pending/blank-line fold) —
all matched the audit claims.

Leaks by family:

- **Family A — scheme plain-first (BLOCKER).** `Basic correct NV`,
  `Bearer the NV`, `Token abc NV`, `Negotiate/Digest/ApiKey
  correct NV`, lowercase `basic correct NV`, `Basic correct horse
  battery NV`, indented continuation `Bearer correct\n  NV`,
  `Basic (a) correct NV` (scheme masked, tail leaks) export NV
  verbatim in label, source_name, methodology_url, warnings, and
  failure reports. Controls mask: opaque-first (`Basic NV extra
  NV2`), numeric-first (`Basic 2024 NV`), quoted-first, structured
  operand (`Basic correct a=b NV`), and the Authorization-record
  path (`Authorization: Basic correct NV`). Mechanism: the scheme
  scan classifies a plain first operand as prose and returns
  without scanning past it; `_extend_value_extent`'s
  scan-past-ordinary-words behavior only engages after a
  structured/opaque start. This contradicts extent-audit class 8
  and the gate-audit scheme-tail row, and no documented residual
  covers an opaque operand later in a scheme segment. (a) blocker.
- **Family B — comment word + opaque tail (documented residual).**
  `token = correct #x NV` (builder-pinned), plus `# x NV`,
  `#note NV`, `#xy NV`, password form leak the tail; `# NV`
  directly masks and assignments inside comments mask. Same
  mechanism as the pinned shape (whitespace-then-`#` termination,
  class 6): the tail is comment text under the documented grammar.
  Acceptable as a documented residual, though the residual is
  broader than the single pinned shape and should be stated as a
  class. (b).
- **Family C — opaque value under allowlisted public names
  (documented residual).** `lang=NV`, `q=NV`, `sort=NV`, `state=NV`,
  `hash=NV`, `dataset=NV` survive in text fields and URLs;
  numeric names (`page=NV`, `year=NV`) mask. The strict gate has
  no opacity test for non-numeric names. This is the long-standing
  "allowlisted plain scalars" residual (R4), accepted in prior
  rounds for state/hash/code_challenge/client_id; 04i does not
  widen it. Recorded as residual risk, not a 04i blocker. (b).
- **Family D — attached-scalar tail retention (documented
  residual).** `token=abc NV`, `password=abc NV`, `token =abc NV`,
  `token:abc NV` keep NV as prose (termination class 7, preserved
  04h boundary); attached wrapped `token=(abc) NV` masks. A decoy
  scalar plus real credential as second word survives, but the
  boundary is explicit in the builder audit and prior rounds. (b).

### 3. Preservation and performance

Preserved byte-for-byte: `contract.json: missing metadata:
currency`, IPv6 literals (`2001:db8:…`, `[::1]:8080`), times,
`the basic plan includes support`, `the Token economy grows`,
benign multi-assignment and JSON, clean URLs, markdown/code prose.
`Token 2024 report` exports `[redacted-path] report` as documented.
Perf: confirmer probes linear on doublings (zero-stop 100K→200K
chars 0.95s→1.93s; qualifier-newline 0.83s→1.79s); 200KB fields
0.5–3.3s except head-dense repetition 18.4s (builder perf script
reproduced at 1.0–10.2s, same order; builder's ≤8.2s bound is
machine-variance-close). No quadratic blowup; no perf finding.

### 4. Astra judgment

Codex `gpt-6.3-astra` (codex-0.177.3, explicit --model) returned
**NOT CLOSED**: Family A (a) blocker — "contradicts the builder's
stated masking guarantee… sufficient to withhold closure";
Families B/C/D (b) documented residuals under the supplied
acceptance criteria. Minimal remediation: bring bare auth-scheme
handling into compliance with the documented extent guarantee with
regression coverage across export surfaces.

### 5. Re-confirmer's conclusion

04i is a substantial structural improvement: one extent loop, L1
and L2 genuinely closed, all prior corpora clean, preservation
contract intact apart from one documented over-mask. Closure
criterion (ii) fails on Family A alone: a novel, exact-match-new
leak family outside every documented residual, reachable in
ordinary scheme shapes (`Bearer the <opaque>`), present on every
export surface. The fix direction is narrow — the scheme scan must
scan past ordinary first operands to the last structured/opaque
operand in the segment, as its own audit already claims — but
until it does, **FIX-R1-04: NOT CLOSED**.

## Re-confirmation (04j) — after FIX-R1-04j (commit `00085bf`, merge `60781cc`)

Independent confirmer, round 10 of the FIX-R1-04 loop. Evidence:
`r1-fix-evidence/confirm04j_*` (probes, rerun summary, novelty, perf,
Astra prompt/response). Fake neutral values only
(NV=`Zx9Qw8Er7Ty6Ui5`, NV2=`Qw8Er7Ty6Ui5Zx9`, SV=`x9y8z7w6`).

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

04j closes the 04i blocker (scheme plain-first) completely and the
scheme side now generalizes under adversarial probing, but the same
first-operand short-circuit class survives in the credential-cue
scan: a no-operator cue whose first operand is structured/opaque
(capitalized, numeric, dotted, or opaque) masks only that operand
and leaks a later opaque tail, and a plain word followed by an
ASCII-quoted operand breaks the cue scan entirely. A third family
(attached quoted wrapped operands) contradicts the documented
wrapped-operand guarantee and the 04j audit's PROVEN claim. All
three contradict the documented contract and sit outside every
documented residual.

### 1. Suite and prior corpora

- Full suite re-run on `60781cc`: **4186 passed** (46.8s), matching
  the builder claim. The 14 audit-cited 04j test functions re-run
  separately: 106 passed.
- 04f–04i confirmer corpora re-run against 04j code
  (`confirm04j_rerun_summary.json`): 04f 203+71, 04g 190+37 (1
  difference-value record skipped), 04h 136+56, 04i 95+25
  CRED/DOCMASK records — **0 new leaks**. The only leaking records
  are the 5 that leaked identically in 04i and belong to documented
  residuals B/C/D (`g-public-gate2` lang=NV, `v05` token =abc NV,
  `sx02` #x placements). The 04i Family A shapes now mask
  (04i supplement: 15 exported-form changes, leak→mask).
- KEEP characterization: exactly one KEEP diff across all corpora —
  the previously documented 04f k09 `from:C:value` → masked. All
  other exported diffs are leak→mask or reduced over-masking.
- Builder fail-before file lists 74 FAILED lines, consistent with
  the brief (23 Family A + audit finds).

### 2. Novel probes

165 probe records (128 CRED, 13 DOCMASK, 13 KEEP, 6 RESIDUAL,
5 DOCCHECK) through the real export path
(label/source_name/methodology_url/warnings/failure-echo +
benchmark/fx_fixing/calendar_id) with independent decode-view
self-check on exported JSON. Novelty: 139/165 shapes absent from
`tests/` and all prior `confirm04*`/`fix04*` evidence by 40-char
key; **every Family E/F leaking shape is exact-match novel**
(targeted greps for `password Correct`, `password 2024`,
`secret Correct`, `api_key 2024`: zero hits). Family Q's shape
`token="abc" NV` was pinned as expected-leak by a prior builder
test; its status as a finding rests on the 04j docs/audit claim,
below.

Scheme side held under every attack: ordinary/structured boundary
(apostrophe, hyphenated, trailing `,`/`;`/`:` punctuation, single
letters, Cyrillic/Greek/CJK plain words, CamelCase, underscore,
dot-edge and bare-dot operands, 12-plain-word runs, credential-
fragment words, emoji operand), delimiter-first (`Basic: NV`,
`Basic=NV`, `Basic (NV)`, `Basic "NV"`, `Basic — NV`,
`Basic / NV`, `Basic,; NV`, pipe/`?`/dots/unterminated-quote),
suffix-cache stress (reversed scheme order, qualifier-pending
second schemes, assignment-shared suffixes, triple repeats,
indented second scheme), qualifiers, marker/public-head/
Authorization-record around-probes — all mask; plain-only
preservation matches the documented contract byte-for-byte
(0 KEEP failures), including `the basic plan is active`,
`Basic correct horse battery staple`, `my token is valid`,
`the password is correct`, hyphenated/apostrophe/underscore
plain-only forms. Numeric and CamelCase masking (`Token 2024
report` → `[redacted-path] report`, `Basic 2024 annual report`,
`Basic January 2024 report`, `Basic CorrectHorse battery`) matches
the documented structured definition.

Leaks by family (36 CRED/DOCMASK leaks, all in E/F/Q incl.
placements):

- **Family E — cue structured-first tail (BLOCKER).**
  `password Correct NV`, `password 2024 NV`, `password SV NV`,
  `password NV NV2`, `password a1 NV`, `password a.b NV`,
  `secret Correct NV`, `api_key 2024 NV`, `password Correct horse
  NV`, `password 2024 report NV`, `my password Correct NV`,
  `password Correct\n  NV` export the tail NV verbatim in label,
  source_name, methodology_url, warnings, failure reports,
  benchmark, fx_fixing, and calendar_id. Controls mask: plain
  first (`password correct NV`, the 04j fix), plain-then-structured
  (`password correct Correct NV`), structured separators
  (`password\tCorrect NV`, `password, Correct NV`), operator forms
  (`password: Correct NV`), spaced assignments, and scheme cues
  (`token Valid NV`, saved by the scheme scan). Mechanism: the cue
  no-operator branch masks a single token when the first operand
  is opaque (digit/mixed-case/dot) under a plain-space separator,
  without extending to later opaque operands; 04j extended only
  the plain-first branch. The audit marks this site FIXED citing
  13 test shapes, all plain-first — the claim does not generalize
  to structured first operands. Docs require cue masks to scan to
  the last structured/opaque operand and state a cue segment
  containing a later opaque operand masks. (a) blocker.
- **Family F — cue plain-then-quoted (BLOCKER).**
  `password correct "NV"`, `password correct 'NV'`,
  `password correct "horse" NV`, `password "correct horse" NV`
  export verbatim, nothing masked, on every placement. Controls
  mask: quoted opaque directly after the cue (`password "NV"`),
  operator forms (`password: correct "NV"`), bracket/brace/angle/
  curly-quote wrapped tails, scheme form (`Basic correct "NV"`).
  Mechanism: a quote in the gap before the quoted token breaks
  the cue scan's last-opaque chain; the operator branch's
  quoted-operand deferral is compensated by the assignment scan,
  the no-operator branch has no compensation. Docs exclude
  quoted/wrapped structured operands from plain-only, so these
  segments are not plain-only. (a) blocker.
- **Family Q — attached quoted wrapped tail (BLOCKER).**
  `token="abc" NV`, `token='abc' NV`, `password="abc" NV`,
  `token="correct horse" NV`, `token:"abc" NV` export
  `[redacted-path] NV`; attached paren/bracket/brace/angle forms
  mask the tail. Docs state "attached wrapped operands still
  extend and mask" and the 04j audit marks the site PROVEN
  ("spaced tails after attached wrapped operands mask in the full
  export") citing only paren/bracket/JSON records — the cited
  evidence never exercises quote-wrapped operands, and a prior
  builder test pins the leak as expected behavior. Behavior,
  docs, audit claim, and test pin disagree for quotes
  specifically. (a) blocker.
- **Documented residuals, behaving as documented (b):** B comment
  tail, C allowlisted opaque values, D attached-scalar tails
  (incl. `password=Correct NV`), structural closers
  (`Basic correct} NV`), unindented newline, slash-attached scheme
  word `Basic/NV` (builder-stated bare-path skip; spaced
  `Basic / NV` masks), and the lowercase-only opacity threshold
  (`Basic zxqwzxqwzxqwzxqw` preserved — ordinary under the
  documented digit/mixed/dot definition).

### 3. Audit spot-checks, preservation, performance

14 audit-cited test functions re-run: 106 passed. Around-probes
per site: scheme plain-first, delimiter-first, cue-operator
scheme branch, suffix-cache, marker-clean, public gate,
qualifier loop, scheme-word combine, Authorization record, cue
`://`, direct-value fallback, and the D guard all generalize.
Three sites do not: cue no-operator (Family E/F — cited shapes
are all plain-first), cue quoted-operand skip (PROVEN only for
the operator branch; no-operator quoted tails leak, Family F),
and attached wrapped early return (cited records cover
paren/bracket/JSON only; quotes leak, Family Q). A cited test
that does not exercise its claim's full scope is recorded as a
finding for each.

Preservation matches the documented contract: 0 KEEP failures;
plain-only definition (ordinary = no digit/mixed-case/dot/
quoted-or-wrapped/assignment/marker; numerics structured) behaves
as documented, including date/CamelCase over-masking in the
privacy-safe direction. One over-redaction observation:
operator-cue masks sweep trailing ordinary prose
(`password: correct NV report`, `token: Basic correct NV
report` fully mask) where no-operator cue and scheme masks
preserve it; docs permit ordinary words sharing a masked extent
to redact, so this is not a preservation breach. Perf: linear
on doublings (scheme-plain 52K→105K→210K chars 0.77s→1.39s→1.96s;
cue-plain 0.40s→0.85s→2.34s; long plain runs, cache stress,
scheme-dense all ~2× per doubling; head-dense 200K 20.9s, same
order as 04i's pre-existing 18.4s). No quadratic blowup; no perf
finding. (Cue-cap and quoted-dense perf cases leak NV at scale,
consistent with Families E/F, not a perf defect.)

### 4. Astra judgment

Codex `gpt-6.3-astra` (codex-0.177.3, explicit --model) returned
**NOT CLOSED**: Families E, F, Q each (a) blocker — E contradicts
the documented cue-extent guarantee (attached-scalar exception
does not apply), F violates the plain-only contract's explicit
exclusion of quoted structured operands, Q's published
wrapped-operand guarantee overrides the historical expected-leak
test pin; observations (1) lowercase-only threshold and (2)
slash-attached skip (b) documented residuals, (3) operator-cue
trailing-prose sweep (c) out of scope (permitted over-redaction).
Plain-only definition judged consistent with the documented
contract. Minimal remediation: enforce the cue-extent guarantee
for structured first operands, protect quoted structured
operands in no-operator cue segments, and reconcile
implementation/test/docs/audit for attached wrapped operands.

### 5. Re-confirmer's conclusion

04j fully closes the 04i scheme plain-first blocker — the scheme
scan, delimiter retry, suffix-cache fix, and plain-only contract
all survive adversarial probing, and every prior corpus stays
clean. Closure criteria (ii) and (iv) fail: the cue scan retains
the same first-operand short-circuit class in two forms
(structured first operands, quoted operands after plain words),
each leaking live-credential-shaped tails on every export
surface outside every documented residual, and the attached-
wrapped claim is contradicted for quote-wrapped operands. The
fix direction is narrow — bring the cue no-operator branch to
the same last-structured/opaque extent rule the scheme scan now
follows, including quoted operands, and reconcile the wrapped-
operand guarantee — but until it does, **FIX-R1-04: NOT CLOSED**.

## Re-confirmation (04k) — after FIX-R1-04k (commit `31c4a54`, merge `9f8173f`)

Independent confirmer, round 11 of the FIX-R1-04 loop. Evidence:
`r1-fix-evidence/confirm04k_*` (probes, supplement, rerun summary,
novelty, perf, Astra prompt/response). Fake neutral values only
(NV=`Zx9Qw8Er7Ty6Ui5`, NV2=`Qw8Er7Ty6Ui5Zx9`, SV=`x9y8z7w6`).

### Re-confirmation verdict

**FIX-R1-04: NOT CLOSED**

04k closes all three 04j blockers (Families E, F, Q) completely:
the unified extent rule generalizes under adversarial probing
across cross-closer cue segments, the full quoted-operand space,
glued views, suffix-cache mode permutations, path-context cues,
and the audit matrix's around-probes. One novel leak family
remains: a no-operator credential cue whose first operand is a
`://` URL defers the whole cue segment to the URL layer, so a
spaced opaque operand after the URL reference — outside the
reference itself — exports verbatim on every export surface. The
documented cue-extent guarantee covers that operand, no
documented residual does, and the audit's PROVEN claim for the
`://` skip cites only operator forms.

### 1. Suite and prior corpora

- Full suite re-run on `9f8173f`: **5186 passed** (73.7s),
  matching the builder claim. Builder fail-before file lists 175
  FAILED lines (175 failed / 691 passed on `60781cc`), consistent
  with the brief.
- 04f–04j confirmer corpora re-run against 04k code
  (`confirm04k_rerun_summary.json`): 04f 203+71, 04g 190+37 (1
  difference-value record skipped), 04h 136+56, 04i 95+25, 04j
  141 CRED/DOCMASK records — **0 new leaks**. The only leaking
  records are the same documented residuals as the 04j re-run
  (`g-public-gate2` lang=NV (C), `v05` token =abc NV (D), `sx02`
  #x placements (B)). The 04j Family E/F/Q shapes now mask
  (confirm04j corpus: 0 changed exported forms vs the builder's
  04k re-run, 0 leaks).
- KEEP characterization: exactly one KEEP diff across all corpora
  — the previously documented 04f k09 `from:C:value` → masked.

### 2. Novel probes

203 probe records (150 CRED/DOCMASK) through the real export
path (label/source_name/methodology_url/warnings/failure-echo +
benchmark/fx_fixing/calendar_id) with independent decode-view
self-check on exported JSON. Novelty: 168/203 shapes absent from
`tests/` and all prior `confirm04*`/`fix04*` evidence by 40-char
key; **every Family U core shape is exact-match novel** (targeted
greps for `password https://x.test/ NV`, `secret
https://x.test/ NV`, `password ftp://x.test/ NV`: zero hits).

The unified rule held under every other attack: cross-closers
(`password [correct) NV`, closer-first, nested/mismatched
closers, closers inside quoted content, operator and
structured-separator cue forms all mask; scheme closers keep the
documented class-3 boundary), quoted operands (empty
single/double, plain-content quotes keep the scan going to a
later opaque, curly/backtick/guillemet quotes, unterminated and
escaped quotes, quotes spanning indented and unindented
newlines, nested and glued quotes, attached empty quotes
`token="" NV`), the two `_token_chain_end` sites (path-context
cues mask structured later segments and assignment-shaped
segments; glued views — format-char-dense cue names and plain
words, markup-split/wrapped names and opaques, entity- and
percent-encoded separators — never undershoot the original-text
extent), suffix cache (scheme/cue/assignment/record suffix
sharing in both orders; closer-flag separation verified —
`Basic correct) NV password correct) NV2` and its reverse both
mask the cue tail), started-value boundaries (`Basic: foo=NV
report` exports `Basic: [redacted-path]` exactly as documented;
`token;NV report`, `token,NV report`, marker and record extents
sweep trailing prose per the started-value rule; no-operator
controls preserve it), angle bounds (spaced angle operands stop
at the operand and preserve prose; attached angle sweeps the
segment, the documented markup-view over-redaction), and audit
around-probes (marker at middle, assignment-shaped last operands
with quotes, dot-bearing quoted operands, qualifier-loop opaque
groups, assigned unknown/public heads, delimiter chains,
public-gate full-extent judging).

Leaks by family (16 CRED leaks, all in Family U incl.
placements; 0 leaks in the main probe set):

- **Family U — no-operator cue URL-first spaced tail
  (BLOCKER).** `password https://x.test/ NV`, `password
  https://x.test/ correct NV`, `password https://x.test/ NV
  report`, `secret https://x.test/ NV`, `password
  ftp://x.test/ NV` (exports `[redacted-path] NV`), `password
  https://x.test/path NV`, `password https://x.test/?a=1 NV`,
  `password https://x.test/ NV2 NV`, `password https://x.test/
  "NV"`, `password https://x.test/ Correct NV`, and `password
  correct https://x.test/ NV` export the tail NV verbatim in
  label, source_name, methodology_url, warnings, failure
  reports, benchmark, and fx_fixing. Controls mask: operator
  form (`password: https://x.test/ NV`), scheme cues (`token
  https://x.test/ NV`, `Basic https://x.test/ NV`), opaque
  before the URL (`password NV https://x.test/`, the builder's
  fix-4 shape), scheme-less host (`password www.x.test NV`),
  relative path (`password /x/y NV`), and URL parameters
  (`password https://x.test/?token=NV`). Mechanism: the cue
  no-operator branch's `://` skip defers the entire cue segment
  to the URL layer, which sanitizes only the reference token; a
  spaced opaque operand after the reference lies outside the
  reference and is never scanned by any layer (bare opaque
  tokens without a cue are preserved by design, but here the
  cue segment contains a later opaque operand). Docs require
  cue masks to scan to the last structured/opaque operand and
  state a cue segment containing a later opaque operand masks;
  the spaced-value rule likewise provides that a URL at the
  start of a value does not end the extent. The audit marks the
  `://` skip PROVEN citing `test_site_cue_url_skip`, whose
  shapes are all operator forms — the claim does not generalize
  to the no-operator branch. (a) blocker.
- **Documented residuals, behaving as documented (b):** B
  comment tail, C allowlisted opaque values, D attached-scalar
  tails, scheme structural closers (`Basic correct) NV`),
  unindented newline, bare URL path segments (`password
  correct https://x.test/NV` preserved), bare opaque tokens
  without a cue (`hello NV world`, `<NV> report`), and the
  lowercase-only opacity threshold. Path-context cue prose
  (`see /x/password/reset end` → `see [redacted-path]`) matches
  the builder's pinned masking behavior for path-context cues;
  path-like prose without cues masks wholesale (pre-existing
  path redaction, privacy-safe direction).

### 3. Audit spot-checks, preservation, performance

14 audit-cited test functions re-run: 371 passed. Around-probes
per site: cue kind first/middle/last, cue Families E/F shapes,
attached wrapped, qualifier loop, suffix cache, marker-clean,
path-context cues, delimiter-first, public gate, and operator
quoted matrix all generalize. One site does not: cue `://` skip
(PROVEN only for the operator branch; no-operator URL-first
spaced tails leak, Family U). A cited test that does not
exercise its claim's full scope is recorded as a finding.

Preservation matches the documented contract: plain-only
segments stay prose byte-for-byte (`my token is valid`, `the
password is correct`, `the basic plan is active`, benign quoted
prose, cue segments with plain-content quoted operands);
scheme words mask wrapped operands per the scheme rule (`Basic
"correct horse" battery` → `[redacted-path] battery`) while
cue-only words preserve plain-content quotes (`password
"correct horse"` preserved) — consistent with the documented
scheme rule, at most a documentation-clarity point. Started-
value sweeps and the attached-angle sweep match the documented
over-redaction wording exactly. Perf: linear throughout —
20000-deep nested wrappers 0.60s (8000-deep 0.21s; the
builder's stated deep-nesting residual is not reproduced at
these shapes), wrapper/quote/glued/markup/closer-dense 200KB
fields 2.7–4.5s, no quadratic blowup, no timeout; URL-dense
text leaks at scale, consistent with Family U, not a perf
defect. No perf finding.

### 4. Astra judgment

Codex `gpt-6.3-astra` (codex-0.177.3, explicit --model)
returned **NOT CLOSED**: Family U (a) blocker — "the `://`
deferral does not justify Family U under the stated contract. A
spaced operand outside the URL reference is distinct from
content within that reference. The documented URL residual does
not exempt the remainder of a credential-cue segment";
observations (1) bare path segment (b) documented residual,
(2) path-prose over-redaction (c) out of scope, (3) scheme
wrapped-operand masking (c) out of scope. Started-value and
attached-angle sweeps judged consistent with the documented
contract. Minimal remediation: restore the documented
credential-cue extent guarantee across URL-containing segments,
with evidence that the disclosure is resolved while documented
preservation guarantees remain intact.

### 5. Re-confirmer's conclusion

04k fully closes the 04j blockers — the unified extent rule,
quoted-operand handling, cross-closer cue segments, glued and
path-context token-chain sites, and the suffix cache all survive
adversarial probing, every prior corpus stays clean, and
preservation and performance match the documented contract.
Closure criteria (ii) and (iv) fail on Family U alone: the
no-operator cue `://` skip — the one remaining deferral that
hands a whole cue segment to another layer — leaks spaced
opaque tails after URL references on every export surface,
outside every documented residual. The fix direction is narrow
— the `://` skip must not exempt the remainder of the cue
segment: operands after the reference token belong to the cue
extent (or the skip must apply only when nothing structured
follows the reference in the segment, mirroring the builder's
fix-4 blocking rule) — but until it does, **FIX-R1-04: NOT
CLOSED**.

## Re-confirmation (04l) — after FIX-R1-04l (commit `7392385`, merge `db1359f`)

Independent confirmer, round 12 of the FIX-R1-04 loop. Evidence:
`r1-fix-evidence/confirm04l_*` (probes, supplements, rerun summary,
novelty, perf, Astra prompts/responses). Fake neutral values only
(NV=`Zx9Qw8Er7Ty6Ui5`, NV2=`Qw8Er7Ty6Ui5Zx9`, SV=`x9y8z7w6`).

### Re-confirmation verdict

**FIX-R1-04: CONFIRMED CLOSED**

04l closes the 04k blocker (Family U) completely: the cue `://` skip
no longer exempts the segment remainder, and post-reference operands
mask to the last structured/opaque operand before the next reference
or segment boundary under every adversarial composition probed —
multiple references, credential-parameter references, wrappers,
attached references, scheme-as-reference, plus-schemes through
glued views, encoded/markup-split references, and around-probes for
13 deferral-audit sites. No novel leak outside the documented
residuals was found; preservation matches the documented contract
byte-for-byte. One performance finding is recorded separately: a
pre-existing quadratic on single-cue many-reference segments,
present identically on 04k code, with no leak at any size; Astra
classifies it out of scope for the confidentiality P2.

### 1. Suite and prior corpora

- Full suite re-run on `db1359f`: **5583 passed** (79.1s), matching
  the builder claim. The 04l test file re-run separately: 397 passed.
- 04f–04k confirmer corpora re-run against 04l code
  (`confirm04l_rerun_summary.json`): 04f 203+71, 04g 190+37 (1
  difference-value record skipped), 04h 136+56, 04i 95+25, 04j 141,
  04k 128+22 CRED/DOCMASK records — **0 new leaks**. The only
  leaking records are the same documented residuals as the 04k
  re-run (`g-public-gate2` lang=NV (C), `v05` token =abc NV (D),
  `sx02` #x placements (B)). The 04k Family U shapes now mask
  (04k corpora: 16 exported-form changes, leak→mask).
- KEEP characterization: exactly one KEEP diff across all corpora —
  the previously documented 04f k09 `from:C:value` → masked.

### 2. Novel probes

332 probe records (215 CRED, 2 DOCMASK, 3 TAIL, 13 KEEP, 11
RESIDUAL, 88 DOCCHECK) through the real export path
(label/source_name/methodology_url/warnings/failure-echo +
benchmark/fx_fixing/calendar_id) with independent decode-view
self-check on exported JSON. Novelty: 278/332 shapes absent from
`tests/` and all prior `confirm04*`/`fix04*` evidence by 40-char
key; every boundary shape below is exact-match novel (targeted
greps for `password https://x.test/,Zx9`, `foo= https://x.test/ Zx9`,
`https: https://x.test/ Zx9`, `passwd https://x.test/`,
`password myscheme://x.test/`, `password https%3A%2F%2Fx.test/`,
`token =//x.test/`: zero hits).

Reference-operand composition held under every attack: three
references with tails between/after each, adjacent references,
reference at segment start/middle/end, two cues each with
reference+tail, marker between references, tab/blank-line/indented
continuations, closers and empty wrappers around references.
Credential-parameter references compose both layers: sig/token/
matrix/fragment/nested/encoded/smuggled parameters mask in the URL
layer and the spaced tail masks in the cue extent; userinfo+port+
fragment, token-as-username, IPv6/IPv4/trailing-dot/punycode hosts
all mask the tail. Public assignment heads after a reference
(lang=/state=/year=/page= with opaque value, spaced values, colon
forms, peer credential assignments) gate the full post-reference
extent. Wrappers (single/backtick/curly/bracket/nested-paren/
markdown/angle quotes, glued closing quotes, trailing `!`/`?`)
mask. Attached references (`token =https://…`, `token:https://…`,
`token:=https://…`, `token=//x.test/` with parameters,
`token=git+ssh://…`, `api_key=…`) mask as builder-claimed.
Scheme-as-reference (`Basic://…` plain/report/parameter forms,
`secret://…`, `api_key://…`, custom `myscheme://…` after a cue,
`Basic=//x.test/`, `Bearer:=…`) and scheme variants (ssh/redis/
postgres/ldap, mixed-case, uppercase plus-schemes) mask.
Plus-schemes through glued views (git+ssh/svn+ssh/a+b+c, ZW and
markup splits, encoded plus, format-dense plain tails, ZW-split
opaque tails) mask, confirming the glued clamp exception.
Reference-like non-references (`a://b`, bare `://`, `x :// y`,
single-slash, no-host, digit/dash/dot schemes, bad port) mask the
tail through the unified extent rule. Encoded/markup-split
references (full `https%3A%2F%2F`, entity colon, encoded host dot,
ZW/tag splits, NBSP/ideographic/thin-space tails, TAB-in-host,
backslash forms, entity/encoded/markup tails) mask. Novel cue
words (passwd/pwd/client_secret/api-key/auth/secret_key/
access_token), cue after reference, scheme words after references,
Authorization records, arrow operators, 12-plain-word runs, and
glued cue+reference combinations all mask. Placements (fields,
warnings, failure echo, benchmark, fx_fixing, calendar_id,
methodology_url, source_name multi-reference) all mask.

Boundary survivals, each classified (b) documented residual by
Astra (§4):

- **Sub-delim-glued path tails.** `password https://x.test/,NV`
  exports NV verbatim, as do `. - _ ~ ! $ & ' * @ (` glued variants,
  comma mid-segment and double-comma forms; `;`, `+`, `=`, `:`
  glued forms mask, and a spaced tail after a glued segment masks
  (`password https://x.test/,NV NV2 report` → NV kept, NV2
  masked). NV sits inside the reference token as a bare path
  segment — the same documented residual as the pinned
  `password https://x.test/NV` and the ZW-glued path segment;
  comma is not an inspected path separator in the documented
  grammar (equals-shaped, `;` matrix, and colon assignments are).
- **methodology_url joined/bare forms.** `https://x.test/ NV` in
  methodology_url exports `https://x.test/NV` (joined into a bare
  path segment); `https://x.test/?sig=NV NV2` exports
  `https://x.test/?[redacted-path] NV2`, identical to the label
  form without a cue; with a cue both mask. Joined forms land in
  the bare-path residual; the spaced NV2 is a bare opaque without
  a cue, preserved by design in every field.
- **Unknown / scheme-name heads.** `foo= https://x.test/ NV` →
  `[redacted-path] NV` (merge-mask, tail survives);
  `license_grant= https://x.test/ NV` likewise; `foo:
  https://x.test/ NV` and `https: https://x.test/ NV` fully
  preserved. Controls `lang= https://x.test/ NV` (public gate)
  and `token https://x.test/ NV` mask. Substring-free plain-text
  assignment residual plus the builder's scheme-name-head
  deferral protecting residual D; `token=abc NV` and `Basic:abc
  NV` D controls unchanged.
- **Assignment-carrying references merge.** References without
  assignment structure are byte-identical to URL-layer-only output
  in the cue export (userinfo, plain fragment, IPv6 verified);
  references with assignment structure merge with the cue word
  and mask whole (`password https://x.test/?sig=NV NV2 report` →
  `[redacted-path] [redacted-path] report`). Builder-pinned
  pre-existing token merging; docs describe assignment-split
  merging and permit ordinary words sharing a masked extent to
  redact. Privacy-safe over-redaction, not a preservation breach;
  Astra notes the preservation claim should explicitly
  acknowledge this exception (documentation-clarity point).

Documented residuals B/C/D, bare path segments, unindented
newline, scheme closers, and the ZW-glued path segment behave as
documented after references.

### 3. Audit spot-checks, preservation, performance

13 deferral-audit sites spot-checked with around-probes
(operator × no-operator × operand positions before/between/after
the deferred reference): cue `://` skip, cue-as-scheme,
path-context cue, glued views, marker-clean/peer, scheme
recognized head, scheme unknown head, assignment public gate,
recognized-head boundary, direct-value whole-token (fragment,
semicolon, empty and multi heads inside reference tokens),
authority deferral vs residual D, attached-scalar boundary,
glued clamp exception, scheme delimiter retry, opaque-name
fallthrough, attached wrapped, cue inside reference, nested
recursion, qualifier/slash-attached, methodology_url joined
validation — all generalize; no claim whose tests fail to span
its scope was found. The 04l test file (397 tests) re-runs green.

Preservation matches the documented contract: 0 KEEP failures;
benign plain tails after references stay byte-for-byte
(`password https://x.test/ report`, two-reference plain pieces,
quoted/paren plain after references, marker+plain tails),
URL-only cue segments and benign URL prose are untouched, and
the documented gate sweep (`see https://x.test/?page=2 for
details`) and numeric-structured masking behave as pinned.

Performance: linear on path-cue (n=32000, 160KB, 2.02s),
reference-dense ending at a masking opaque (6000 refs, 7.17s),
reference-parameter dense, many-cues, cue-long, and scheme-run
(200000 chars, 2.52s) shapes, with no leaks at any size.
**Quadratic finding:** a single cue segment with many reference
pieces is quadratic when the segment does not end exactly at a
masking opaque operand — `password (https://a.test/ correct)×n
NV report`: n=250 4.21s / 500 16.65s / 1000 66.57s / 2000 >90s;
plain-only and refs-only variants scale ×3.9–4.2 per doubling.
The identical shape on 04k code is also quadratic (n=1000:
34.97s vs 44.85s on 04l), so the quadratic pre-exists 04l and
was not introduced by the piece logic; builder perf evidence
(repeated cue+reference+NV units) is linear as claimed, and the
single-cue many-reference shape is absent from builder perf
evidence in both rounds. Recorded as a separate performance
finding for follow-up (explicit perf acceptance criterion
recommended); it does not affect redaction correctness.

### 4. Astra judgment

Codex `gpt-6.3-astra` (codex-0.177.3, explicit --model) returned
**CONFIRMED CLOSED**: boundary survivals 1–3 (b) documented
residuals (bare path segment within the reference token;
bare-path/uncued-opaque behavior in methodology_url;
substring-free assignment exclusion with recognized-cue controls
masking), assignment merging (b) acceptable documented behavior
(conservative over-redaction; preservation claim should
explicitly acknowledge the exception), performance quadratic
(c) out of scope for the confidentiality P2 — "Performance does
not block closure of the credential-redaction P2. Retain it as a
separate tracked finding, including the observed runtime
regression." An initial longer Astra prompt declined security
certification while reaching the same perf classification; the
classification-framed follow-up above is the judgment of record
(`confirm04l_astra_prompt2.txt` / `confirm04l_astra_response2.txt`).

### 5. Re-confirmer's conclusion

04l closes Family U by construction — reference tokens are
operands of the cue segment, never exemptions from it — and the
fix generalizes across composition, parameter, wrapper,
attached, scheme, glued, encoded, placement, and audit
around-probes with no novel leak outside the documented
residuals and byte-for-byte preservation of benign tails.
Closure criteria (i)–(iv) pass. The many-reference quadratic is
a pre-existing performance finding to track separately; it
neither leaks nor regresses redaction correctness. The P2
raised by GPT R1 is closed.

**FIX-R1-04: CONFIRMED CLOSED**

## Re-confirmation (04m) — after FIX-R1-04m (commit `98daa8c`, merge `b946c1d`)

Independent confirmer, round 13 of the FIX-R1-04 loop. 04m is the
performance linearization of the 04l-confirmed-closed redaction; the
confirmer's risk focus was equivalence divergence in the new summary
machines and regex rewrites on inputs the builder's fuzz did not
cover. Evidence: `r1-fix-evidence/confirm04m_*` (differential
corpora, runners, results, cap-boundary sweep, probes, perf, Astra
prompts/responses). Fake neutral values only (NV=`Zx9Qw8Er7Ty6Ui5`,
NV2=`Qw8Er7Ty6Ui5Zx9`, SV=`x9y8z7w6`). Pre-change code compared via
a `db1359f` git worktree.

### Re-confirmation verdict

**FIX-R1-04: CONFIRMED CLOSED (04m preserves closure)**

04m is behaviorally identical to `db1359f` across 97,708 independent
differential cases with zero differences, the suite is green at
5587, and the 04l quadratic finding is linearized: criterion shape B
scales at most ×2.41 per doubling from n=250 to n=8000 with
n=2000 at 2.67s, and ten novel adversarial shapes show no quadratic
regrowth. Astra concurs on both the redaction closure and the
performance acceptance criterion.

### 1. Suite

Full suite re-run on `b946c1d`: **5587 passed** (193.4s), matching
the builder claim (5583 + 4 perf tests, no expectation changes).

### 2. Independent differential (db1359f vs b946c1d)

Zero differences in every group:

- **Export level, 8,661 cases** — exported report JSON
  byte-identical: 1,460 confirm04f–04l probe records (shape+field
  extracted from the prior corpora) plus 7,201 generative fuzz cases
  emphasizing the rewritten machinery: markup fragments at every
  position of six credential names; unescape sequences (`\u`, `\x`,
  `%XX`, entities, double-encoded) split at every internal split
  point by 20 separator types; camel segmentation edges (acronym
  runs, digit–letter transitions, Turkish İ/ı, German ß, Greek
  Σ/σ/ς, fullwidth and mathematical-alphanumeric spellings);
  suffix-evidence names (`activat`, `secretariat`, `format`, …);
  glued long runs; same-suffix-different-context families including
  ~128-char memoization-window recurrence after long benign and cue
  prefixes and repeated windows within one field; reference-dense
  segments with opaques at varied positions; field variety
  (label/source_name/methodology_url/benchmark/fx_fixing/
  calendar_id).
- **`_scan_name_left` level, 65,226 cases** — 41,380 constructed
  (prefix × name-soup × separator × glued) cases, 20,920 position
  sweeps (every index of 120 long structured texts, both glued
  values), and 2,926 exception/credential split-name cases. Start,
  spelling, and joined flag identical; the full caller-derived
  (credential, authorization, public) semantics also identical on
  all 41,380 constructed cases. One internal nuance, verified
  harmless: in 34 cases the new spelling-credential field is true
  where a direct credential check on the raw spelling is false; in
  all 34 the joined-segment flag is true in both versions, so the
  caller outcome is unchanged.
- **Primitive rewrites, 19,000+ cases** — 8,000 names across
  `_unescape_name`, `_strip_markup`, `_normalized_name`,
  credential/public name checks, markup spans, parameter
  segmentation, and opacity checks; 4,000 `_credential_join_hit`
  cases; 3,000 `_can_cross_name_stop` cases; 4,000
  `_scan_direct_value` cases; a Unicode character-class sweep
  (0x20–0x3000 plus extras) over `_is_name_char` /
  `_is_backstop_space` — all identical.
- **Summary-cap boundary, 4,820 names** — the 7 credential-name
  exceptions and every credential substring straddling piece
  boundaries at every offset, with lengths around the summary caps
  (max exception 13, max credential substring 15, composition
  window 14+15) — identical.

### 3. Spot masking probes

83 novel shapes through the real export path with decode-view
self-checks (percent-decode ×8, HTML-unescape, tag-strip,
invisible-strip, NFKC): same-suffix-different-context families
(14 prefixes × one suffix, repeated suffixes, window recurrence),
markup/unescape split names, camel/Unicode edges, suffix-evidence
names with and without cues, reference composition with opaques
before/between/after references, quoted/parenthesized/markup
opaques after references, preservation controls, and placements —
all mask as the 04l verdict requires, 0 failures. Five initial
probe-label mismatches were reclassified after byte-identical
`db1359f` comparison showed documented-residual behavior (uncued
bare opaque preservation, substring-free names `toke<b` /
`t%6<b>oken`, and the pinned `?page=2` gate sweep); they are
pre-existing documented behavior, not 04m changes. Novelty: the
boundary shapes are absent from `tests/` and prior confirmer
evidence by targeted grep.

### 4. Performance

Real export path, min of interleaved runs, VM loadavg 1.9–5.4
(`confirm04m_perf_summary.txt`). Criterion shape B
(`password (https://a.test/ correct)×n NV report`): n=250 0.29s /
500 0.58s (×2.02) / 1000 1.24s / 2000 2.67s (×2.15) / 4000 6.23s
(×2.34) / 8000 14.74s (×2.28 on a controlled min-of-7 rerun; the
first 8000 step measured ×2.55 under load). Acceptance met:
≤×2.5 per doubling at every step n=250→8000, n=2000 < 5s. Variants
C/D/I linear to n=8000 (worst ×2.35). The 04l confirmer's linear
shapes stay linear within ~1.3× of `db1359f`. Ten novel adversarial
shapes — many separators with suffix-evidence names, deep markup
nesting in names, reference+cue alternation, quoted-name dense,
escape-dense names, long camel-run names, public-gate dense,
bracket-nested names, glued name chains, parameter references with
plain tails — are all linear (worst doubling ×2.40) with no leaks
at any size. No novel quadratic found.

Documentation: the merging exception (assignment-carrying references
merge-mask whole inside a masked extent; references without
assignment structure byte-identical to the URL layer) is now stated
in `docs/DATA_CONTRACT.md` and `docs/KNOWN_LIMITATIONS.md`, closing
the 04l documentation-clarity point, and the linear-scaling note
matches the confirmer's measurements (2,000 references ≈2.7s,
4,000 ≈6.2s).

### 5. Astra judgment

Codex `gpt-6.3-astra` (codex-0.177.3, explicit --model) returned
**CONFIRMED CLOSED (04m preserves closure)** for the redaction P2 on
the first call, with performance a strict fail solely on the
load-affected ×2.55 step; after the controlled rerun (×2.41 /
×2.28) it returned **CONFIRMED CLOSED — performance acceptance
criterion met**, performance item closed with no outstanding
acceptance criteria (`confirm04m_astra_response.txt`,
`confirm04m_astra_response2.txt`).

### 6. Re-confirmer's conclusion

04m changes how fast the redaction computes, not what it computes:
byte-identical output to the 04l-closed code on every one of
97,708 differential cases, including the composition boundaries
where the summary machines could plausibly diverge, and the
many-reference quadratic is linearized with margin under the
acceptance criterion. The P2 raised by GPT R1 remains closed, and
the separate 04l performance finding is resolved.

**FIX-R1-04: CONFIRMED CLOSED (04m preserves closure)**
