# Review Pack 09

## `src/basismatch/models.py`
```
"""BasisMatch data contracts and structural input validation.

The date uniqueness and order check enforces both rules within each series.
Violations are structural errors (INVALID under implementation plan 4.4.1).
Cross-series date-set verdicts are deferred to T004.
Gross dividend yield must be finite, with no sign bound in project spec 6.6.
Decimal validation rejects float to keep binary floating point out of the core
as required by project spec 6.6.
JSON contract returns must use decimal strings in the published wire format.
Programmatic models also accept int and Decimal inputs for internal calculations.
"""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO
from typing import Annotated, Literal, TypeVar

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, ValidationError,
    field_validator, model_serializer,
)

from .currencies import ISO_4217_CODES

ReturnBasis = Literal["price", "gross_total", "net_total"]
FeeBasis = Literal["gross", "net"]
Verdict = Literal[
    "MATCH_DECLARED",
    "RECONCILED",
    "MISMATCH_UNRESOLVED",
    "UNKNOWN",
    "INVALID",
]
SeriesId = Literal["strategy", "benchmark"]
_DECIMAL_STRING = re.compile(r"^-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?$")
# Bound input magnitude, scale, and coefficient size before doing arithmetic.
_MAX_ABS_ADJUSTED_EXPONENT = 100
_MAX_ABS_DECIMAL_EXPONENT = 100
_MAX_DECIMAL_DIGITS = 80
_Model = TypeVar("_Model", bound=BaseModel)


def _parse_finite_decimal(value: object) -> Decimal:
    # Fast paths keep subclass stripping: exact Decimals pass through,
    # subclasses are rebuilt from their true tuple.
    if type(value) is Decimal:
        if not value.is_finite():
            raise ValueError("Decimal values must be finite")
        return value
    if isinstance(value, Decimal):
        number = Decimal(Decimal.as_tuple(value))
        if not number.is_finite():
            raise ValueError("Decimal values must be finite")
        return number
    if type(value) is int:
        return Decimal(value)
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("Expected a decimal string, integer, or Decimal")
    if isinstance(value, str) and not _DECIMAL_STRING.fullmatch(value):
        raise ValueError("Expected a decimal string in the contract format")
    try:
        number = Decimal(value)
    except InvalidOperation:
        pass
    else:
        if not number.is_finite():
            raise ValueError("Decimal values must be finite")
        return number
    raise ValueError("Invalid decimal value") from None


def _parse_decimal(value: object) -> Decimal:
    number = _parse_finite_decimal(value)
    _, digits, exponent = number.as_tuple()
    if (
        abs(exponent) > _MAX_ABS_DECIMAL_EXPONENT
        or len(digits) > _MAX_DECIMAL_DIGITS
        or (not number.is_zero() and abs(number.adjusted()) > _MAX_ABS_ADJUSTED_EXPONENT)
    ):
        raise ValueError("Decimal value is outside the supported range")
    return number


def _serialize_decimal_json(value: object) -> str:
    # Use the stored content even for subclasses, and refuse floats and bools
    # so serialization cannot turn invalid values into valid decimal strings.
    if type(value) is Decimal:
        return str(value)
    if isinstance(value, Decimal):
        return str(Decimal(Decimal.as_tuple(value)))
    if isinstance(value, str):
        text = str.__str__(value)
        if _DECIMAL_STRING.fullmatch(text):
            return text
    if isinstance(value, int) and not isinstance(value, bool):
        return str(Decimal(value))
    raise ValueError("Expected a Decimal value")


StrictDecimal = Annotated[
    Decimal,
    BeforeValidator(_parse_decimal),
    PlainSerializer(_serialize_decimal_json, return_type=str, when_used="json"),
]
# Computed cumulatives and exact residuals can exceed the input bounds.
ComputedDecimal = Annotated[
    Decimal,
    BeforeValidator(_parse_finite_decimal),
    PlainSerializer(_serialize_decimal_json, return_type=str, when_used="json"),
]
PeriodicReturn = Annotated[StrictDecimal, Field(gt=Decimal("-1"))]


def _validate_iso4217_code(value: str) -> str:
    if value not in ISO_4217_CODES:
        raise ValueError("Currency code is not a current ISO 4217 code")
    return value


CurrencyCode = Annotated[
    str, Field(pattern=r"^[A-Z]{3}$"), AfterValidator(_validate_iso4217_code)
]
# Use the same whitespace rules as Python's Draft 2020-12 schema validator.
NonEmptyString = Annotated[str, Field(min_length=1, pattern=re.compile(r"\S"))]


class ReturnRow(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    date: date
    series_id: SeriesId
    period_return: PeriodicReturn
    price_return: PeriodicReturn | None = None
    gross_dividend_yield: StrictDecimal | None = None
    withholding_tax_rate: Annotated[StrictDecimal, Field(ge=0, le=1)] | None = None
    fx_rate_start: Annotated[StrictDecimal, Field(gt=0)] | None = None
    fx_rate_end: Annotated[StrictDecimal, Field(gt=0)] | None = None
    fee_drag: Annotated[StrictDecimal, Field(ge=0)] | None = None


class SeriesContract(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    label: str | None = None
    return_basis: ReturnBasis
    fee_basis: FeeBasis
    currency: CurrencyCode
    calendar_id: NonEmptyString
    valuation_cutoff: NonEmptyString
    source_name: NonEmptyString
    fx_fixing: str | None = None
    methodology_url: str | None = None
    reported_cumulative_return: StrictDecimal | None = None
    reported_cumulative_method: Literal["geometric", "arithmetic_sum"] | None = None

    @field_validator("label", "fx_fixing", "methodology_url")
    @classmethod
    def _blank_metadata_is_absent(cls, value: str | None) -> str | None:
        return value if value and value.strip() else None

    @model_serializer(mode="wrap", when_used="json")
    def _serialize_wire(self, serialize):
        data = serialize(self)
        for field in ("reported_cumulative_return", "reported_cumulative_method"):
            if data.get(field) is None:
                data.pop(field, None)
        return data


class TargetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    return_basis: ReturnBasis
    fee_basis: FeeBasis
    compounding: Literal["geometric"] = "geometric"


class AuditTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    base_currency: CurrencyCode
    return_basis: ReturnBasis
    fee_basis: FeeBasis
    compounding: Literal["geometric"] = "geometric"


class SeriesMap(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    strategy: SeriesContract
    benchmark: SeriesContract


class ContractFile(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, validate_assignment=True)

    schema_version: Literal["basismatch.contract/1"] = Field(alias="schema")
    frequency: Literal["daily"]
    date_semantics: Literal["period_end"]
    calendar_policy: Literal["exact"]
    base_currency: CurrencyCode
    target: TargetSpec
    series: SeriesMap

    def to_audit_target(self) -> AuditTarget:
        return AuditTarget(
            base_currency=self.base_currency,
            return_basis=self.target.return_basis,
            fee_basis=self.target.fee_basis,
            compounding=self.target.compounding,
        )


class ContractDifference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    strategy_value: str | None
    benchmark_value: str | None
    severity: Literal["low", "medium", "high"]
    normalizable: bool
    required_evidence: list[str] = Field(default_factory=list)


class WaterfallStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: Literal["dividend_basis", "withholding", "fee", "fx", "compounding"]
    effect: ComputedDecimal
    spread_before: ComputedDecimal
    spread_after: ComputedDecimal


class AuditResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Verdict
    raw_spread: ComputedDecimal | None = None
    raw_spread_comparable: bool = False
    normalized_spread: ComputedDecimal | None = None
    evidence_level: Literal[
        "declaration_only", "component_reconciled", "insufficient", "invalid"
    ]
    differences: list[ContractDifference] = Field(default_factory=list)
    waterfall: list[WaterfallStep] = Field(default_factory=list)
    first_divergence_date: date | None = None
    warnings: list[str] = Field(default_factory=list)
    max_reconstruction_error: ComputedDecimal | None = None

    @property
    def raw_spread_basis(self) -> Literal["comparable", "source_basis_diagnostic"]:
        return "comparable" if self.raw_spread_comparable else "source_basis_diagnostic"


class NormalizedRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    strategy_return: ComputedDecimal
    benchmark_return: ComputedDecimal
    strategy_cumulative: ComputedDecimal
    benchmark_cumulative: ComputedDecimal
    active_spread: ComputedDecimal


class NormalizedSeriesRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    period_return: ComputedDecimal
    cumulative_return: ComputedDecimal


class SeriesInput(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    contract: SeriesContract
    rows: list[ReturnRow]


class AuditBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    contract: ContractFile
    returns: list[ReturnRow]

    @property
    def strategy_rows(self) -> list[ReturnRow]:
        return [row for row in self.returns if row.series_id == "strategy"]

    @property
    def benchmark_rows(self) -> list[ReturnRow]:
        return [row for row in self.returns if row.series_id == "benchmark"]

    def series_inputs(self) -> tuple[SeriesInput, SeriesInput]:
        return (
            SeriesInput(contract=self.contract.series.strategy, rows=self.strategy_rows),
            SeriesInput(contract=self.contract.series.benchmark, rows=self.benchmark_rows),
        )


_REQUIRED_COLUMNS: frozenset[str] = frozenset({"date", "series_id", "period_return"})
_OPTIONAL_COLUMNS: frozenset[str] = frozenset(
    {
        "price_return",
        "gross_dividend_yield",
        "withholding_tax_rate",
        "fx_rate_start",
        "fx_rate_end",
        "fee_drag",
    }
)


def parse_returns_csv(text: str) -> list[ReturnRow]:
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    rows: list[ReturnRow] = []
    try:
        header = next(reader, [])
        if len(set(header)) != len(header):
            raise ValueError("CSV line 1 has duplicate column names")
        unknown = set(header) - (_REQUIRED_COLUMNS | _OPTIONAL_COLUMNS)
        if unknown:
            raise ValueError("CSV line 1 has unknown columns")
        missing = _REQUIRED_COLUMNS - set(header)
        if missing:
            raise ValueError(f"CSV line 1 is missing required columns: {', '.join(sorted(missing))}")
        date_column = header.index("date")
        for cells in reader:
            if not cells:
                continue
            if len(cells) != len(header):
                raise ValueError(f"CSV line {reader.line_num} has the wrong number of cells")
            values = {
                column: None if column in _OPTIONAL_COLUMNS and cell == "" else cell
                for column, cell in zip(header, cells, strict=True)
            }
            for column in sorted(_REQUIRED_COLUMNS):
                if not values[column]:
                    raise ValueError(f"CSV line {reader.line_num}: {column} is empty")
            date_text = cells[date_column]
            try:
                canonical_date = date.fromisoformat(date_text).isoformat()
            except ValueError:
                canonical_date = None
            if canonical_date != date_text:
                raise ValueError(f"CSV line {reader.line_num}: date must use YYYY-MM-DD format") from None
            try:
                rows.append(ReturnRow.model_validate(values))
            except ValidationError as exc:
                issues = exc.errors(include_input=False, include_context=False, include_url=False)
                detail = "; ".join(f"{issue['loc'][0]} ({issue['type']})" for issue in issues)
            else:
                continue
            # Raising after the handler avoids retaining the raw input in __context__.
            raise ValueError(f"CSV line {reader.line_num}: {detail}") from None
    except csv.Error:
        pass
    else:
        return rows
    raise ValueError(f"CSV line {max(1, reader.line_num)}: invalid CSV structure") from None


def parse_contract_json(text: str) -> ContractFile:
    data = decode_contract_json(text)
    try:
        return validate_contract_wire(data)
    except ValidationError as exc:
        diagnostic = format_contract_issues(contract_validation_issues(exc))
    raise ValueError(diagnostic) from None


def contract_validation_issues(exc: ValidationError) -> list[tuple[tuple[str | int, ...], str]]:
    issues = []
    for issue in exc.errors(include_input=False, include_context=False, include_url=False):
        location, error_type = issue["loc"], issue["type"]
        if error_type == "extra_forbidden":
            location = location[:-1]  # Unknown keys can contain arbitrary input.
        issues.append((location, error_type))
    return issues


def json_revalidated(model: type[_Model], instance: object) -> _Model:
    if not isinstance(instance, model):
        raise ValueError(f"Expected a {model.__name__} instance.")

    # Python-mode dumps preserve subclasses that can misreport order or equality.
    # JSON encodes the calendar dates, decimals, and text as plain strings, and
    # validation reconstructs the fields using their declared types.
    try:
        # Use the class method to avoid shadowed instance attributes and suppress
        # serializer warnings that could include input values.
        data = model.model_dump_json(instance, by_alias=False, warnings=False)
    except Exception:
        pass
    else:
        try:
            return model.model_validate_json(data)
        except ValidationError as exc:
            detail = "; ".join(
                f"{'.'.join(map(str, location)) or 'root'} ({kind})"
                for location, kind in contract_validation_issues(exc)
            )
        except Exception:
            detail = "root (validation_error)"
        raise ValueError(f"Invalid {model.__name__}: {detail}") from None
    # Raise outside the handlers to avoid retaining raw input in exception context.
    raise ValueError(f"Invalid {model.__name__}: root (serialization_error)") from None


def format_contract_issues(issues: Iterable[tuple[tuple[str | int, ...], str]]) -> str:
    details = [f"{'.'.join(map(str, location)) or 'root'} ({kind})" for location, kind in issues]
    return f"contract.json: {'; '.join(details)}"


_DUPLICATE_OBJECT = object()
_CONTRACT_PATH_FIELDS = {
    "$": {field.alias or name for name, field in ContractFile.model_fields.items()},
    "$.target": TargetSpec.model_fields,
    "$.series": SeriesMap.model_fields,
    "$.series.strategy": SeriesContract.model_fields,
    "$.series.benchmark": SeriesContract.model_fields,
}


def _decode_object(pairs: list[tuple[str, object]]) -> object:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            return _DUPLICATE_OBJECT
        result[key] = value
    return result


def _duplicate_object_path(data: object, path: str = "$") -> str | None:
    # The hook runs bottom-up. Recover the containing path after decoding,
    # using wildcards for unknown member names that may contain private text.
    if data is _DUPLICATE_OBJECT:
        return path
    if isinstance(data, dict):
        fields = _CONTRACT_PATH_FIELDS.get(path, ())
        for key, value in data.items():
            if duplicate := _duplicate_object_path(value, f"{path}.{key if key in fields else '*'}"):
                return duplicate
    elif isinstance(data, list):
        for index, value in enumerate(data):
            if duplicate := _duplicate_object_path(value, f"{path}[{index}]"):
                return duplicate
    return None


def decode_contract_json(text: str) -> object:
    try:
        data = json.loads(text, object_pairs_hook=_decode_object)
        duplicate = _duplicate_object_path(data)
    except (ValueError, RecursionError):
        pass
    else:
        if duplicate is not None:
            raise ValueError(f"contract.json: {duplicate} (duplicate_member)")
        return data
    raise ValueError("contract.json: invalid JSON") from None


def validate_contract_wire(data: object) -> ContractFile:
    """Validate raw JSON types before constructing the internal model."""
    if isinstance(data, dict):
        # Internal construction also accepts the Python field name.
        if "schema" not in data:
            raise ValueError("contract.json: schema (missing)")
        _check_wire_strings(
            data, "", ("schema", "frequency", "date_semantics", "calendar_policy", "base_currency")
        )
        target = data.get("target")
        if isinstance(target, dict):
            # Plan 5.3 requires compounding on the wire. Its omission is a
            # structural error. Plan 4.4.2 reserves UNKNOWN for declarations
            # that prevent judging comparability.
            if "compounding" not in target:
                raise ValueError("contract.json: target.compounding (missing)")
            _check_wire_strings(target, "target.", ("return_basis", "fee_basis", "compounding"))
        series = data.get("series")
        if isinstance(series, dict):
            for series_id in ("strategy", "benchmark"):
                side = series.get(series_id)
                if not isinstance(side, dict):
                    continue
                prefix = f"series.{series_id}."
                _check_wire_strings(
                    side, prefix,
                    ("return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff",
                     "source_name", "reported_cumulative_method"),
                )
                if "reported_cumulative_return" in side:
                    value = side["reported_cumulative_return"]
                    if not isinstance(value, str) or not _DECIMAL_STRING.fullmatch(value):
                        raise ValueError(
                            f"contract.json: {prefix}reported_cumulative_return (decimal_string)"
                        )
    return ContractFile.model_validate(data)


def _check_wire_strings(data: dict, prefix: str, fields: tuple[str, ...]) -> None:
    for field in fields:
        if field in data and not isinstance(data[field], str):
            raise ValueError(f"contract.json: {prefix}{field} (string_type)")


def check_date_uniqueness_and_order(rows: Iterable[ReturnRow]) -> None:
    seen_ordinals: dict[SeriesId, set[int]] = {"strategy": set(), "benchmark": set()}
    previous_ordinals: dict[SeriesId, int] = {}
    for row in rows:
        # The base method gives an ordinal a date subclass cannot misreport in comparisons.
        ordinal = date.toordinal(row.date)
        seen = seen_ordinals[row.series_id]
        if ordinal in seen:
            raise ValueError(f"Duplicate date in the {row.series_id} series")
        previous = previous_ordinals.get(row.series_id)
        if previous is not None and ordinal <= previous:
            raise ValueError(f"Dates must be strictly increasing in the {row.series_id} series")
        seen.add(ordinal)
        previous_ordinals[row.series_id] = ordinal


def date_set_differences(rows: Iterable[ReturnRow]) -> tuple[list[date], list[date]]:
    dates: dict[SeriesId, set[date]] = {"strategy": set(), "benchmark": set()}
    for row in rows:
        dates[row.series_id].add(row.date)
    return (
        sorted(dates["strategy"] - dates["benchmark"]),
        sorted(dates["benchmark"] - dates["strategy"]),
    )
```


## `src/basismatch/presets.py`
```
"""Built-in synthetic scenarios BM-A..BM-G (PROJECT_BOOK section 10.1).

Each preset directory under examples/ holds returns.csv, contract.json and
expected.json. Loading parses and structurally validates the inputs; it does
not run any audit logic (that arrives in T004+).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basismatch.models import (
    AuditBundle,
    ContractFile,
    ReturnRow,
    check_date_uniqueness_and_order,
    parse_contract_json,
    parse_returns_csv,
)

PRESET_IDS: tuple[str, ...] = ("BM-A", "BM-B", "BM-C", "BM-D", "BM-E", "BM-F", "BM-G")


@dataclass(frozen=True)
class Preset:
    preset_id: str
    contract: ContractFile
    rows: list[ReturnRow]
    expected: dict[str, Any]
    directory: Path

    @property
    def bundle(self) -> AuditBundle:
        return AuditBundle(contract=self.contract, returns=self.rows)


def examples_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "examples"


def load_preset(preset_id: str) -> Preset:
    if preset_id not in PRESET_IDS:
        raise ValueError(f"Unknown preset {preset_id!r}; expected one of {PRESET_IDS}")
    directory = examples_dir() / preset_id
    contract = parse_contract_json((directory / "contract.json").read_text(encoding="utf-8"))
    rows = parse_returns_csv((directory / "returns.csv").read_text(encoding="utf-8"))
    check_date_uniqueness_and_order(rows)
    expected = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
    return Preset(
        preset_id=preset_id,
        contract=contract,
        rows=rows,
        expected=expected,
        directory=directory,
    )


def load_all_presets() -> list[Preset]:
    return [load_preset(preset_id) for preset_id in PRESET_IDS]
```


## `src/basismatch/ui_components.py`
```
"""Display data, Plotly charts, and Streamlit views for an audit."""

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from itertools import repeat

import plotly.graph_objects as go

from basismatch.decimal_math import quantize_for_report, spread
from basismatch.io import _redact_local_paths, _sanitize_url_field
from basismatch.models import AuditResult, NormalizedRow, SeriesContract, WaterfallStep

_UNKNOWN = "UNKNOWN / NEEDS DATA"
_CARD_FIELDS = {
    "return_basis": "Return basis (dividends)",
    "fee_basis": "Fee basis",
    "currency": "Currency",
    "fx_fixing": "FX fixing",
    "calendar_id": "Calendar",
    "valuation_cutoff": "Valuation cutoff",
    "source_name": "Source",
    "reported_cumulative_method": "Reported compounding",
}
_EVIDENCE_COLUMNS = {
    "date": "Period end",
    "strategy_return": "Strategy period return",
    "benchmark_return": "Benchmark period return",
    "strategy_cumulative": "Strategy cumulative return",
    "benchmark_cumulative": "Benchmark cumulative return",
    "active_spread": "Active spread",
}
_STEP_LABELS = {
    "dividend_basis": "Dividend basis",
    "withholding": "Withholding",
    "fee": "Fee",
    "fx": "FX",
    "compounding": "Compounding",
}


def evidence_rows(
    result: AuditResult, normalized_rows: Sequence[NormalizedRow] | None,
) -> list[dict[str, str]]:
    if result.verdict not in ("RECONCILED", "MATCH_DECLARED"):
        return []
    return [
        {
            "date": row.date.isoformat(),
            **{
                field: quantize_for_report(getattr(row, field))
                for field in _EVIDENCE_COLUMNS if field != "date"
            },
        }
        for row in normalized_rows or ()
    ]


def build_curve_data(
    normalized_rows: Sequence[NormalizedRow] | None,
    raw_s: Sequence[Decimal] | None = None,
    raw_b: Sequence[Decimal] | None = None,
    dates: Sequence[date] | None = None,
    *,
    raw_period_returns: tuple[Sequence[Decimal], Sequence[Decimal]] | None = None,
) -> dict:
    """Prepare Decimal return and rebased values without rounding to floats."""
    rows = normalized_rows or ()
    date_values = dates if dates is not None else [row.date for row in rows]
    data = {"dates": [day.isoformat() for day in date_values], "series": {}}
    if rows:
        if list(date_values) != [row.date for row in rows]:
            raise ValueError("Curve dates must match the normalized dates.")
        for series in ("strategy", "benchmark"):
            data["series"][f"normalized_{series}"] = _curve_series(
                [getattr(row, f"{series}_return") for row in rows],
                [getattr(row, f"{series}_cumulative") for row in rows],
                [row.active_spread for row in rows],
            )
    if raw_s is not None and raw_b is not None:
        if len(raw_s) != len(date_values) or len(raw_b) != len(date_values):
            raise ValueError("Raw curves must have one cumulative value per date.")
        if date_values:
            raw_spreads = [spread(left, right) for left, right in zip(raw_s, raw_b, strict=True)]
            for index, (series, cumulative) in enumerate(
                (("strategy", raw_s), ("benchmark", raw_b))
            ):
                periods = raw_period_returns[index] if raw_period_returns is not None else None
                if periods is not None and len(periods) != len(date_values):
                    raise ValueError("Raw curves must have one period return per date.")
                data["series"][f"raw_{series}"] = _curve_series(periods, cumulative, raw_spreads)
    return data


def _curve_series(
    periods: Sequence[Decimal] | None, cumulative: Sequence[Decimal], spreads: list[Decimal],
) -> dict[str, list | None]:
    return {
        "period_return": list(periods) if periods is not None else None,
        "cumulative": list(cumulative),
        "rebased": [100 * (1 + value) for value in cumulative],
        "spread": spreads,
    }


def curves_figure(data: dict) -> go.Figure | None:
    if not data["series"]:
        return None

    figure = go.Figure()
    for name, series in data["series"].items():
        basis, role = name.split("_")
        periods = series["period_return"]
        if periods is None:
            periods = repeat(None, len(series["cumulative"]))
        hover_values = [
            [f"{period:.4%}" if period is not None else "Unavailable",
             f"{cumulative:.4%}", format_pp(active_spread)]
            for period, cumulative, active_spread in zip(
                periods, series["cumulative"], series["spread"], strict=True
            )
        ]
        figure.add_scatter(
            x=data["dates"], y=[float(value) for value in series["rebased"]],
            name=f"{role.title()} · {basis}",
            mode="lines+markers" if len(data["dates"]) == 1 else "lines",
            line={
                "color": "#2481cb" if role == "strategy" else "#bc6513",
                "dash": "solid" if basis == "normalized" else "dash",
            },
            customdata=hover_values,
            hovertemplate=(
                "%{x|%Y-%m-%d}<br>Period return %{customdata[0]}"
                "<br>Cumulative return %{customdata[1]}<br>Spread %{customdata[2]}"
                "<extra>%{fullData.name}</extra>"
            ),
        )
    figure.add_hline(y=100, line_color="#808080", line_dash="dot")
    figure.update_layout(
        xaxis={"title": "Period end", "type": "date"}, yaxis_title="Indexed value",
        legend={"orientation": "h", "y": 1.02}, margin={"t": 50},
    )
    return figure


def waterfall_figure(
    waterfall_steps: Sequence[WaterfallStep],
    raw_spread: Decimal | None,
    normalized_spread: Decimal | None,
    *,
    raw_spread_comparable: bool = False,
) -> tuple[go.Figure | None, dict]:
    """Plot the audit's frozen attribution steps using unrounded pp values."""
    if not waterfall_steps or normalized_spread is None:
        return None, {}

    baseline = waterfall_steps[0].spread_before
    baseline_label = "Raw spread" if raw_spread == baseline else "Source spread"
    if not raw_spread_comparable:
        baseline_label += " (source-basis diagnostic)"
    labels = [
        baseline_label,
        *(_STEP_LABELS[step.step] for step in waterfall_steps),
        "Normalized spread",
    ]
    values = [baseline, *(step.effect for step in waterfall_steps), normalized_spread]
    pp = [value * 100 for value in values]
    data = {
        "labels": labels,
        "pp": [quantize_for_report(value) for value in pp],
        "display_pp": [f"{value:+.4f}" for value in pp],
    }
    figure = go.Figure(go.Waterfall(
        x=labels,
        y=[float(value) for value in pp],
        measure=["absolute", *(["relative"] * len(waterfall_steps)), "total"],
        text=[f"{value} pp" for value in data["display_pp"]],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>%{text}<extra></extra>",
        increasing={"marker": {"color": "#168366"}},
        decreasing={"marker": {"color": "#c44e52"}},
        totals={"marker": {"color": "#51769b"}},
        connector={"line": {"color": "#808080"}},
    ))
    figure.update_layout(yaxis_title="Spread (pp)", margin={"t": 32, "b": 80})
    return figure, data


def contract_card_data(contract: SeriesContract) -> dict[str, str | None]:
    return {field: getattr(contract, field) for field in _CARD_FIELDS}


def difference_rows(result: AuditResult) -> list[dict[str, str]]:
    # Required evidence describes each dimension. The engine separately names
    # missing components in warnings, including which series is affected.
    missing = set()
    for warning in result.warnings:
        match = re.fullmatch(r"The (?:strategy|benchmark) series is missing (.+)\.", warning)
        if match:
            missing.update(match[1].split(", "))

    rows = []
    for diff in result.differences:
        evidence = ", ".join(_redact_local_paths(item) for item in diff.required_evidence)
        if evidence and (not diff.normalizable or missing.intersection(diff.required_evidence)):
            evidence = f"{_UNKNOWN} · {evidence}"
        sanitize_value = _sanitize_url_field if diff.field == "methodology_url" else _redact_local_paths
        rows.append({
            "field": _redact_local_paths(diff.field),
            "strategy_value": (
                sanitize_value(diff.strategy_value) if diff.strategy_value is not None else _UNKNOWN
            ),
            "benchmark_value": (
                sanitize_value(diff.benchmark_value) if diff.benchmark_value is not None else _UNKNOWN
            ),
            "severity": diff.severity,
            "normalizable": "Yes" if diff.normalizable else "No",
            "required_evidence": evidence or "—",
        })
    return rows


def format_pp(value: Decimal | None) -> str:
    return "—" if value is None else f"{value * 100:+.4f} pp"


def verdict_display(result: AuditResult) -> dict[str, str]:
    raw_spread = result.raw_spread if result.verdict in ("RECONCILED", "MATCH_DECLARED") else None
    raw_spread_label = "Raw spread"
    if raw_spread is not None and not result.raw_spread_comparable:
        raw_spread_label = "Raw spread (source-basis diagnostic — definitions differ, not comparable)"
    return {
        "headline": result.verdict,
        "caption": (
            "MATCH_DECLARED means the declarations agree; it does not verify upstream truth."
            if result.verdict == "MATCH_DECLARED" else ""
        ),
        "evidence_level": result.evidence_level,
        "raw_spread": format_pp(raw_spread),
        "raw_spread_label": raw_spread_label,
        "normalized_spread": format_pp(result.normalized_spread),
    }


def render_contract_cards(strategy: SeriesContract, benchmark: SeriesContract) -> None:
    import streamlit as st

    strategy_data = contract_card_data(strategy)
    benchmark_data = contract_card_data(benchmark)
    for column, name, data in zip(
        st.columns(2), ("Strategy", "Benchmark"), (strategy_data, benchmark_data), strict=True
    ):
        with column.container(border=True):
            st.subheader(name)
            for field, label in _CARD_FIELDS.items():
                label_column, value_column = st.columns(2)
                badge = " :orange[DIFFERS]" if strategy_data[field] != benchmark_data[field] else ""
                label_column.markdown(f"**{label}**{badge}")
                value_column.text(_redact_local_paths(data[field] or "—"))


def render_difference_matrix(result: AuditResult) -> None:
    import streamlit as st

    st.subheader("Difference matrix")
    rows = difference_rows(result)
    if rows:
        st.dataframe(
            rows,
            hide_index=True,
            column_config={
                "field": "Field",
                "strategy_value": "Strategy value",
                "benchmark_value": "Benchmark value",
                "severity": "Severity",
                "normalizable": "Normalizable",
                "required_evidence": "Required evidence",
            },
        )
    elif result.verdict in ("UNKNOWN", "INVALID"):
        st.info("See the evidence section for input diagnostics.")
    else:
        st.info("No contract differences reported.")


def render_verdict(result: AuditResult) -> None:
    import streamlit as st

    display = verdict_display(result)
    if result.verdict == "INVALID":
        banner = st.error
    elif result.verdict in ("UNKNOWN", "MISMATCH_UNRESOLVED"):
        banner = st.warning
    else:
        banner = st.success

    with st.container(border=True):
        banner(f"**{display['headline']}** · Evidence level: `{display['evidence_level']}`")
        raw, normalized = st.columns(2)
        raw.markdown(f"{display['raw_spread_label']} **{display['raw_spread']}**")
        normalized.markdown(f"Normalized spread **{display['normalized_spread']}**")
        if display["caption"]:
            st.caption(display["caption"])


def render_evidence(
    result: AuditResult,
    max_abs_error: str | None,
    normalized_rows: Sequence[NormalizedRow] | None = None,
) -> None:
    import streamlit as st

    first_date = result.first_divergence_date
    st.subheader("Evidence")
    st.table([
        {"Evidence": "First divergence date", "Value": first_date.isoformat() if first_date else "—"},
        {"Evidence": "Maximum absolute reconstruction error", "Value": max_abs_error or "—"},
    ])
    rows = evidence_rows(result, normalized_rows)
    if rows:
        st.dataframe(rows, hide_index=True, column_config=_EVIDENCE_COLUMNS)
    st.markdown("**Warnings**")
    if result.warnings:
        for warning in result.warnings:
            st.text(f"• {_redact_local_paths(warning)}")
    else:
        st.text("None reported.")
    required = sorted({field for diff in result.differences for field in diff.required_evidence})
    st.markdown("**Required evidence**")
    st.text(", ".join(_redact_local_paths(item) for item in required) if required else "None listed.")
```


## `src/basismatch/validation.py`
```
"""Enforce book §6.6 at the §7.2 entry points and check audit structure."""

from collections.abc import Mapping, Sequence
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .decimal_math import arithmetic_sum, geometric_cumulative, within_tolerance
from .models import (
    AuditBundle,
    AuditTarget,
    ReturnRow,
    SeriesContract,
    SeriesId,
    SeriesInput,
    check_date_uniqueness_and_order,
    contract_validation_issues,
    json_revalidated,
)

_MAX_SERIES_ROWS = 20_000
_Model = TypeVar("_Model", bound=BaseModel)


class InvalidInputError(ValueError):
    """The input violates a structural requirement."""


class UnknownMetadataError(ValueError):
    """A declaration needed to assess comparability is missing."""

    def __init__(self, message: str, *, fields: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.fields = fields


def _revalidate_model(model: type[_Model], instance: _Model) -> _Model:
    try:
        return json_revalidated(model, instance)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from None


def _validate_model(model: type[_Model], data: object) -> _Model:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        detail = "; ".join(
            f"{'.'.join(map(str, location)) or 'root'} ({kind})"
            for location, kind in contract_validation_issues(exc)
        )
    except Exception:
        detail = "root (validation_error)"
    raise InvalidInputError(f"Invalid {model.__name__}: {detail}") from None


def revalidate_bundle(bundle: AuditBundle) -> AuditBundle:
    return _revalidate_model(AuditBundle, bundle)


def revalidate_series_input(series: SeriesInput) -> SeriesInput:
    return _revalidate_model(SeriesInput, series)


def revalidate_series_args(
    rows: Sequence[ReturnRow | Mapping[str, object]], contract: SeriesContract
) -> SeriesInput:
    if not isinstance(contract, SeriesContract):
        raise InvalidInputError("Expected a SeriesContract instance.")
    # Parse row mappings as before, then recheck any existing nested models.
    series = _validate_model(SeriesInput, {"rows": rows, "contract": contract})
    return revalidate_series_input(series)


def revalidate_target(target: AuditTarget) -> AuditTarget:
    return _revalidate_model(AuditTarget, target)


def validate_series_size(count: int, series_id: SeriesId) -> None:
    if count == 0:
        raise InvalidInputError(f"The {series_id} series is empty.")
    if count > _MAX_SERIES_ROWS:
        raise InvalidInputError(f"The {series_id} series exceeds the 20,000-row limit.")


def _validate_series_rows(rows: Sequence[ReturnRow], series_id: SeriesId) -> None:
    validate_series_size(len(rows), series_id)
    try:
        check_date_uniqueness_and_order(rows)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc


def validate_series_input_structure(
    series: SeriesInput, expected_series_id: SeriesId | None = None
) -> SeriesId:
    """Enforce the §5.4 structure of one series: single identity, size, dates.

    ``check_date_uniqueness_and_order`` groups by series_id, so mixed rows
    pass it; the single-identity rule is therefore checked explicitly here.
    Returns the series identity found.
    """
    rows = series.rows
    if not rows:
        side = f"The {expected_series_id} series" if expected_series_id else "The series"
        raise InvalidInputError(f"{side} is empty.")
    series_id = rows[0].series_id
    if any(row.series_id != series_id for row in rows):
        raise InvalidInputError(
            "The series mixes strategy and benchmark rows; "
            "one series must contain a single series_id."
        )
    if expected_series_id is not None and series_id != expected_series_id:
        raise InvalidInputError(
            f"The {expected_series_id} input must contain only {expected_series_id} rows, "
            f"but it contains {series_id} rows."
        )
    _validate_series_rows(rows, series_id)
    return series_id


def validate_bundle_structure(bundle: AuditBundle) -> None:
    """Check both series for structural errors before checking key metadata."""
    _validate_series_rows(bundle.strategy_rows, "strategy")
    _validate_series_rows(bundle.benchmark_rows, "benchmark")
    for series_id in ("strategy", "benchmark"):
        contract = getattr(bundle.contract.series, series_id)
        if contract.currency != bundle.contract.base_currency and contract.fx_fixing is None:
            raise UnknownMetadataError(
                f"The {series_id} series requires fx_fixing for a non-base currency."
            )


def check_reported_cumulative(contract: SeriesContract, rows: Sequence[ReturnRow]) -> list[str]:
    """Compare the source cumulative with the two calculations in book §6.4."""
    reported = contract.reported_cumulative_return
    method = contract.reported_cumulative_method
    if reported is None and method is None:
        return []
    if reported is None or method is None:
        return ["Incomplete reported-cumulative metadata."]

    period_returns = [row.period_return for row in rows]
    matches_geometric = within_tolerance(reported, geometric_cumulative(period_returns))
    matches_arithmetic = within_tolerance(reported, arithmetic_sum(period_returns))
    if method == "arithmetic_sum" and matches_arithmetic:
        return [
            "The source cumulative used an arithmetic sum. Geometric recomputation is used instead."
        ]
    if method == "geometric" and matches_geometric:
        return []
    if matches_geometric or matches_arithmetic:
        return ["reported_cumulative_return contradicts reported_cumulative_method."]
    return ["The reported cumulative return is inconsistent with the period returns."]
```


## `tests/e2e/.gitkeep`
```
```
