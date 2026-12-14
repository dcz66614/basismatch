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
