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
