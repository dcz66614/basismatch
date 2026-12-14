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
