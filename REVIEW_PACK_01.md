# Review Pack 01

## `.streamlit/config.toml`
```
[server]
headless = true
address = "127.0.0.1"

[browser]
gatherUsageStats = false
```


## `README.md`
````
# BasisMatch

BasisMatch compares the declared return definitions of a strategy and a benchmark. Supply two daily return series and their contract to see whether their dividend, tax, fee, currency and date conventions support a comparison. When the supplied components reconcile with the source returns, BasisMatch can express both series on a common basis and show how each adjustment changes the cumulative spread. The app runs locally and includes seven synthetic scenarios.

## Install and run

From the repository root with Python 3.12 on Linux or macOS:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip check
streamlit run src/basismatch/app.py --server.address 127.0.0.1 --server.port 8501
```

Open `http://127.0.0.1:8501` in your browser. For an offline install, use the same pinned requirements with `--no-index --find-links /path/to/wheels` and a local wheel directory containing the pinned versions.

## Synthetic scenarios

| Preset | What it demonstrates | Expected verdict |
|---|---|---|
| [BM-A](examples/BM-A/) | Price return versus gross total return, with dividend evidence | `RECONCILED` |
| [BM-B](examples/BM-B/) | Gross versus net total return, with withholding-tax evidence | `RECONCILED` |
| [BM-C](examples/BM-C/) | Different source currencies with missing FX rates | `MISMATCH_UNRESOLVED` |
| [BM-D](examples/BM-D/) | Gross versus net fees, with fee-drag evidence | `RECONCILED` |
| [BM-E](examples/BM-E/) | Arithmetic source cumulative diagnosed and recomputed geometrically | `MATCH_DECLARED` |
| [BM-F](examples/BM-F/) | Clean control with matching declarations | `MATCH_DECLARED` |
| [BM-G](examples/BM-G/) | Combined dividends, withholding, fees and FX | `RECONCILED` |

### Screenshots

- [Initial view](evidence/screenshots/01_initial.png)
- [BM-C unresolved currency mismatch](evidence/screenshots/02_mismatch_unresolved_BM-C.png)
- [BM-A reconciled dividend basis](evidence/screenshots/03_reconciled_BM-A.png)
- [Stale audit after an input change](evidence/screenshots/04_stale_after_change.png)
- [BM-G reconciled waterfall](evidence/screenshots/05_reconciled_BM-G.png)
- [BM-F declaration-only match](evidence/screenshots/06_match_declared_BM-F.png)

## Input contract

`returns.csv` requires `date`, `series_id` and `period_return`. Optional component columns are `price_return`, `gross_dividend_yield`, `withholding_tax_rate`, `fx_rate_start`, `fx_rate_end` and `fee_drag`. Use decimal fractions for returns, rates and fees. For example, `0.01` = 1%. FX rates are base-currency units per local-currency unit.

`contract.json` declares the target currency and bases and each series' return and fee bases, currency, calendar, valuation cutoff and source. Dates must be unique and increasing within each series, and the two date sets must match. Intake allows up to 20,000 rows per series and 5 MiB per input file. See the [input templates](examples/templates/) and [data contract](docs/DATA_CONTRACT.md).

## Verdicts

| Verdict | Meaning |
|---|---|
| `MATCH_DECLARED` | Declarations agree; upstream truth is not verified. Re-expression to a different target can still require components. |
| `RECONCILED` | Supplied components reproduce source returns within absolute tolerance `1e-10` and support comparison on a common target basis. |
| `MISMATCH_UNRESOLVED` | A basis or alignment difference remains unresolved. The raw gap cannot establish strategy outperformance. |
| `UNKNOWN` | A key declaration is missing or blank, so comparability cannot be decided. |
| `INVALID` | Input structure, numeric values, dates or reconstructable source arithmetic fail validation. |

## Calculation

The formulas follow Project Book §§6.1–6.5. With price return `p`, gross dividend fraction `d`, withholding rate `w` and fee drag `f`:

- Gross total return is `p + d` and net total return is `p + d × (1 − w)`. Price return uses `p`.
- Net-of-fee local return is `r_gross − f`.
- Base-currency return is `(1 + r_local) × FX_end / FX_start − 1`.
- Geometric cumulative return is `product(1 + r_t) − 1`. The arithmetic sum `sum(r_t)` is a source-report diagnostic.
- Spread is strategy cumulative return minus benchmark cumulative return. The waterfall applies dividend basis → withholding → fee → FX → geometric compounding. Each effect is the change in spread from the preceding step. The effects telescope to the change between endpoints within `1e-10`, and contributions depend on step order. The report suppresses raw spread when source currencies differ.

## Review decisions

The [final review brief](FINAL_REVIEW_BRIEF.md) records five divergences for adjudication. The benchmark exits nonzero on a target miss. The UI defers export serialization to download. Warning text uses value-free templates. Blank optional labels export as null. Additional decisions cover arithmetic reporting diagnostics, target currency placement, diff severity, signed finite dividend yields, per-series normalization, same-currency raw spreads, blank required metadata, geometric waterfall endpoints, and treatment of path-like text and URLs in exports.

## Limits and performance

Dividends and fees are beginning-NAV contributions. FX uses period start/end fixings in the supplied direction. The model covers daily observations with exact dates and no external cash flows. It excludes intraday translation, automatic calendar merging, constituent-level index reconstruction, transaction-cost decomposition, TWR and MWR. Output is a return-definition audit for research use. Investment advice, audit assurance and official index certification are outside scope. Windows status is `WINDOWS_NOT_TESTED`.

The [S4 benchmark](evidence/performance/benchmark_log.txt) measured medians of **1.086471 s** at 10,000 rows per series (target ≤ 3 s) and **2.281484 s** at 20,000 rows per series (informational). The run used Linux, Python 3.12.3 and four reported CPUs. The starting load averages were 1.50, 2.36 and 2.99 over 1, 5 and 15 minutes. See [known limitations](docs/KNOWN_LIMITATIONS.md) for timing scope.

No quiet-window result is claimed. The additional run recorded a median of 1.236488 s at 10,000 rows per series under a starting loadavg of 6.88/5.18/3.87. A quiet-window rerun is unconfirmed. [Relabeled benchmark log](evidence/performance/benchmark_high_load_2026-12-13.txt)

## Privacy and license

The app runs on loopback with telemetry disabled and makes no external network requests in normal use. Input stays in process memory and out of application logs. Downloads are user-initiated.

BasisMatch uses the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for pinned dependency licenses.

## Specification and review

[Project Book](PROJECT_BOOK.md) · [Implementation Plan](IMPLEMENTATION_PLAN.md) · [Contract schema](schemas/basismatch.contract.v1.schema.json) · [Report schema](schemas/basismatch.report.v1.schema.json) · [Architecture](docs/ARCHITECTURE.md) · [Review index](REVIEW_INDEX.md)
````


## `docs/.gitkeep`
```
```


## `docs/ARCHITECTURE.md`
````
# Architecture

BasisMatch is a local Streamlit app around a deterministic Python audit core. The data flow follows [Project Book §9.2](../PROJECT_BOOK.md).

```text
Local CSV + JSON, or synthetic preset
  -> parse and validate shape, size, values and required declarations
  -> require exact date alignment and compare contract declarations
  -> check source reconstruction and resolve the verdict
  -> normalize eligible returns and calculate geometric curves and waterfall
  -> assemble audit report and display in Streamlit
  -> serialize JSON and eligible CSV when the user requests a download
```

## Module map

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic wire and domain types, strict CSV/JSON parsing and per-series date checks. |
| `validation.py` | Bundle structure checks, row limits, fixing metadata and reported-cumulative diagnostics. |
| `alignment.py` | Exact date-set comparison and coverage differences. |
| `contract_diff.py` | Contract dimensions, differences and needed component evidence. |
| `decimal_math.py` | Decimal contexts, tolerance tests, cumulative functions and pairing helpers. |
| `dividends.py`, `fees.py`, `fx.py` | Dividend and withholding basis, fee adjustment, FX translation and component checks. |
| `compounding.py` | Geometric accumulation and arithmetic diagnostics. |
| `attribution.py` | Fixed-order normalization stages, normalized series and telescoping waterfall. |
| `audit.py` | Verdict orchestration and normalization. `normalize_series` returns one series, while `normalize_pair` joins aligned results. |
| `io.py` | Intake orchestration, input fingerprint, report assembly, export text handling and serialization. |
| `presets.py` | Bundled synthetic test cases and templates. |
| `app.py`, `ui_components.py` | Session state, local intake, evidence views, charts and downloads. |

## Decimal discipline

CSV and numeric JSON contract strings enter the core as finite `Decimal` values. Core formulas use a local 28-digit context and absolute reconstruction tolerance `1e-10`. Residual and endpoint calculations retain extra precision where needed to preserve deciding digits. Report numerics serialize as decimal strings. The chart layer can convert values to binary floats for display.

## Verdict priority

[Implementation Plan §4.4](../IMPLEMENTATION_PLAN.md) puts structural and numeric failures first (`INVALID`), then missing key declarations (`UNKNOWN`). Date-set mismatches and incompatible calendars or valuation cutoffs block reconciliation. A contradictory reconstructable source row disqualifies a declared match or reconciliation. The audit returns `MATCH_DECLARED` for agreeing declarations with aligned coverage and records whether component evidence is available. Differing declarations reach `RECONCILED` when the available components reproduce both sources within tolerance and permit common-basis conversion. Otherwise blocking evidence produces `MISMATCH_UNRESOLVED`.

## Independent oracle

[The reference implementation](../tests/oracle/reference_impl.py) imports only Python standard-library math modules. It calculates expected values independently of production code. [Oracle tests](../tests/oracle/test_oracle.py) compare those values with production results on deterministic synthetic inputs. The oracle runs in tests only. Its standalone run overlaps the full suite.
````


## `docs/DATA_CONTRACT.md`
```
# Data contract

Supply UTF-8 `returns.csv` and `contract.json` for one strategy and one benchmark. Each input file is capped at 5 MiB (5,242,880 bytes). Each series must contain 1–20,000 daily observations. The [templates](../examples/templates/) and [wire schema](../schemas/basismatch.contract.v1.schema.json) provide starting points.

## returns.csv

Headers are case-sensitive, may be reordered, and must be unique. Optional columns can be omitted. An empty cell in an optional column means missing. Use finite decimal text for numeric fields, for example `0.01` for 1% or `1e-4` for 0.01%. Percent signs, separators and surrounding whitespace are rejected.

For nonzero values, the adjusted exponent must be within `[-100, 100]`. The scale (Decimal exponent) must be within `[-100, 100]` for all values, including zero. The Decimal coefficient may contain at most 80 significant digits, counting trailing zeros. Values outside these bounds are `INVALID`. For decimal strings, the contract schema enforces the format, the 80-digit coefficient limit and an explicit exponent of at least −100, while the runtime parser enforces the joint scale and adjusted-exponent bounds in section 6.6.

| Field | Required | Definition |
|---|---|---|
| `date` | Yes | Valid period-end date spelled `YYYY-MM-DD`. |
| `series_id` | Yes | `strategy` or `benchmark`. |
| `period_return` | Yes | Source periodic return under the declared basis, greater than −1. |
| `price_return` | No | Local price return, greater than −1. |
| `gross_dividend_yield` | No | Gross dividend contribution as a fraction of beginning NAV. Signed finite decimals within the input bounds are accepted. |
| `withholding_tax_rate` | No | Fraction withheld from the dividend, in [0, 1]. |
| `fx_rate_start` | No | Positive period-start rate, base units per one local unit. |
| `fx_rate_end` | No | Positive period-end rate, same quote direction as the start. |
| `fee_drag` | No | Nonnegative fee fraction of beginning NAV. |

Dates must be strictly increasing within a series. The two series may be interleaved in the file. Comparison requires exactly matching date sets and matching calendar and valuation-cutoff declarations. BasisMatch reports alignment differences and leaves observations as supplied.

## contract.json

The root, target and series objects reject extra keys. A required field is part of a complete wire contract.

| Root field | Required | Definition |
|---|---|---|
| `schema` | Yes | `basismatch.contract/1`. |
| `frequency` | Yes | `daily`. |
| `date_semantics` | Yes | `period_end`. |
| `calendar_policy` | Yes | `exact`. |
| `base_currency` | Yes | Target ISO 4217 currency code. Intake checks membership in the current ISO 4217 code list; three uppercase letters alone are not sufficient. |
| `target` | Yes | Object declaring the common target basis. |
| `series` | Yes | Object with exactly two required members, `strategy` and `benchmark`. Each has the same field definitions below. |

| Target field | Required | Definition |
|---|---|---|
| `return_basis` | Yes | `price`, `gross_total` or `net_total`. |
| `fee_basis` | Yes | `gross` before fees or `net` after fees. |
| `compounding` | Yes | `geometric`. |

| Field per series | Required | Definition |
|---|---|---|
| `label` | No | Display name, string or null. |
| `return_basis` | Yes | `price`, `gross_total` or `net_total`. |
| `fee_basis` | Yes | `gross` or `net`. |
| `currency` | Yes | Source currency, checked for membership in the current ISO 4217 code list. |
| `calendar_id` | Yes | Nonblank calendar declaration, such as `NYSE`. |
| `valuation_cutoff` | Yes | Nonblank valuation-time declaration, such as `NYSE_CLOSE`. |
| `source_name` | Yes | Nonblank source declaration. |
| `fx_fixing` | Conditional | String or null. A nonblank fixing declaration is needed when the series currency differs from the base currency. The rates belong in the CSV. |
| `methodology_url` | No | Reference string or null. The app makes no request to the reference. |
| `reported_cumulative_return` | No | Finite decimal string as reported by the source. The adjusted exponent for nonzero values and the scale (Decimal exponent) for all values must be within `[-100, 100]`, with at most 80 significant digits counting trailing zeros in the Decimal coefficient. Values outside these bounds are `INVALID`. Omit when unavailable. |
| `reported_cumulative_method` | No | `geometric` or `arithmetic_sum`. Supply both reported-cumulative fields for a complete diagnostic. |

Empty or whitespace-only optional labels, methodology references and fixing descriptions are treated as absent. A blank fixing on a non-base series consequently yields `UNKNOWN`. A partial reported-cumulative pair or a discrepancy with the period returns produces a warning. Target cumulative returns remain geometric.

## Audit report (output)

The report's `cumulative` object contains the following fields.

| Field | Definition |
|---|---|
| `strategy_raw`, `benchmark_raw` | Each source's cumulative return, recomputed geometrically from its period returns. |
| `raw_spread` | Strategy raw cumulative return minus benchmark raw cumulative return. |
| `strategy_normalized`, `benchmark_normalized` | Geometric cumulative returns on the target basis. |
| `normalized_spread` | Strategy minus benchmark cumulative return on the target basis. |
| `raw_spread_comparable` | Boolean indicating whether the source declarations define comparable raw cumulative returns. |
| `raw_spread_basis` | `comparable` if the flag is true, otherwise `source_basis_diagnostic`. |

The three raw numeric fields are published only for `RECONCILED` or `MATCH_DECLARED` audits with matching source currencies. The two metadata fields are always present. Failure reports for inputs that could not form an audit bundle use `false` and `source_basis_diagnostic`.

Raw cumulatives are comparable when the declarations agree on all of the following.

- `currency`
- `return_basis`
- `fee_basis`
- `calendar_id`
- `valuation_cutoff`
- `fx_fixing`, unless both currencies equal the target `base_currency`, where FX fixings cannot affect raw returns

`reported_cumulative_method` is excluded because both raw cumulative returns are recomputed geometrically from period returns under Project Book §6.4. The reported method is checked separately during validation.

A published spread marked `source_basis_diagnostic` serves only as a waterfall baseline. Use `normalized_spread` for a like-for-like comparison. The diagnostic label leaves the waterfall baseline value unchanged.

## Report text sanitization

Exported report text (contract echoes, difference values, warnings, failure reports, and the UI rendering path) passes through one sanitizer that redacts local paths and masks URL credentials. URL parameter redaction is **default-deny**: every parameter value in a query string, fragment, or matrix (`;name=value`) position is replaced with `[redacted-path]` unless its name is on a small public allowlist and its value passes the strict gate below, so parameter names nobody enumerated are safe by default.

Recognition is structural and field-aware. The `methodology_url` field (including its difference values) is validated as one URL reference in full, whatever its scheme form — scheme-opaque (`magnet:`, `sms:`, `tel:`, `urn:`), scheme-less (`example.test?token=...`), and relative (`?token=...`, `#token=...`, `report;ticket=...`) references all receive parameter treatment, and `javascript:`, `vbscript:`, and `data:` values in that field are rejected whole as malformed input. In free-text fields, a token receives URL/parameter treatment when it carries generic scheme syntax (`^[A-Za-z][A-Za-z0-9+.-]*:` with scheme length at least two; a one-letter scheme is a drive prefix), contains `://`, starts with `?` or `#`, contains `?`/`#` with assignment structure, a host-like head, or an opaque or credential-shaped bare tail, or carries `;name=value` matrix structure or a credential-shaped bare matrix flag. Only http/https hierarchical URLs preserve authority and path structure; other schemes with `//` (for example `ftp://`, `file://`) fail closed whole, while opaque schemes and relative references preserve structure with every query, fragment, matrix, and assignment-shaped path segment validated. A bare scheme-less host path without parameter structure (`example.org/guide`) fails closed like a local path. URL spans are established before whitespace splitting: TAB, LF, and CR (plus VT and FF) inside a URL-candidate span are removed WHATWG-style before validation, and adjacent tokens merge when the boundary falls inside assignment structure (the left token ends with `=` or a credential name fragment, the right token starts with `=` or a parameter delimiter, a URL token ends with `:` or carries an open structured value such as `{"token":`, the right token starts with `:`, or the left span ends with an arrow operator `=>`/`->`/`:=`), so `?tok<TAB>en=...`, `?token= ...`, `?token =...`, `?q=token: ...`, and `?q={"token": "..."}` mask exactly like their joined spelling; a merged span that validates clean keeps its original spelling and separators. A credential-shaped path segment formed by joining across soft whitespace masks. An unindented newline can leave the next operand as prose when it does not join the reference. In the `methodology_url` field, a value carrying hard whitespace whose joined spelling starts as one reference is validated as that joined reference, unless the spaced spelling itself carries a backstop assignment (as `?q=Bearer ...` does), in which case span merging and the backstop decide — joining never glues a spaced credential form into a clean scalar, and prose carrying a URL later in the field is never glued into a fake reference, except that a leading scheme-shaped word (`Methodology: https://...`) starts the joined spelling as one opaque reference and masks whole in that field. Prose keeps such as `time 10:30`, `ratio 1/2`, and `see data:b` are not URL structure and survive byte for byte.

Matching is mechanism-level. Query, fragment, and matrix text is percent-decoded for up to three rounds (stopping when stable), and every match — names, assignments, and bearer checks — runs on the decoded views. Literal `=`, encoded `%3D`, double-encoded `%253D`, colon, and JSON assignment forms therefore share one assignment-validation path; an encoded assignment such as `q%3Dtoken%3D...` is parsed as name=value and validated exactly like a literal pair, with no blind keep for public bases. The three-round budget is shared across the whole validation of an atom and never restarts: an encoded atom validates at the first view exposing assignment structure, a decoded `&` or `;` promotes to a peer boundary only when present at that same view and every peer passes under the remaining budget (deeper peers are inner structure and mask like the literal spelling), and anything still containing `%` encodings after the shared budget masks, so deeper encodings fail closed rather than surviving. Path segments share the same budget and the same fail-closed rule: a segment whose percent-decoding has not stabilized after three rounds masks whole; stabilizing within the budget only clears the decode check, and the segment must still pass the assignment and shape checks below (a single-encoded space slug passes both and keeps its original spelling). Inside a path segment, a decoded `;` promotes to a matrix boundary only when the first `;` and the first `=` appear in the same decode view, or when no `=` appears at all; the segment is then split at that boundary view and each sub-atom is validated with the remaining decode budget, so a `;` exposed only deeper stays inner structure inside its sub-atom's assignment value and cannot promote a deeper suffix into a new parameter, exactly like the query spelling. In every other view ordering the segment goes through the assignment validation. An authority whose percent-decoding has not stabilized within the budget likewise fails closed whole, so a userinfo delimiter hidden beyond the budget cannot survive; a second encoded userinfo delimiter behind a literal one masks the same way. Ports must be empty or a spelling of at most five digits forming a value of at most 65535 at every depth — longer zero-padded and oversized spellings fail closed, including ports exposed only after userinfo decoding or behind a percent-encoded colon, while short zero-padded spellings such as `:080` survive as ordinary ports — bracketed hosts must be IPv6 literals (or IPvFuture literals whose version and suffix together are not credential-shaped and whose suffix assignment text validates like matrix text, masking whole when it does not; colon assignments validate through the same atom layer as query text, which keeps public values only in equals form, so a public colon assignment masks while its equals spelling survives) whose scope identifier, when present and non-empty, is not credential-shaped after decoding and carries no assignment under a non-public name, credential-shaped host labels mask to `redacted` (judged on the decoded, format-stripped label, its pieces, and the joined pieces, so percent escapes, an equals sign, or zero-width characters cannot suppress the check, while word-shaped labels and a trailing DNS dot survive), and a credential-shaped scheme name fails closed, so credential-shaped text has no unchecked position in an authority or scheme. A path-only free-text reference whose segments carry credential shape is recognized as a reference and masked segment by segment, keeping benign segments and surrounding prose — except that the 15-character mixed rule alone does not recognize a path-only token, so slash-attached prose pairs such as `Basic/<15-character mixed value>` stay prose under the cue grammar's boundary — and a soft-whitespace span whose joined tail carries an assignment with an opaque or shape-failing name at any position joins as one reference. Clean results keep their original spelling (`q%3Dparis`, `page%3D2`, `page=%32` stay byte for byte).

Allowlist admission is **exact**: the fully decoded name, lowercased, must equal an allowlist entry character for character. Digit stripping and segmentation apply only to credential detection, never to admission, so `q2`, `state2`, `hash2`, `q_`, `q%20`, `keyword2`, and `code_challenge2` are not public names. The public allowlist is: `page`, `per_page`, `limit`, `offset`, `sort`, `order`, `dir`, `q`, `query`, `search`, `keyword`, `lang`, `language`, `locale`, `format`, `output`, `version`, `type`, `category`, `section`, `tab`, `view`, `mode`, `dataset`, `table`, `figure`, `appendix`, `ref`, `source`, `utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `utm_content`, `country_code`, `currency_code`, `language_code`, `locale_code`, `year`, `month`, `day`, `date`, `from`, `to`, `start`, `end`, `code_challenge`, `client_id`, `key_id`, `kid`, `hash`, `checksum`, `digest`, `etag`, `fingerprint`, `thumbprint`, and `state`, plus the joined spellings `perpage`, `utmsource`, `utmmedium`, `utmcampaign`, `utmterm`, `utmcontent`, `countrycode`, `currencycode`, `languagecode`, `localecode`, `codechallenge`, `clientid`, and `keyid` as separate exact entries (so `clientId` passes as `clientid`). The allowlist check runs first: an exact allowlisted name passes the name check even when it contains a credential substring (`code_challenge`, `country_code`, `currency_code`, `language_code`, `locale_code`, `key_id`, `keyword`); every other name redacts whatever its value shape.

An allowlisted parameter keeps its value **only** when the fully decoded value matches `^[A-Za-z0-9._-]{1,64}$` and no decode level introduces a separator (`=`, `&`, `;`, `?`, `:`, `#`, `/`, quotes, braces, or whitespace); an empty value is preserved for a name that passes the checks, so `?q=` and `?edition=` survive; an encoded `=` with an empty value masks its value for non-public names in query and fragment position (`?edition%3D`) and after a literal matrix semicolon (`/p;draft%3D`), while public names (`;lang%3D`) and matrix sub-atoms recovered at a boundary view (`/p%3Bdraft%3D`) keep the empty value. Any assignment structure inside an allowlisted value — `name=value`, `name:value`, or JSON objects/arrays with quoted keys, at any position — redacts the whole value; there is no recursive inner-allowlist passthrough, and bearer text is checked on every decode view (closing `q=Bearer%2B...`). Nested URLs inside public values redact whole for the same reason. The gate also masks credential-shaped decoded values, including those in public assignments in text fields. Public identifiers, integrity values, PKCE challenges, and OAuth state are exempt from the shape check and still pass through the other gate checks. The exempt names are `code_challenge`, `codechallenge`, `client_id`, `clientid`, `key_id`, `keyid`, `kid`, `hash`, `checksum`, `digest`, `etag`, `fingerprint`, `thumbprint`, and `state`. Pagination and date names (`page`, `per_page`, `limit`, `offset`, `year`, `month`, `day`) additionally require a numeric-looking fully decoded value. Consequences of the strict gate include base64 padding redacting (`code_challenge=...==` masks; unpadded base64url passes), values with spaces, `+`, commas, or colons masking (`limit=10,000`, `utm_source=one+two`), and values longer than 64 characters masking. Ordinary public parameters such as `page=2`, `q=paris`, `lang=en`, `sort=desc`, `dataset=returns-2024`, `utm_source=newsletter`, `year=2024`, `hash=<hex>`, `state=xyz`, and an unpadded `code_challenge` are preserved byte for byte. Opaque pagination cursors are not allowlisted and redact.

Ambiguous keys fail closed. A parameter whose decoded name contains `=` or other assignment structure (for example `token%3D...=2`), a name failing the conservative shape `^[A-Za-z0-9._~-]{1,64}$` after decoding, or a non-public name that is opaque or credential-shaped masks the whole pair including the name. Opaque means length at least 32 with a digit, length at least 16 with a digit and mixed case or one of the separators `_`, `-`, `.` (a tilde is not a counted separator), or — for bare flags and bare fragments — length at least 12 with upper, lower, and digit characters; pair names below the applicable opacity and credential-shape thresholds are retained, and their values are validated independently. Ordinary credential names (`csrfmiddlewaretoken`, `accessToken2`) and short anchors (`section`) are not opaque. Bare flags with opaque or credential-shaped names are replaced by the marker. Ordinary valueless flags retain their names, and empty values are preserved for names that pass the checks. Userinfo in retained URLs is masked, including percent-encoded userinfo (`user%3Apass%40host`). Path segments with equals assignments, decoded semicolon matrix structure, or credential colon assignments undergo assignment checks. Bare credential-shaped segments and fragments also mask. A scheme-less relative reference with a credential-shaped non-host path masks segment by segment when the path has several segments and whole when it has one; local-path shapes (root-directory first segments, braced suffixes, drive prefixes) fail closed whole, and in the `methodology_url` field relative paths beyond a plain word pair fail closed whole as one reference. The shape check folds NFKC-equivalent spellings (fullwidth and mathematical alphanumeric forms) to ASCII before counting, in path segments and values as well as names, and otherwise uses ASCII characters. For tokens made up of letters, digits, underscores, and hyphens, it matches at least 16 characters with two or more of each of uppercase letters, lowercase letters, and digits, or at least 20 characters with all three classes present. It also matches at least 15 characters with three or more of each class, at least 16 characters with an underscore, a digit, and an uppercase letter, at least 24 hex characters containing both a letter and a digit, at least 32 characters containing a letter and a digit, or at least 24 characters with eight or more case changes between adjacent letters and no digits. It also matches numeric tokens with at least 20 digits and at most three letters, or at least 18 digits and at most two letters in a token of at least 20 characters (card-, IBAN-, and serial-shaped), and single-case tokens with at least three letters that are not word-shaped: uppercase tokens of at least 16 characters and lowercase tokens of at least 20 characters. A credential-shaped same-class run embedded in a larger token — a word prefix glued to a non-word-shaped uppercase run of at least 16 letters, a lowercase run of at least 20, or a digit run of at least 20 — matches on its own in every position, host labels and zone identifiers included. A single-case token is word-shaped when every hyphen or underscore segment reads as a word, a year, or a word-plus-year segment — short segments count as acronyms only when genuinely wordlike segments bear the slug: a segment bears word shape when it is a technology piece (`http`, `xml`, `api`), carries a letter run of five or more wordlike letters (`report2024`, `section2025`), or bears on digits: a pure digit segment only when it is a true year (four digits, 1900–2099), and a letter-plus-digit segment only when its letter part is a technology piece (`api2024`) or a lowercase identifier shape (one letter run and one digit run of two to four digits: a single letter as in `x86`, or at least three letters with a digit run of at least three as in `rfc9110` and `sha256`), with every digit run at most four digits, so serial groups such as `AB12`, `QZ99`, `1234`, `5678` and `QZ9` do not bear; the bearing segments must carry at least a third of the slug's letters and digits — a vowel or y inside a segment of four or fewer letters does not bear, so `XML-HTTP-REQUEST-API` survives (borne by `REQUEST` and its tech pieces) and `REPORT-QZX-KMW-JVB-NDF` survives at exactly a third, while `QZA-KMW-JVB-NDF-GTY`, `QZAK-MEJV-BNDF-GTYA`, `REPORT-QZX-KMW-JVB-NDF-GTY`, and license-key groups such as `AB12-CD34-EF56-GH78` and `QZ99-KM88-JV77-ND66` mask — or when letters and digits alternate at most three times and every letter run of four or more letters carries a vowel (or a short y-only run) without a consonant cluster of six or more or a vowel run of four or more, with an acronym-stack exception for runs that segment completely into technology pieces and wordlike words of five or more letters with the tech pieces covering at least half of the letters, so `XMLHTTPREQUESTAPI` survives (tech pieces ten of seventeen letters) while `XMLQZAKMHTTPEJVBNAPIQZAKM` masks (ten of twenty-five); word-shaped tokens such as `ANNUALREPORT2025` and `annualreport2025final` survive, while random single-case tokens such as `XK7P2M9Q4R8T5W1Z3B6N` and `zxqvkj9w8er7ty6ui5op3as` mask. Vowel-bearing letters-only tokens whose consonant clusters stay below six (such as `MEJAVBNODFGTYAXKQW`) and pronounceable tokens still read as word-shaped and can survive; that is the disclosed word-shaped residual. A stack whose bearing segments reach the one-third share — two genuine words, two year segments, two technology pieces, or lowercase identifier-shaped segments such as `rfc9110` — survives by the same bearing mechanism; that literal-retention envelope is disclosed in the known limitations. For separator-bearing tokens, word-shape is judged piece by piece: every piece must read as words (short pure-letter pieces such as `http` count as words, digit pieces count only up to four digits, and a two-letter uppercase piece needs a vowel or y), a separator stack of three or more pieces totalling at least sixteen letters and digits, and any stack made only of short pure-letter pieces, must additionally be borne by genuinely wordlike pieces under the same bearing definitions — a technology piece, a true year, a lowercase identifier shape, or a run of five or more wordlike letters, with a trailing filename extension not bearing the stack — carrying at least a third of the stack's letters and digits, so `QZA.KMW.JVB.NDF.GTY`, `QZA.KMW.JVB.NDF.GTY.html`, `QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html` (borne only by `reference`, nine of thirty-three) and `QZA.KMW.JVB.NDF.2024.GTYA` (borne only by its year, four of twenty) mask while `html.css.xml.http.reference.html` survives and version-style stacks below sixteen letters and digits such as `1.2.3` stay exempt, and the joined form must not interleave letters and digits more than three times when a pure digit piece has four digits that do not form a year (1900–2099) or the pure digit pieces total twelve or more digits, so dotted filenames such as `html.css.xml.http.reference.html`, version paths such as `rfc9110.section.15.5.1.1.1.1.1.html`, and chapter-numbered files such as `chapter.100.section.200.html` and `chapter.2024.section.2025.html` survive while serial-shaped groupings such as `QZ-123456-XK-987654-WJ` mask. Every character outside `[A-Za-z0-9_-]` is a piece boundary — dots, plus signs, slashes, tildes, the other RFC 3986 sub-delimiters, `@`, `:`, `%`, backslash, and any other decoded punctuation or whitespace: a separator-bearing token masks when any piece is credential-shaped, when the joined pieces are numeric-shaped or single-case shaped, when the joined pieces meet the underscore rule, when every piece is at most six characters and at least 15 joined characters meet a rule (license-style fragmentation), or when at least 24 joined characters meet a rule other than the 15-character mixed rule, so dotted license-shaped tokens mask at any dot count, a single-case token split by one dot masks like its unseparated spelling, and a complete credential-shaped piece masks even when surrounded by decoded punctuation or spaces inside one segment. ASCII `=` is the one exception: it is assignment structure, not a shape separator, so assignment-shaped text reaches the assignment validation instead of masking whole through the shape check; an NFKC-folded equals sign (such as the fullwidth form) is not assignment structure to any parser and stays a boundary, so a token behind a fullwidth equals sign masks through the shape check. The shape check ignores trailing periods and still counts internal dots as separators. Path checks also account for decoded path separators and invisible formatting characters and ignore trailing prose punctuation (periods, commas, semicolons, colons, exclamation marks, and question marks) when checking shape. Clean paths and values keep their original spelling. Short tokens below the shape thresholds (for example single-case tokens under 16 characters and random lowercase tokens under 20), word-shaped single-case tokens, pure-lowercase word-shaped tokens, numeric tokens below the numeric thresholds, ordinary lowercase hyphenated slugs such as `returns-2024`, and a credential split across URL boundaries (path segments or parameters) so that each piece stays below the thresholds can survive in bare path segments or public values that pass the other checks. The single-case and numeric rules also mask some benign identifiers that share the credential shape, such as vehicle identification numbers, tracking numbers, and card- or IBAN-shaped numbers; that masking is display-only and does not change the audit verdict. As defense in depth behind the gate, any inner assignment whose name contains a credential substring (`token`, `secret`, `key`, `auth`, `session`, `sign`, `password`, `credential`, and similar, on the digit-stripped joined form) masks its enclosing value. OAuth `state` values are retained by design: `state` is an anti-CSRF correlation value, not a redeemable credential. Documented tradeoffs include `code=200` and `key=sortkey` masking, since a name-only sanitizer cannot keep those while hiding OAuth codes and API keys under the same names.

The export backstop scans report text before the free-text URL and path sanitizer inserts markers, then scans the sanitized output again. URL structure within a single token remains available to the URL parser. The backstop interleaves percent decoding, HTML character-reference decoding, JSON escape decoding, and per-character NFKC folding until stable. A second pipeline first strips whitespace and other characters outside the name and assignment grammar so split encodings can decode. If either pipeline has yet to stabilize after 100 rounds, the backstop masks the whole field.

The scan maps decoded views back to the original bytes. Those views expose credential names split by markup, invisible characters, and visible punctuation, as well as wrapped names, bracketed qualifiers, and NFKC-equivalent spellings. The scanner recognizes `=`, `:`, `=>`, `->`, and `:=`. It establishes the full extent of a credential value on the original text before masking, and a completed operand never ends that extent: a spaced value that begins with an inner assignment, a URL, a quoted string, or any other finished operand masks through its spaced tail. The extent ends only at a proven boundary: the end of the text, a structural closer, a comment, an unindented newline once a value operand has started, or — once the value has started — the head of a following assignment whose name is positively recognized as public, so `page=2 token=<redacted> page=3` keeps both public segments while the credential segment masks, and the public segment's own gate still judges its full extent. While no value operand has started, inner assignments and newlines belong to the pending value, so a value that begins with an inner assignment on one line and continues on the next still masks; a delimiter or newline before a proven public assignment boundary instead proves the value empty. An attached bare scalar is self-delimiting, so spaced prose after it survives. An attached wrapped operand — quoted, parenthesized, bracketed, braced, or angle-wrapped — extends to the last structured or opaque operand in its segment, so a credential-shaped spaced tail after it masks while ordinary prose after it survives; angle-wrapped operands are markup-shaped, so a markup-stripped view may treat the value as a started credential value and sweep trailing prose with it, which is over-redaction in the privacy-safe direction. Started credential values — operator values, marker and record extents, and structured-separator pairs — mask to the segment boundary, so ordinary words sharing those extents redact with them. An indented continuation line folds into the value, including across blank lines; an unindented line after blank lines ends it. Name recognition fails closed at its length bound: a split name whose tight segment chain reaches the bound without recognition masks even when the full name would be benign, while ordinary multi-word prose names and peer-separated parameters stay complete within their segment. An authorization record masks through its last attribute regardless of scheme, including records folded after a comma or semicolon or onto an indented continuation line, and a scheme word opening a credential value makes the value a record whose attributes mask regardless of name.

Scheme scanning covers `Bearer`, `Basic`, `Digest`, `Negotiate`, `NTLM`, `Token`, and `ApiKey`. It masks opaque or wrapped operands and assignment records; a scheme mask extends over following structured or opaque operands and stops at ordinary prose words, so `Token 2024 report` masks the numeric operand and keeps `report`. Authorization prose such as `the Authorization: header is required` masks as a record, in the privacy-safe direction. Plain lowercase prose operands such as `bearer bond fund` survive. The credential-cue scan also recognizes split names and masks operands separated by record boundaries or attached presentation material, or operands with an opaque shape. Scheme masks and credential-cue masks share one extent rule: the mask ends at the last structured or opaque operand in the segment (one line plus its indented continuations), ordinary words before it are swept into the mask, ordinary words after it survive, and a segment whose operands are all ordinary words stays prose. Quoted operands (single or double quotes, attached or spaced, empty or multi-word) are wrapped operands under this rule: a quoted operand with structured or opaque content sets the mask end, and a quoted operand with plain content does not break the scan to a later structured operand. Plain-content parenthesized, bracketed, and braced groups are qualifiers that keep the operand pending across an unindented newline; quoted operands are value operands, so a started spaced quoted value ends at an unindented newline like any started value. For example, `my token is valid` survives, a tab-separated credential pair masks, and a cue segment containing a later quoted opaque operand masks through it.

A `://` reference token inside a credential-cue segment is one operand of that segment, not a boundary that exempts the rest of the segment. The reference token itself stays governed by the URL layer and is preserved exactly as that layer leaves it (its parameters masked there), with one merging exception: a reference token that itself carries assignment structure merge-masks whole when it sits inside a masked extent, instead of surviving with only its parameters masked — over-redaction in the privacy-safe direction, while references without assignment structure stay byte-identical to the URL layer's output; operands after the reference token belong to the cue extent, which ends at the last structured or opaque operand after the reference, so `password https://example.test/ <value>` masks the spaced value while the reference survives, and a cue segment whose post-reference operands are all ordinary words stays prose. A structured operand before the reference, an operator value, and a structured-separator pair are started values and sweep as described above. The same post-reference rule applies to assignment extents: a reference operand opening or following an assignment value never proves the value empty or ended, and the strict public gate judges the post-reference tail. A marker operand after a reference masks only when a structured operand follows it in the same piece, so ordinary words after a masked post-reference operand survive the repeat scan.

Mask expansion is bounded by the original segment. Spaced values and authorization records can span multiple segments. Overlapping masks are unioned. The scan repeats until clean, with a whole-field marker if the output still matches after six passes. The strict public gate applies to the entire value extent, including bare-colon forms. Opaque bare-colon operands also mask. For example, `{"page": 2}` and `q: paris` survive, while `{"page": 2 extra}` and `q: a/b` mask when the extent fails the public-value gate. Prose without a credential cue or assignment structure, substring-free names in plain text, bare URL path segments, and clean allowlisted URL scalars remain outside the credential backstop's scope.

## Errors and missing evidence

- `INVALID` covers malformed JSON or CSV, duplicate JSON members, unexpected fields, bad enum values or JSON types, invalid numeric domains, row and byte limits, duplicate or out-of-order dates, and reconstruction contradictions beyond `1e-10`. Missing structural fields such as `schema` or `target.compounding` are invalid.
- `UNKNOWN` applies when otherwise valid intake lacks a key declaration, including a missing or whitespace-only base currency, return or fee basis, source currency, calendar, cutoff or source name. Malformed input takes priority.
- `MISMATCH_UNRESOLVED` covers unequal date sets, incompatible calendars or cutoffs, and missing evidence for reconciling differing declarations. For example, non-base currency conversion needs both FX rates, and a fee-basis change needs fee drag. The difference entries identify unavailable evidence.
- `load_bundle` raises on malformed inputs or missing intake metadata. `run_audit_data` converts these to an audit verdict and diagnostic report with no normalized rows. Warning text uses value-free templates. Structured report fields carry evidence when available.

See [Project Book §§5–6](../PROJECT_BOOK.md) and the [input models](../src/basismatch/models.py).
```


## `docs/KNOWN_LIMITATIONS.md`
```
# Known limitations

[Project Book §§12.1–12.3](../PROJECT_BOOK.md) defines the scope and assumptions.

- `MATCH_DECLARED` means declarations agree and upstream truth is unverified. `RECONCILED` establishes consistency with supplied components under the model. Hidden or ambiguous provider conventions cannot be inferred from the returns.
- Dividend contributions are fractions of beginning NAV. Constituent-level reinvestment, corporate actions, special dividends, capital returns and jurisdiction-specific investor tax matrices are outside the model.
- FX uses period-start and period-end fixing rates. Supply base-currency units per one local-currency unit. Positive rates alone cannot establish direction or fixing provenance. The two inverted rates may still be numerically valid, and can produce an incorrect translation. Intraday and hedged currency conversion are outside scope.
- Fee drag is a per-period fraction of beginning NAV. Transaction commissions, slippage, market impact, borrow and financing require a separate cost model.
- The app handles exactly two daily series and checks exact date coverage, calendar and valuation cutoff. Compare resampled inputs only after aligning the dates and economic valuation times. The app performs no calendar merges or gap filling.
- Geometric compounding assumes periodic returns with no external cash flows. TWR, MWR, irregular cash flows and annualized or risk-adjusted performance measures are outside scope.
- The output is for research data comparability. Investment advice, audit assurance and official index certification are outside scope.
- `WINDOWS_NOT_TESTED`. The release evidence here uses Linux.
- Report text sanitization redacts URL parameter values by default (query, fragment, and matrix parameters), preserving only exact allowlisted names whose fully decoded values match `^[A-Za-z0-9._-]{1,64}$` with no separator at any decode level under one shared three-round budget and whose values pass the credential-shape check for non-exempt names (see the data contract); empty values survive for names that pass the checks, except that an encoded `=` with an empty value masks its value for non-public names in query and fragment position and after a literal matrix semicolon. Authority ports must be canonical (at most five digits, at most 65535), bracketed hosts must be IPv6 literals (or IPvFuture literals whose version and suffix together are not credential-shaped and whose suffix assignment text validates like matrix text; web bracketed hosts must also satisfy the URL parser's bracketed-host validation, which rejects some encoded zone spellings the protocol-relative form accepts) without credential-shaped scope identifiers or scope assignments under non-public names, credential-shaped host labels and scheme names mask or fail closed, and path-only free-text references with credential-shaped segments mask segment by segment. Soft-whitespace span joining peels at most sixty-four leading prose pieces before a reference. Recognition is structural: the `methodology_url` field validates as one reference in full (opaque, scheme-less, and relative forms included; `javascript:`/`vbscript:`/`data:` rejected whole there), free-text tokens with generic scheme syntax or `?`/`#`/`;` parameter structure receive parameter treatment, URL spans are established before whitespace splitting (TAB/LF/CR removed WHATWG-style, assignment-split tokens merged across `=`, colon, open-structure, and arrow-operator boundaries), and an export backstop scans before marker insertion and again after sanitization. The backstop decodes until stable using percent decoding, HTML character references, JSON escapes, and NFKC folding. Its prestrip pipeline exposes encodings split by characters outside the name and assignment grammar. If decoding exceeds the round budget, the whole field masks. Span-mapped views expose credential names split by markup, invisible characters, and visible punctuation. Spaced and quoted credential values mask through their full extent, established on the original text before masking: a completed inner assignment, URL, or quoted operand at the start of a spaced value does not end the extent, which ends only at the end of the text, a structural closer, a comment, an unindented newline after a value operand has started, or the head of a following positively public assignment (whose own strict gate then judges its full extent). Pending values cross newlines, indented continuation lines fold including across blank lines, and an unindented line after blank lines ends the value. Split-name recognition fails closed at its length bound, so a tight name chain at the bound masks even when benign. Authorization records mask through the last attribute regardless of scheme, including records folded onto indented continuation lines. Scheme masks and credential-cue masks scan past ordinary words to the last structured or opaque operand in the segment (a segment is one line plus its indented continuations), sweeping the ordinary words into the mask; a segment whose operands are all ordinary words — no digit, mixed-case, dot, quoted or wrapped structured operand, assignment structure, or marker — is plain-only and stays prose (`Basic correct horse battery staple`, `my token is valid`), while a numeric operand is structured (`Token 2024 report` exports `[redacted-path] report`). A `://` reference token in a cue segment is governed by the URL layer and preserved as that layer leaves it, with one merging exception: a reference carrying assignment structure merge-masks whole inside a masked extent instead of surviving with only its parameters masked (privacy-safe over-redaction), while references without assignment structure follow the URL layer's path and fragment rules; operands after the reference belong to the cue extent and mask to the last structured or opaque operand after the reference; a reference operand in an assignment value likewise never proves the value empty or ended, and the public gate judges the post-reference tail. Quoted operands (single or double quotes, attached or spaced, empty or multi-word) count as wrapped operands in this scan: a quoted operand with structured or opaque content is a structured operand, and a quoted operand with plain content neither ends plain-only preservation by itself nor breaks the scan to a later structured operand; quoted operands are value operands for the unindented-newline boundary (a started spaced quoted value ends there), while plain-content parenthesized, bracketed, and braced qualifier groups keep the operand pending across it. Prose after attached scalars is preserved (see the attached-scalar residual below). Bare-colon public assignments pass through the strict value gate. Within URL parameter structure, credential assignments in literal, encoded, double-encoded, colon, and JSON forms mask at any position, allowlist-name mutations (`q2`, `state2`, `q_`, `q%20`, `keyword2`, `code_challenge2`) redact, mixed-delimiter keys (`token%3D...=2`) and opaque or credential-shaped name-position secrets mask whole, bearer text is checked on every decode view, encoded peers promote only at the first structure-exposing view under the shared budget, and percent-encoded userinfo masks like literal userinfo. Credential-shaped path segments and non-exempt public scalar values mask under the character-count and length rules in the data contract. Path segments whose percent-decoding has not stabilized within the three-round budget mask whole, so encodings deeper than three rounds fail closed in path position as they do in allowlisted values; stabilizing within the budget only clears the decode check, and the segment must still pass the assignment and shape checks. The remaining residuals are: a spaced credential value that has started ends at an unindented newline, including an unindented line after blank lines, so a credential placed on the following line survives when it does not join a reference. If removing soft whitespace joins the operand to a reference path, a credential-shaped path segment masks. A value still pending its first operand, an indented continuation, and a blank-line-then-indented continuation all mask; short tokens below the shape thresholds in the data contract (for example single-case tokens under 16 characters and random lowercase tokens under 20), word-shaped single-case tokens such as a word followed by a year, vowel-bearing letters-only tokens whose consonant clusters stay below six and pronounceable tokens (the word-shaped residual under the data contract's cluster bound), stacks of five-or-more-letter wordlike segments, stacks whose genuinely wordlike segments reach the one-third bearing share under the data contract's bearing definitions — two genuine words (`REPORT-ANNUAL-QZX-KMW-JVB-NDF-GTY-XKQW`), two year segments (`QZX-2024-KMW-2025-JVB-NDF`, `QZA.KMW.JVB.NDF.2024.2025.GTYA` at exactly a third), two technology pieces (`HTML-HTTP-QZX-KMW-JVB`), or lowercase identifier-shaped segments of the `rfc9110`/`sha256`/`x86` shape — acronym-shaped runs whose technology pieces cover at least half their letters (`XMLHTTPREQUESTAPI`), pure-lowercase word-shaped tokens, numeric tokens below the numeric thresholds, ordinary lowercase hyphenated slugs, and a credential split across URL boundaries (path segments or parameters) so that each piece stays below the thresholds, in bare URL path segments or allowlisted scalar values that pass the other checks, including encoded assignments such as `q%3D<text>`; values under the exempt public identifier, integrity, PKCE challenge, and OAuth `state` names can retain credential-shaped text if they pass the other gate checks; a comment word followed by a credential-shaped tail: a `#` preceded by whitespace starts a comment, and when the comment's first word is ordinary text (`token = correct #x <value>`, `# x <value>`, `#note <value>`, `#xy <value>`, including after scheme segments such as `Basic correct #x <value>`) the tail is comment text under this grammar and survives, while a value directly after `#` and assignments inside comments still mask; a spaced tail after an attached scalar: a bare scalar attached directly to its operator (`token=<scalar>`, `token:<scalar>`, `token =<scalar>`) is a complete single-token value, so spaced words after it are prose and survive, including a credential-shaped second word (`token=<scalar> <value>`), while spaced values, record-separator continuations, and marker operands still extend to the segment boundary, and attached wrapped operands (quoted, parenthesized, bracketed, braced, or angle-wrapped) extend to the last structured or opaque operand, so a credential-shaped spaced tail after an attached wrapped operand masks while ordinary prose after it survives, except that angle-wrapped operands are markup-shaped and a markup-stripped view may sweep trailing prose with the started value (over-redaction, not a leak); prose without a credential cue or assignment structure, including bearer followed only by ordinary words (`bearer bond fund`), assignments whose name contains no credential substring (`score = 3` survives; `token count = 3` masks), and plain-only cue segments whose separator is plain spacing and whose operands are all ordinary words (`my token is valid` survives; a tab-, newline-, semicolon-, or comma-separated pair, a pair with presentation material attached to the name, and a pair whose segment contains a later opaque or structured operand all mask); substring-free credential names in plain-text assignments outside URL parameter structure (the backstop targets credential-substring names; inside URL parameters default-deny covers substring-free names); credential names and path tokens spelled with lookalike letters that NFKC does not fold (Greek-omicron or Cyrillic spellings are not equivalent parameter names under ordinary parsing; in path segments a fully lookalike spelling survives as a lookalike, not as the ASCII credential, while a spelling whose ASCII remainder is itself credential-shaped masks, and name and value positions mask lookalikes through the ASCII name and value gates; NFKC-equivalent fullwidth and mathematical-alphanumeric spellings mask in names, path segments, and values alike); assignments split across separate report fields; and name-position text below the applicable opacity and credential-shape thresholds described in the data contract, including short bare flags, short anchors, and pair names below those thresholds. Bare flags and fragments use both checks. A credential-shaped non-public pair name masks the whole pair. Non-allowlisted names redact at any value length, so short credential values under unknown names are covered. The backstop expands masks within the original segment. Spaced operands and authorization records can span several segments, and an unterminated quote masks through the end of its line. Ordinary words sharing a masked extent can redact with it. The strict gate also redacts some ordinary values whole — base64 padding (`code_challenge=...==`), spaces, `+`, commas, colons, nested URLs, and values over 64 characters — which is over-redaction in the privacy-safe direction, not a leak. The shape check likewise masks some benign identifiers that share the credential shape — vehicle identification numbers, tracking numbers, card- and IBAN-shaped numbers, license-key-shaped alphanumeric groups, long slugs carrying a year, long slugs built mostly from words of four or fewer letters (genuinely wordlike segments must carry at least a third of a slug), and filenames whose stems mix case and digits — display-only over-redaction that does not change the verdict. Sanitization cost is linear in field length for reference-dense text: a single cue segment holding 4,000 URL references exports in about 6 seconds on the build VM (2,000 references about 2.9 seconds, scaling roughly x2.2 per doubling), and quoted or bracketed inner names are checked in time proportional to their length, so deeply nested bracket text stays near-linear at tested sizes.

## Performance actuals

The [single S4 benchmark run](../evidence/performance/benchmark_log.txt) used Linux, Python 3.12.3 and four reported CPUs. Load averages (1/5/15 minutes) were 1.50/2.36/2.99 before timing and 1.68/2.36/2.98 after timing. The seed was 49 with three repetitions per size.

| Rows per series | Total input rows | Median | Peak RSS increase | Acceptance |
|---:|---:|---:|---:|---|
| 10,000 | 20,000 | 1.086471 s | 34.49 MiB | Passed the ≤ 3 s target |
| 20,000 | 40,000 | 2.281484 s | 66.53 MiB | Informational |

Timing covers audit, normalization and report assembly on prebuilt rows. Input generation, file intake, JSON/CSV encoding and UI rendering are outside the timer. The [prior T012 evidence](../evidence/performance/T012_benchmark.log) recorded medians of 0.970801 s and 2.158907 s, respectively. That log has no load sample. No quiet-window measurement is claimed. A quiet-window rerun is unconfirmed. [Relabeled high-load benchmark log](../evidence/performance/benchmark_high_load_2026-12-13.txt)
```


## `pyproject.toml`
```
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "basismatch"
version = "0.1.0"
description = "BasisMatch — return-definition contract auditor (P049)"
readme = "README.md"
requires-python = ">=3.12,<3.13"
license = { text = "MIT" }
dependencies = [
    "pandas>=2,<3",
    "pydantic>=2,<3",
    "streamlit>=1,<2",
    "plotly>=6,<7",
]

[project.optional-dependencies]
dev = ["pytest>=8,<9"]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```


## `requirements.lock`
```
altair==6.4.0
annotated-types==0.8.0
anyio==4.16.0
attrs==26.1.0
certifi==2026.11.20
charset-normalizer==3.5.3
click==8.5.1
h11==0.16.0
idna==3.22
iniconfig==2.3.1
itsdangerous==2.2.0
Jinja2==3.1.6
jsonschema==4.26.0
jsonschema-specifications==2025.9.1
MarkupSafe==3.0.4
narwhals==2.31.0
numpy==2.5.5
packaging==26.4
pandas==2.3.3
pillow==13.0.0
plotly==6.9.0
pluggy==1.7.0
protobuf==7.37.0
pyarrow==26.0.1
pydantic==2.14.4
pydantic_core==2.50.5
pydeck==0.9.4
Pygments==2.21.0
pytest==8.4.2
python-dateutil==4.0.0
python-multipart==0.0.34
pytz==2026.6
referencing==0.37.0
requests==2.34.2
rpds-py==2026.9.1
starlette==1.10.0
streamlit==1.68.0
typing-inspection==0.4.5
typing_extensions==4.16.0
tzdata==2026.6
urllib3==2.8.0
uvicorn==0.56.0
watchdog==7.1.1
websockets==17.4
```


## `schemas/.gitkeep`
```
```


## `schemas/basismatch.contract.v1.schema.json`
```
{"$defs":{"currency":{"description":"Current ISO 4217 alphabetic currency code (Table A.1), uppercase.","enum":["AED","AFN","ALL","AMD","AOA","ARS","AUD","AWG","AZN","BAM","BBD","BDT","BHD","BIF","BMD","BND","BOB","BOV","BRL","BSD","BTN","BWP","BYN","BZD","CAD","CDF","CHE","CHF","CHW","CLF","CLP","CNY","COP","COU","CRC","CUP","CVE","CZK","DJF","DKK","DOP","DZD","EGP","ERN","ETB","EUR","FJD","FKP","GBP","GEL","GHS","GIP","GMD","GNF","GTQ","GYD","HKD","HNL","HTG","HUF","IDR","ILS","INR","IQD","IRR","ISK","JMD","JOD","JPY","KES","KGS","KHR","KMF","KPW","KRW","KWD","KYD","KZT","LAK","LBP","LKR","LRD","LSL","LYD","MAD","MDL","MGA","MKD","MMK","MNT","MOP","MRU","MUR","MVR","MWK","MXN","MXV","MYR","MZN","NAD","NGN","NIO","NOK","NPR","NZD","OMR","PAB","PEN","PGK","PHP","PKR","PLN","PYG","QAR","RON","RSD","RUB","RWF","SAR","SBD","SCR","SDG","SEK","SGD","SHP","SLE","SOS","SRD","SSP","STN","SVC","SYP","SZL","THB","TJS","TMT","TND","TOP","TRY","TTD","TWD","TZS","UAH","UGX","USD","USN","UYI","UYU","UYW","UZS","VED","VES","VND","VUV","WST","XAD","XAF","XAG","XAU","XBA","XBB","XBC","XBD","XCD","XCG","XDR","XOF","XPD","XPF","XPT","XSU","XTS","XUA","XXX","YER","ZAR","ZMW","ZWG"],"pattern":"^[A-Z]{3}(?![\\s\\S])","type":"string"},"decimal_string":{"allOf":[{"pattern":"^-?(?:0+(?:\\.0+)?|(?:0+\\.0*|0*)[1-9](?:\\.?[0-9]){0,79})(?:[eE](?:\\+?[0-9]+|-0*(?:[0-9]{1,2}|100)))?(?![\\s\\S])"}],"description":"Finite decimal as text (e.g. \"0.01\" for 1%). The schema enforces the decimal format, at most 80 coefficient digits counting trailing zeros, and an explicit exponent of at least -100. The runtime parser (section 6.6) enforces the joint bounds of [-100, 100] on the scale (Decimal exponent) for all values and the adjusted exponent for nonzero values. Values outside the bounds produce INVALID.","pattern":"^-?[0-9]+(\\.[0-9]+)?([eE][+-]?[0-9]+)?(?![\\s\\S])","type":"string"},"fee_basis":{"enum":["gross","net"]},"return_basis":{"enum":["price","gross_total","net_total"]},"series_contract":{"additionalProperties":false,"properties":{"calendar_id":{"minLength":1,"pattern":"\\S","type":"string"},"currency":{"$ref":"#/$defs/currency"},"fee_basis":{"$ref":"#/$defs/fee_basis"},"fx_fixing":{"type":["string","null"]},"label":{"type":["string","null"]},"methodology_url":{"type":["string","null"]},"reported_cumulative_method":{"enum":["geometric","arithmetic_sum"]},"reported_cumulative_return":{"$ref":"#/$defs/decimal_string"},"return_basis":{"$ref":"#/$defs/return_basis"},"source_name":{"minLength":1,"pattern":"\\S","type":"string"},"valuation_cutoff":{"minLength":1,"pattern":"\\S","type":"string"}},"required":["return_basis","fee_basis","currency","calendar_id","valuation_cutoff","source_name"],"type":"object"}},"$id":"basismatch.contract/1","$schema":"https://json-schema.org/draft/2020-12/schema","additionalProperties":false,"description":"Input contract per PROJECT_BOOK section 5.3 and IMPLEMENTATION_PLAN section 4. Decimal values are decimal strings; percent text is forbidden.","properties":{"base_currency":{"$ref":"#/$defs/currency"},"calendar_policy":{"const":"exact"},"date_semantics":{"const":"period_end"},"frequency":{"const":"daily"},"schema":{"const":"basismatch.contract/1"},"series":{"additionalProperties":false,"properties":{"benchmark":{"$ref":"#/$defs/series_contract"},"strategy":{"$ref":"#/$defs/series_contract"}},"required":["strategy","benchmark"],"type":"object"},"target":{"additionalProperties":false,"properties":{"compounding":{"const":"geometric"},"fee_basis":{"$ref":"#/$defs/fee_basis"},"return_basis":{"$ref":"#/$defs/return_basis"}},"required":["return_basis","fee_basis","compounding"],"type":"object"}},"required":["schema","frequency","date_semantics","calendar_policy","base_currency","target","series"],"title":"BasisMatch contract file (contract.json)","type":"object"}
```


## `schemas/basismatch.report.v1.schema.json`
```
{"$defs":{"currency":{"enum":["AED","AFN","ALL","AMD","AOA","ARS","AUD","AWG","AZN","BAM","BBD","BDT","BHD","BIF","BMD","BND","BOB","BOV","BRL","BSD","BTN","BWP","BYN","BZD","CAD","CDF","CHE","CHF","CHW","CLF","CLP","CNY","COP","COU","CRC","CUP","CVE","CZK","DJF","DKK","DOP","DZD","EGP","ERN","ETB","EUR","FJD","FKP","GBP","GEL","GHS","GIP","GMD","GNF","GTQ","GYD","HKD","HNL","HTG","HUF","IDR","ILS","INR","IQD","IRR","ISK","JMD","JOD","JPY","KES","KGS","KHR","KMF","KPW","KRW","KWD","KYD","KZT","LAK","LBP","LKR","LRD","LSL","LYD","MAD","MDL","MGA","MKD","MMK","MNT","MOP","MRU","MUR","MVR","MWK","MXN","MXV","MYR","MZN","NAD","NGN","NIO","NOK","NPR","NZD","OMR","PAB","PEN","PGK","PHP","PKR","PLN","PYG","QAR","RON","RSD","RUB","RWF","SAR","SBD","SCR","SDG","SEK","SGD","SHP","SLE","SOS","SRD","SSP","STN","SVC","SYP","SZL","THB","TJS","TMT","TND","TOP","TRY","TTD","TWD","TZS","UAH","UGX","USD","USN","UYI","UYU","UYW","UZS","VED","VES","VND","VUV","WST","XAD","XAF","XAG","XAU","XBA","XBB","XBC","XBD","XCD","XCG","XDR","XOF","XPD","XPF","XPT","XSU","XTS","XUA","XXX","YER","ZAR","ZMW","ZWG"],"pattern":"^[A-Z]{3}(?![\\s\\S])","type":"string"},"date_or_null":{"anyOf":[{"format":"date","type":"string"},{"type":"null"}]},"decimal_or_null":{"anyOf":[{"$ref":"#/$defs/decimal_string"},{"type":"null"}]},"decimal_string":{"pattern":"^-?[0-9]+(\\.[0-9]+)?([eE][+-]?[0-9]+)?(?![\\s\\S])","type":"string"},"fee_basis":{"enum":["gross","net"]},"return_basis":{"enum":["price","gross_total","net_total"]},"series_contract":{"additionalProperties":false,"properties":{"calendar_id":{"minLength":1,"type":["string","null"]},"currency":{"anyOf":[{"$ref":"#/$defs/currency"},{"type":"null"}]},"fee_basis":{"anyOf":[{"$ref":"#/$defs/fee_basis"},{"type":"null"}]},"fx_fixing":{"type":["string","null"]},"label":{"type":["string","null"]},"methodology_url":{"type":["string","null"]},"reported_cumulative_method":{"enum":["geometric","arithmetic_sum"]},"reported_cumulative_return":{"$ref":"#/$defs/decimal_string"},"return_basis":{"anyOf":[{"$ref":"#/$defs/return_basis"},{"type":"null"}]},"source_name":{"minLength":1,"type":["string","null"]},"valuation_cutoff":{"minLength":1,"type":["string","null"]}},"required":["return_basis","fee_basis","currency","calendar_id","valuation_cutoff","source_name"],"type":"object"}},"$id":"basismatch.report/1","$schema":"https://json-schema.org/draft/2020-12/schema","additionalProperties":false,"description":"Output report per PROJECT_BOOK section 7.3. All numeric results are decimal strings. No absolute local paths.","properties":{"contracts":{"additionalProperties":false,"properties":{"benchmark":{"$ref":"#/$defs/series_contract"},"strategy":{"$ref":"#/$defs/series_contract"}},"required":["strategy","benchmark"],"type":"object"},"coverage":{"additionalProperties":false,"properties":{"benchmark_rows":{"minimum":0,"type":"integer"},"duplicate_rows":{"minimum":0,"type":"integer"},"first_date":{"$ref":"#/$defs/date_or_null"},"last_date":{"$ref":"#/$defs/date_or_null"},"missing_rows":{"minimum":0,"type":"integer"},"strategy_rows":{"minimum":0,"type":"integer"}},"required":["first_date","last_date","strategy_rows","benchmark_rows","missing_rows","duplicate_rows"],"type":"object"},"cumulative":{"additionalProperties":false,"allOf":[{"if":{"properties":{"raw_spread_comparable":{"const":true}},"required":["raw_spread_comparable"]},"then":{"properties":{"raw_spread_basis":{"const":"comparable"}}}},{"if":{"properties":{"raw_spread_comparable":{"const":false}},"required":["raw_spread_comparable"]},"then":{"properties":{"raw_spread_basis":{"const":"source_basis_diagnostic"}}}}],"properties":{"benchmark_normalized":{"$ref":"#/$defs/decimal_or_null"},"benchmark_raw":{"$ref":"#/$defs/decimal_or_null"},"normalized_spread":{"$ref":"#/$defs/decimal_or_null"},"raw_spread":{"$ref":"#/$defs/decimal_or_null"},"raw_spread_basis":{"enum":["comparable","source_basis_diagnostic"]},"raw_spread_comparable":{"type":"boolean"},"strategy_normalized":{"$ref":"#/$defs/decimal_or_null"},"strategy_raw":{"$ref":"#/$defs/decimal_or_null"}},"required":["strategy_raw","benchmark_raw","strategy_normalized","benchmark_normalized","raw_spread","normalized_spread","raw_spread_comparable","raw_spread_basis"],"type":"object"},"differences":{"items":{"additionalProperties":false,"properties":{"benchmark_value":{"type":["string","null"]},"field":{"minLength":1,"type":"string"},"normalizable":{"type":"boolean"},"required_evidence":{"items":{"type":"string"},"type":"array"},"severity":{"enum":["low","medium","high"]},"strategy_value":{"type":["string","null"]}},"required":["field","strategy_value","benchmark_value","severity","normalizable","required_evidence"],"type":"object"},"type":"array"},"engine_version":{"minLength":1,"type":"string"},"evidence_level":{"enum":["declaration_only","component_reconciled","insufficient","invalid"]},"input_sha256":{"pattern":"^[0-9a-f]{64}(?![\\s\\S])","type":"string"},"provenance":{"additionalProperties":false,"properties":{"generated_by":{"minLength":1,"type":"string"},"input_files":{"items":{"type":"string"},"type":"array"}},"required":["input_files","generated_by"],"type":"object"},"reconciliation":{"additionalProperties":false,"properties":{"first_divergence_date":{"$ref":"#/$defs/date_or_null"},"max_abs_error":{"$ref":"#/$defs/decimal_or_null"}},"required":["max_abs_error","first_divergence_date"],"type":"object"},"schema_version":{"const":"basismatch.report/1"},"target_contract":{"additionalProperties":false,"properties":{"base_currency":{"anyOf":[{"$ref":"#/$defs/currency"},{"type":"null"}]},"compounding":{"anyOf":[{"const":"geometric"},{"type":"null"}]},"fee_basis":{"anyOf":[{"$ref":"#/$defs/fee_basis"},{"type":"null"}]},"return_basis":{"anyOf":[{"$ref":"#/$defs/return_basis"},{"type":"null"}]}},"required":["base_currency","return_basis","fee_basis","compounding"],"type":"object"},"unsupported_features":{"items":{"type":"string"},"type":"array"},"verdict":{"enum":["MATCH_DECLARED","RECONCILED","MISMATCH_UNRESOLVED","UNKNOWN","INVALID"]},"warnings":{"items":{"type":"string"},"type":"array"},"waterfall":{"additionalProperties":false,"properties":{"method":{"const":"sequential_telescope_v1"},"order":{"items":{"enum":["dividend_basis","withholding","fee","fx","compounding"]},"type":"array"},"order_dependence_note":{"minLength":1,"type":"string"},"steps":{"items":{"additionalProperties":false,"properties":{"effect":{"$ref":"#/$defs/decimal_string"},"spread_after":{"$ref":"#/$defs/decimal_string"},"spread_before":{"$ref":"#/$defs/decimal_string"},"step":{"enum":["dividend_basis","withholding","fee","fx","compounding"]}},"required":["step","effect","spread_before","spread_after"],"type":"object"},"type":"array"},"units":{"const":"decimal_return"}},"required":["method","order","steps","order_dependence_note","units"],"type":"object"}},"required":["schema_version","engine_version","input_sha256","verdict","evidence_level","target_contract","contracts","differences","coverage","cumulative","reconciliation","waterfall","warnings","unsupported_features","provenance"],"title":"BasisMatch audit report (audit_report.json)","type":"object"}
```


## `scripts/.gitkeep`
```
```


## `scripts/benchmark_runtime.py`
```
"""Time audit, normalization and report build on seeded synthetic rows."""

import os
import platform
import sys
from datetime import date, timedelta
from decimal import Decimal
from random import Random
from statistics import median
from time import perf_counter

from basismatch.audit import audit_bundle, normalize_pair
from basismatch.decimal_math import within_tolerance
from basismatch.io import build_report
from basismatch.models import AuditBundle, ReturnRow
from basismatch.presets import load_preset

try:
    import resource
except ImportError:
    resource = None

SEED = 49
REPETITIONS = 3
TARGET_SECONDS = 3.0
UNIT = Decimal("0.000001")
TAX_RATE = Decimal("0.20")


def synthetic_bundle(rows_per_series: int) -> AuditBundle:
    # BM-G declares a EUR net total-return strategy and a USD gross price benchmark.
    contract = load_preset("BM-G").contract
    random = Random(SEED)
    day = date(1970, 1, 1)
    fx_start = Decimal("1.10")
    rows = []
    for _ in range(rows_per_series):
        fx_end = Decimal("1.10") + random.randint(-1000, 1000) * UNIT
        for series_id in ("strategy", "benchmark"):
            price = random.randint(-500, 500) * UNIT
            dividend = random.randint(10, 50) * UNIT
            fee = random.randint(5, 15) * UNIT
            is_strategy = series_id == "strategy"
            period = price + dividend * (1 - TAX_RATE) - fee if is_strategy else price
            rows.append(ReturnRow(
                date=day,
                series_id=series_id,
                period_return=period,
                price_return=price,
                gross_dividend_yield=dividend,
                withholding_tax_rate=TAX_RATE,
                fx_rate_start=fx_start if is_strategy else Decimal(1),
                fx_rate_end=fx_end if is_strategy else Decimal(1),
                fee_drag=fee,
            ))
        day += timedelta(days=1)
        fx_start = fx_end
    return AuditBundle(contract=contract, returns=rows)


def peak_rss_bytes() -> int | None:
    if resource is None:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform.startswith("linux"):
        return peak * 1024
    if sys.platform == "darwin":
        return peak
    return None


def benchmark(rows_per_series: int) -> float:
    bundle = synthetic_bundle(rows_per_series)
    peak_before = peak_rss_bytes()
    timings = []
    for _ in range(REPETITIONS):
        started = perf_counter()
        result = audit_bundle(bundle)
        rows = normalize_pair(bundle)
        report = build_report(bundle, result, rows)
        timings.append(perf_counter() - started)

        if result.verdict != "RECONCILED" or len(rows) != rows_per_series:
            raise RuntimeError(f"Benchmark failed to reconcile {rows_per_series:,} rows per series")
        steps = report["waterfall"]["steps"]
        if [step["step"] for step in steps] != report["waterfall"]["order"]:
            raise RuntimeError("Benchmark did not execute every waterfall step")
        spread = Decimal(report["cumulative"]["normalized_spread"])
        if not within_tolerance(spread, rows[-1].active_spread):
            raise RuntimeError("Benchmark normalized spread differs from the report")
        del result, rows, report

    peak_after = peak_rss_bytes()
    memory = "unavailable"
    if peak_before is not None and peak_after is not None:
        memory = f"{(peak_after - peak_before) / (1024 ** 2):.2f} MiB"
    median_seconds = median(timings)
    print(f"{rows_per_series:,} rows/series ({2 * rows_per_series:,} input rows)")
    print("  Repetitions (s): " + ", ".join(f"{elapsed:.6f}" for elapsed in timings))
    print(f"  Min: {min(timings):.6f} s | Median: {median_seconds:.6f} s")
    print(f"  Process peak RSS increase over pre-timing high-water mark: {memory}")
    return median_seconds


def main() -> None:
    print(f"Python {platform.python_version()} | {platform.platform()} | CPUs: {os.cpu_count()}")
    print(f"Seed {SEED}; {REPETITIONS} repetitions per size; input generation excluded")
    median_seconds = benchmark(10_000)
    target_met = median_seconds <= TARGET_SECONDS
    outcome = "PASS" if target_met else "FAIL (TARGET_MISSED)"
    print(f"  10,000-row median target <= {TARGET_SECONDS:g} s: {outcome}")
    benchmark(20_000)
    print("  20,000-row run is informational")
    sys.exit(0 if target_met else 1)


if __name__ == "__main__":
    main()
```


## `scripts/package_release.py`
```
"""Build the release archive and review documents from the Git file list."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ZIP_NAME = "SOURCE.zip"
MANIFEST_NAME = "MANIFEST.sha256"
NOTES_NAME = "RELEASE_NOTES.md"
INDEX_NAME = "REVIEW_INDEX.md"
PACK_NAME = re.compile(r"REVIEW_PACK_[0-9]{2,}\.md")
EXCLUDED_DIRS = {".venv", "__pycache__", ".pytest_cache"}
REVIEW_DIRS = {"src", "tests", "schemas", "scripts", "docs"}
REVIEW_FILES = {"pyproject.toml", "requirements.lock", ".streamlit/config.toml", "README.md"}
PACK_LIMIT = 1200
ZIP_TIMESTAMP = (2026, 1, 1, 0, 0, 0)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def is_reviewable(path: str) -> bool:
    return PurePosixPath(path).parts[0] in REVIEW_DIRS or path in REVIEW_FILES


def tracked_paths() -> list[str]:
    # Release notes are a sidecar because they carry the archive's own digest.
    sidecars = {ZIP_NAME, MANIFEST_NAME, NOTES_NAME, INDEX_NAME}
    paths = {
        raw.decode("utf-8")
        for raw in git("ls-files", "-z").split(b"\0")
        if raw
    }
    return sorted(
        path for path in paths
        if path not in sidecars and not PACK_NAME.fullmatch(path)
        and EXCLUDED_DIRS.isdisjoint(PurePosixPath(path).parts)
    )


def review_documents(files: dict[str, bytes]) -> dict[str, bytes]:
    documents = {}
    pack_number = 1
    pack_lines = [f"# Review Pack {pack_number:02d}\n"]
    max_source_lines = PACK_LIMIT - 6
    index_rows = []
    non_empty_paths = 0

    for path, contents in sorted(files.items()):
        if not is_reviewable(path):
            continue
        source = contents.decode("utf-8")
        lines = source.splitlines(keepends=True)
        # A fence longer than every backtick run in the file also works for Markdown.
        longest_run = max((len(run) for run in re.findall(r"`+", source)), default=0)
        fence = "`" * max(3, longest_run + 1)
        placements = []
        cursor = 0
        while cursor < len(lines) or not placements:
            # Leave room for the heading, two fences and two blank lines.
            room = PACK_LIMIT - len(pack_lines) - 5
            if room <= 0 or (cursor == 0 and room < len(lines) <= max_source_lines):
                documents[f"REVIEW_PACK_{pack_number:02d}.md"] = "".join(pack_lines[:-1]).encode()
                pack_number += 1
                pack_lines = [f"# Review Pack {pack_number:02d}\n"]
                room = max_source_lines

            end = min(cursor + room, len(lines))
            line_range = f" (lines {cursor + 1}–{end})" if cursor or end < len(lines) else ""
            name = f"REVIEW_PACK_{pack_number:02d}.md"
            placements.append(f"[{pack_number:02d}]({name}){line_range}")
            pack_lines.extend(["\n", f"## `{path}`{line_range}\n", f"{fence}\n"])
            pack_lines.extend(lines[cursor:end])
            if end > cursor and not pack_lines[-1].endswith("\n"):
                pack_lines[-1] += "\n"
            pack_lines.extend([f"{fence}\n", "\n"])
            cursor = end

        non_empty_paths += bool(lines)
        index_rows.append(
            f"| `{path}` | `{sha256(contents).hexdigest()}` | {len(lines)} | "
            f"{', '.join(placements)} |\n"
        )

    documents[f"REVIEW_PACK_{pack_number:02d}.md"] = "".join(pack_lines).encode().rstrip(b"\n") + b"\n"
    indexed_paths = len(index_rows)
    empty_paths = indexed_paths - non_empty_paths
    release_file_count = len(files) + len(documents) + 1
    index_header = (
        "# Review Index\n\n"
        f"This index lists {indexed_paths} reviewable paths "
        f"({non_empty_paths} non-empty and {empty_paths} empty with 0 lines). "
        "Each hash covers the complete file. Ranges identify files split across packs. "
        "The index does not cover every repository file. "
        f"`{MANIFEST_NAME}` is the per-file inventory for the full {release_file_count}-file release set.\n\n"
        "| Path | SHA-256 | Lines | Review pack |\n"
        "|---|---|---:|---|\n"
    )
    documents[INDEX_NAME] = (index_header + "".join(index_rows)).encode()
    return documents


def build_zip(files: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path, contents in sorted(files.items()):
            member = ZipInfo(path, ZIP_TIMESTAMP)
            member.create_system = 3  # Unix file permissions, regardless of host.
            member.external_attr = 0o644 << 16
            archive.writestr(member, contents, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def main() -> None:
    commit = git("rev-parse", "HEAD").decode().strip()
    # Use current worktree bytes for tracked paths, including files staged for release.
    files = {path: (ROOT / path).read_bytes() for path in tracked_paths()}
    review = review_documents(files)
    files.update(review)
    manifest = "".join(
        f"{sha256(contents).hexdigest()}  {path}\n" for path, contents in sorted(files.items())
    )
    archive = build_zip(files)
    digest = sha256(archive).hexdigest()
    notes = f"""# BasisMatch 0.1.0 release notes

| Item | Value |
|---|---|
| Application version | 0.1.0 |
| Frozen specification version | 1.0.0 |
| Git HEAD at packaging time | `{commit}` |
| SOURCE.zip SHA-256 | `{digest}` |
| SOURCE.zip size | {len(archive)} bytes |
| SOURCE.zip files | {len(files)} |

The archive uses the current working-tree contents of tracked paths and the
regenerated review documents. `MANIFEST.sha256` is the per-file inventory.
These release notes are distributed beside the archive so they can record
its SHA-256. The Git HEAD above records packaging provenance.

See the [final review brief](FINAL_REVIEW_BRIEF.md) for the test summary and
[test logs](evidence/test_logs/) for command output and exit codes.
See [known limitations](docs/KNOWN_LIMITATIONS.md) for runtime scope and performance.
"""

    for path in ROOT.glob("REVIEW_PACK_*.md"):
        if PACK_NAME.fullmatch(path.name) and path.name not in review:
            path.unlink()
    for path, contents in review.items():
        (ROOT / path).write_bytes(contents)
    (ROOT / ZIP_NAME).write_bytes(archive)
    (ROOT / MANIFEST_NAME).write_bytes(manifest.encode())
    (ROOT / NOTES_NAME).write_bytes(notes.encode())

    print(f"{ZIP_NAME} sha256={digest} bytes={len(archive)} files={len(files)}")


if __name__ == "__main__":
    main()
```


## `scripts/validate_presets.py`
```
"""Compare both local audit entry points with the seven stored expectations."""

from decimal import Decimal

from basismatch.audit import audit_bundle
from basismatch.decimal_math import exact_difference, within_tolerance
from basismatch.io import run_audit
from basismatch.presets import PRESET_IDS, load_preset

WATERFALL_ORDER = ["dividend_basis", "withholding", "fee", "fx", "compounding"]  # Book §6.5


def spreads_match(actual: str | Decimal | None, expected: str | Decimal | None) -> bool:
    if actual is None or expected is None:
        return actual is expected
    actual_value, expected_value = Decimal(actual), Decimal(expected)
    return (
        actual_value.is_finite()
        and expected_value.is_finite()
        and within_tolerance(actual_value, expected_value)
    )


def validate_waterfall(
    source: str, steps: list[dict], expected_order: list[str],
    raw_spread: str | Decimal | None, normalized_spread: str | Decimal | None,
) -> list[str]:
    failures = []
    order = [step["step"] for step in steps]
    if order != expected_order:
        failures.append(f"{source} waterfall step order={order}; expected {expected_order}")
    if not steps:
        return failures

    start = Decimal(steps[0]["spread_before"])
    end = Decimal(steps[-1]["spread_after"])
    if raw_spread is not None and not spreads_match(start, raw_spread):
        failures.append(f"{source} waterfall raw endpoint={start}; published {raw_spread}")
    if normalized_spread is not None and not spreads_match(end, normalized_spread):
        failures.append(f"{source} waterfall normalized endpoint={end}; published {normalized_spread}")

    previous = start
    published_start = Decimal(raw_spread) if raw_spread is not None else start
    published_end = Decimal(normalized_spread) if normalized_spread is not None else end
    effect_sum = Decimal(0)
    for step in steps:
        before = Decimal(step["spread_before"])
        after = Decimal(step["spread_after"])
        effect = Decimal(step["effect"])
        if not spreads_match(before, previous):
            failures.append(
                f"{source} waterfall discontinuity at {step['step']}: {before} vs {previous}"
            )
        expected_effect = exact_difference(after, before)
        if not spreads_match(effect, expected_effect):
            failures.append(
                f"{source} waterfall effect at {step['step']}={effect}; expected {expected_effect}"
            )
        previous = after
        effect_sum = exact_difference(effect_sum, effect.copy_negate())
    expected_sum = exact_difference(published_end, published_start)
    if not spreads_match(effect_sum, expected_sum):
        failures.append(f"{source} waterfall effect sum={effect_sum}; expected {expected_sum}")
    return failures


def validate_preset(preset_id: str) -> list[str]:
    preset = load_preset(preset_id)
    expected = preset.expected
    direct = audit_bundle(preset.bundle)
    result, report, _ = run_audit(
        (preset.directory / "returns.csv").read_text(encoding="utf-8"),
        (preset.directory / "contract.json").read_text(encoding="utf-8"),
    )
    failures = []
    if result != direct:
        failures.append("audit_bundle and run_audit returned different audit results")

    for source, verdict in (("audit", direct.verdict), ("report", report["verdict"])):
        if verdict != expected["expected_verdict"]:
            failures.append(f"{source} verdict={verdict}; expected {expected['expected_verdict']}")

    # BM-E and BM-F each supply one spread for their matching source and target bases.
    shared_spread = expected.get("geometric_spread", expected.get("spread"))
    for field in ("raw_spread", "normalized_spread"):
        expected_value = expected.get(field, shared_spread)
        for source, actual in (
            ("audit", getattr(direct, field)),
            ("report", report["cumulative"][field]),
        ):
            if not spreads_match(actual, expected_value):
                failures.append(f"{source} {field}={actual}; expected {expected_value}")

    audit_date = direct.first_divergence_date
    for source, actual in (
        ("audit", audit_date.isoformat() if audit_date is not None else None),
        ("report", report["reconciliation"]["first_divergence_date"]),
    ):
        expected_date = expected["first_divergence_date"]
        if actual != expected_date:
            failures.append(f"{source} first divergence={actual}; expected {expected_date}")

    for source, actual in (("audit", direct.evidence_level), ("report", report["evidence_level"])):
        expected_level = expected["expected_evidence_level"]
        if actual != expected_level:
            failures.append(f"{source} evidence_level={actual}; expected {expected_level}")

    expected_fields = set(expected["difference_fields"])
    for source, actual_fields in (
        ("audit", {difference.field for difference in direct.differences}),
        ("report", {difference["field"] for difference in report["differences"]}),
    ):
        if actual_fields != expected_fields:
            failures.append(
                f"{source} difference fields={sorted(actual_fields)}; expected {sorted(expected_fields)}"
            )

    waterfall = report["waterfall"]
    if waterfall["order"] != WATERFALL_ORDER:
        failures.append(f"report waterfall order={waterfall['order']}; expected {WATERFALL_ORDER}")
    expected_order = expected["waterfall_step_order"]
    failures.extend(validate_waterfall(
        "audit", [step.model_dump() for step in direct.waterfall], expected_order,
        direct.raw_spread, direct.normalized_spread,
    ))
    failures.extend(validate_waterfall(
        "report", waterfall["steps"], expected_order,
        report["cumulative"]["raw_spread"], report["cumulative"]["normalized_spread"],
    ))
    return failures


def main() -> int:
    passed = 0
    for preset_id in PRESET_IDS:
        try:
            failures = validate_preset(preset_id)
        except Exception as exc:
            failures = [f"{type(exc).__name__}: {exc}"]
        if failures:
            print(f"{preset_id} FAIL — {'; '.join(failures)}")
        else:
            print(f"{preset_id} PASS")
            passed += 1
    print(f"Summary: {passed}/{len(PRESET_IDS)} passed")
    return int(passed != len(PRESET_IDS))


if __name__ == "__main__":
    raise SystemExit(main())
```


## `src/basismatch/__init__.py`
```
"""BasisMatch — return-definition contract auditor (P049).

Package marker only in T001; business modules arrive in later tasks.
"""

__version__ = "0.1.0"
```


## `src/basismatch/alignment.py`
```
"""Compare complete date sets without filling or dropping observations."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .models import ReturnRow
from .validation import _validate_series_rows


@dataclass(frozen=True)
class AlignmentResult:
    """Date differences and the full span covered by either series."""

    ok: bool
    strategy_only: list[date]
    benchmark_only: list[date]
    first_date: date
    last_date: date
    strategy_count: int
    benchmark_count: int


def check_exact_date_sets(
    strategy_rows: Sequence[ReturnRow], benchmark_rows: Sequence[ReturnRow]
) -> AlignmentResult:
    """Require identical date coverage under book §5.4."""
    _validate_series_rows(strategy_rows, "strategy")
    _validate_series_rows(benchmark_rows, "benchmark")
    strategy_dates = {row.date for row in strategy_rows}
    benchmark_dates = {row.date for row in benchmark_rows}
    return AlignmentResult(
        ok=strategy_dates == benchmark_dates,
        strategy_only=sorted(strategy_dates - benchmark_dates),
        benchmark_only=sorted(benchmark_dates - strategy_dates),
        first_date=min(strategy_rows[0].date, benchmark_rows[0].date),
        last_date=max(strategy_rows[-1].date, benchmark_rows[-1].date),
        strategy_count=len(strategy_rows),
        benchmark_count=len(benchmark_rows),
    )
```


## `src/basismatch/app.py`
```
"""Local Streamlit entry point for BasisMatch."""

from typing import NamedTuple

import streamlit as st

from basismatch import io
from basismatch.decimal_math import cumulative_series
from basismatch.models import AuditBundle, AuditResult, AuditTarget, ContractFile, NormalizedRow
from basismatch.presets import PRESET_IDS, examples_dir
from basismatch.ui_components import (
    build_curve_data,
    curves_figure,
    render_contract_cards,
    render_difference_matrix,
    render_evidence,
    render_verdict,
    waterfall_figure,
)

_TITLE = "BasisMatch — Return-Definition Contract Auditor"
_STALE_MESSAGE = "Inputs changed — results are stale. Run audit again."
_UPLOAD_OPTION = "Upload files"
_ORDER_CAPTION = (
    "Attribution effects depend on the frozen step order "
    "(dividend basis → withholding → fee → FX → compounding); effects are not order-independent."
)


class AuditSnapshot(NamedTuple):
    result: AuditResult
    report: dict
    contract: ContractFile | None
    normalized_rows: list[NormalizedRow] | None
    curve_data: dict


class PreparedExports(NamedTuple):
    report_json: str
    normalized_csv: str | None


def _reset() -> None:
    state = st.session_state
    state.upload_generation = state.get("upload_generation", 0) + 1
    state.source = _UPLOAD_OPTION
    for key in ("input_key", "inputs", "bundle", "audit", "prepared_exports", "error", "stale", "phase"):
        state.pop(key, None)


def _load_inputs(preset_id: str | None, uploads: tuple[bytes | None, bytes | None]) -> None:
    """Validate changed inputs and retain the last audit as a snapshot."""
    state = st.session_state
    input_key = preset_id, uploads
    if input_key == state.get("input_key"):
        return

    state.pop("prepared_exports", None)
    state.update(
        input_key=input_key, inputs=None, bundle=None, stale=state.get("audit") is not None,
        phase="EMPTY", error=None,
    )
    try:
        if preset_id is not None:
            directory = examples_dir() / preset_id
            returns_bytes = (directory / "returns.csv").read_bytes()
            contract_bytes = (directory / "contract.json").read_bytes()
        else:
            returns_bytes, contract_bytes = uploads
        if returns_bytes is None or contract_bytes is None:
            return

        inputs = tuple(contents.decode("utf-8", errors="surrogateescape")
                       for contents in (returns_bytes, contract_bytes))
        try:
            state.bundle = io.load_bundle(*inputs)
        except ValueError:
            # The audit turns input diagnostics into a downloadable report.
            pass
        state.inputs = inputs
        state.phase = "READY"
    except Exception:
        state.update(phase="ERROR", error="BasisMatch could not load the selected inputs.")


def _curve_data_for_audit(
    bundle: AuditBundle | None, normalized_rows: list[NormalizedRow], *, show_raw: bool,
) -> dict:
    if bundle is None or not show_raw:
        return build_curve_data(normalized_rows)
    strategy, benchmark = bundle.series_inputs()
    strategy_returns = [row.period_return for row in strategy.rows]
    benchmark_returns = [row.period_return for row in benchmark.rows]
    return build_curve_data(
        normalized_rows,
        cumulative_series(strategy_returns),
        cumulative_series(benchmark_returns),
        [row.date for row in strategy.rows],
        raw_period_returns=(strategy_returns, benchmark_returns),
    )


def _run_audit() -> None:
    state = st.session_state
    state.phase = "AUDITING"
    try:
        with st.spinner("Auditing locally…"):
            result, report, normalized_rows = io.run_audit_data(*state.inputs)
            curve_data = _curve_data_for_audit(
                state.bundle, normalized_rows or [],
                show_raw=report["cumulative"]["raw_spread"] is not None,
            )
    except Exception:
        state.update(
            phase="ERROR",
            error="The local audit could not finish. Check the inputs and run it again.",
        )
        return

    contract = state.bundle.contract if state.bundle is not None else None
    state.audit = AuditSnapshot(result, report, contract, normalized_rows, curve_data)
    state.pop("prepared_exports", None)
    state.update(phase="RESULT", stale=False, error=None)


def _render_sidebar() -> None:
    state = st.session_state
    with st.sidebar:
        st.header("Import")
        source = st.selectbox(
            "Input source / synthetic preset", (_UPLOAD_OPTION, *PRESET_IDS), key="source",
        )
        using_preset = source != _UPLOAD_OPTION
        generation = state.get("upload_generation", 0)
        returns_file = st.file_uploader(
            "returns.csv", type="csv", key=f"returns_{generation}",
            max_upload_size=5, disabled=using_preset,
        )
        contract_file = st.file_uploader(
            "contract.json", type="json", key=f"contract_{generation}",
            max_upload_size=5, disabled=using_preset,
        )
        uploads = (
            returns_file.getvalue() if returns_file is not None and not using_preset else None,
            contract_file.getvalue() if contract_file is not None and not using_preset else None,
        )
        _load_inputs(source if using_preset else None, uploads)

        if st.button("Run audit", type="primary", disabled=state.inputs is None):
            _run_audit()
        st.button("Reset", on_click=_reset)

        st.subheader("Templates")
        directory = examples_dir() / "templates"
        for filename, mime in (
            ("returns_template.csv", "text/csv"),
            ("contract_template.json", "application/json"),
        ):
            st.download_button(
                f"Download {filename}", (directory / filename).read_bytes(),
                file_name=filename, mime=mime, on_click="ignore",
            )


def _target_summary(target: AuditTarget) -> str:
    return (
        f"Base currency {target.base_currency} · Return basis {target.return_basis} · "
        f"Fee basis {target.fee_basis} · Compounding {target.compounding}"
    )


def _render_charts(audit: AuditSnapshot) -> None:
    result = audit.result
    st.subheader("Return curves")
    if not audit.normalized_rows:
        st.info("Normalized curves are unavailable for this audit. See Evidence for details.")
    curves = curves_figure(audit.curve_data)
    if curves is not None:
        st.caption("The return paths share a starting index of 100 for comparison.")
        if "raw_strategy" in audit.curve_data["series"] and not result.raw_spread_comparable:
            st.caption(
                "Raw curves use each source's declared return definition "
                "(source-basis diagnostic); the definitions differ."
            )
        if result.first_divergence_date is not None:
            marker = result.first_divergence_date.isoformat()
            curves.add_vline(x=marker, line_color="#808080", line_dash="dot")
            st.caption(f"First divergence date · {marker}")
        st.plotly_chart(curves, config={"displaylogo": False})

    st.subheader("Spread attribution")
    waterfall, _ = waterfall_figure(
        result.waterfall, result.raw_spread, result.normalized_spread,
        raw_spread_comparable=result.raw_spread_comparable,
    )
    if waterfall is None:
        st.info("Waterfall attribution is unavailable for this audit.")
        return
    st.plotly_chart(waterfall, config={"displaylogo": False})
    st.caption(_ORDER_CAPTION)
    if result.raw_spread is None:
        st.caption("Source spread is the attribution starting value in the source currencies.")
    elif result.raw_spread != result.waterfall[0].spread_before:
        st.caption("Source spread uses each source’s declared compounding convention.")


def _render_audit() -> None:
    state = st.session_state
    audit = state.audit
    result, report, contract = audit.result, audit.report, audit.contract
    if contract is not None:
        if state.stale:
            st.caption(f"Target for stale results · {_target_summary(contract.to_audit_target())}")
        render_contract_cards(contract.series.strategy, contract.series.benchmark)
    render_difference_matrix(result)
    render_verdict(result)
    _render_charts(audit)
    render_evidence(result, report["reconciliation"]["max_abs_error"], audit.normalized_rows or [])

    st.subheader("Downloads")
    if st.button("Prepare export files", disabled=state.stale) and not state.stale:
        rows = audit.normalized_rows
        state.prepared_exports = PreparedExports(
            io.report_to_json(report),
            io.normalized_to_csv_text(rows) if rows is not None else None,
        )
    prepared = state.get("prepared_exports")
    if prepared is not None and not state.stale:
        st.download_button(
            "Download audit_report.json", prepared.report_json, file_name="audit_report.json",
            mime="application/json", on_click="ignore",
        )
        st.download_button(
            "Download normalized_returns.csv", prepared.normalized_csv or "",
            file_name="normalized_returns.csv", mime="text/csv", on_click="ignore",
            disabled=prepared.normalized_csv is None,
        )
    if state.stale:
        st.caption("Run the audit again to enable downloads for the current inputs.")
    elif audit.normalized_rows is None:
        st.caption("Normalized returns are unavailable for this audit.")


def main() -> None:
    st.set_page_config(page_title=_TITLE, layout="wide")
    st.title(_TITLE)
    _render_sidebar()
    state = st.session_state

    audit = state.get("audit")
    status = audit.result.verdict if audit else "NO AUDIT YET"
    if state.stale:
        status = f"{status} (STALE)"
    st.markdown(f"**LOCAL / NO TELEMETRY** · **{status}**")
    if state.bundle is not None:
        st.caption(f"Current target · {_target_summary(state.bundle.contract.to_audit_target())}")
    else:
        st.caption("Current target · —")

    if state.stale:
        st.warning(_STALE_MESSAGE)
    if state.phase == "ERROR" and state.error:
        st.error(state.error)

    if audit:
        _render_audit()
    elif state.phase == "READY" and state.bundle is not None:
        series = state.bundle.contract.series
        render_contract_cards(series.strategy, series.benchmark)
    elif state.phase == "EMPTY":
        st.info("Upload returns.csv and contract.json or select a synthetic preset to start.")


if __name__ == "__main__":
    main()
```
