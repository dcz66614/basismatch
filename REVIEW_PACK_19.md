# Review Pack 19

## `tests/integration/test_io.py` (lines 52–1245)
```
    pytest.param("[/home/SECRET]", id="bracketed"),
    pytest.param("/home/Private\u00a0Data/SECRET", id="nbsp"),
    pytest.param("/home/Private\tData/SECRET", id="tab"),
    pytest.param('"/home/SECRET"', id="quoted-token"),
    pytest.param("//home/SECRET", id="double-slash"),
    pytest.param("/home/SECRET.", id="trailing-dot"),
    pytest.param("$HOME/SECRET", id="shell-variable"),
    pytest.param("${HOME}/SECRET", id="braced-variable"),
    pytest.param("${HOME}SECRET", id="braced-suffix"),
    pytest.param(r"%USERPROFILE%\SECRET", id="windows-variable"),
    pytest.param(r"$env:USERPROFILE\SECRET", id="powershell-variable"),
    pytest.param("file:///home/SECRET", id="file-url"),
    pytest.param("file:%2Fhome%2FSECRET", id="encoded-file-url"),
    pytest.param("%2Fhome%2FSECRET", id="encoded-path"),
    pytest.param("/home/\u200bSECRET", id="zero-width-after-slash"),
    pytest.param("data/SECRET.csv", id="relative-filename"),
    pytest.param("x/y/SECRET", id="relative-nested"),
    pytest.param("home /SECRET", id="plain-prefix"),
    pytest.param("example.org/guide", id="schemeless-host"),
    pytest.param("ftp://host/SECRET", id="ftp-url"),
    pytest.param("a/b/c", id="three-word-segments"),
    pytest.param("x/data.csv", id="dot-in-right-segment"),
    pytest.param("mailto:a@b/SECRET", id="mailto-with-slash"),
]


def _read_preset(preset: str) -> tuple[str, str]:
    directory = REPO / "examples" / preset
    return (
        (directory / "returns.csv").read_text(encoding="utf-8"),
        (directory / "contract.json").read_text(encoding="utf-8"),
    )


def _assert_cumulative_values_are_null(report: dict) -> None:
    for field in (
        "strategy_raw", "benchmark_raw", "strategy_normalized", "benchmark_normalized",
        "raw_spread", "normalized_spread",
    ):
        assert report["cumulative"][field] is None, field


@pytest.fixture(scope="module")
def contract_validator():
    path = REPO / "schemas" / "basismatch.contract.v1.schema.json"
    return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("side", ["strategy", "benchmark"])
@pytest.mark.parametrize(
    ("field", "value", "accepted", "verdict"),
    [
        ("methodology_url", "", True, "MATCH_DECLARED"),
        ("methodology_url", " ", True, "MATCH_DECLARED"),
        ("fx_fixing", "", True, "UNKNOWN"),
        ("fx_fixing", " ", True, "UNKNOWN"),
        ("calendar_id", " ", False, "UNKNOWN"),
        ("source_name", " ", False, "UNKNOWN"),
        ("valuation_cutoff", " ", False, "UNKNOWN"),
    ],
)
def test_rr3_01_review_cases(contract_validator, report_validator, side, field, value, accepted, verdict):
    returns, contract_text = _read_preset("BM-G" if field == "fx_fixing" else "BM-F")
    contract = json.loads(contract_text)
    metadata = contract["series"][side]
    if field == "fx_fixing":
        metadata["currency"] = "EUR"
    metadata[field] = value
    contract_text = json.dumps(contract)

    result, report, _ = run_audit(returns, contract_text)
    assert result.verdict == report["verdict"] == verdict
    report_validator.validate(report)
    if accepted:
        bundle = load_bundle(returns, contract_text)
        assert getattr(getattr(bundle.contract.series, side), field) is None
    else:
        path = f"series.{side}.{field}"
        with pytest.raises(UnknownMetadataError) as error:
            load_bundle(returns, contract_text)
        assert error.value.fields == (path,)
        assert [difference["field"] for difference in report["differences"]] == [path]
        assert report["differences"][0]["required_evidence"] == [path]
    assert contract_validator.is_valid(contract) == accepted


@pytest.mark.parametrize("side", ["strategy", "benchmark"])
@pytest.mark.parametrize(
    "field",
    [
        "label", "return_basis", "fee_basis", "currency", "calendar_id",
        "valuation_cutoff", "source_name", "fx_fixing", "methodology_url",
        "reported_cumulative_return", "reported_cumulative_method",
    ],
)
@pytest.mark.parametrize("value", [None, 123, "", " ", "x", "東京", "\u00a0", "\u001c"])
def test_rr3_01_schema_intake_metadata_boundaries(contract_validator, side, field, value):
    returns, contract_text = _read_preset("BM-F")
    contract = json.loads(contract_text)
    contract["series"][side][field] = value
    contract_text = json.dumps(contract)

    # RR3-01 mapping: schema-valid declarations load. Empty or whitespace-only
    # key metadata carries no information and is UNKNOWN, like an absent field.
    # Other schema-invalid values, including wrong types, are INVALID.
    key_metadata = ("return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff", "source_name")
    blank_required = field in key_metadata and isinstance(value, str) and not value.strip()
    schema_valid = contract_validator.is_valid(contract)
    if blank_required:
        assert not schema_valid
        with pytest.raises(UnknownMetadataError) as error:
            load_bundle(returns, contract_text)
        assert error.value.fields == (f"series.{side}.{field}",)
        assert run_audit(returns, contract_text)[0].verdict == "UNKNOWN"
    elif schema_valid:
        bundle = load_bundle(returns, contract_text)
        if field == "label":
            expected_label = value if value and value.strip() else None
            assert getattr(bundle.contract.series, side).label == expected_label
    else:
        with pytest.raises(ValueError, match=rf"series\.{side}\.{field}") as error:
            load_bundle(returns, contract_text)
        assert not isinstance(error.value, UnknownMetadataError)
        assert run_audit(returns, contract_text)[0].verdict == "INVALID"


@pytest.fixture(scope="module")
def report_validator():
    path = REPO / "schemas" / "basismatch.report.v1.schema.json"
    return Draft202012Validator(
        json.loads(path.read_text(encoding="utf-8")),
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("base_currency",), "USD"),
        (("series", "strategy", "currency"), "USD"),
        (("series", "benchmark", "currency"), "USD"),
        (("series", "strategy", "reported_cumulative_return"), "0.01"),
        (("series", "benchmark", "reported_cumulative_return"), "0.01"),
    ],
)
@pytest.mark.parametrize("suffix", ["", "\n", "\r", "\r\n", "\u2028", "\u2029"])
def test_rr4_01_contract_schema_intake_alignment(contract_validator, path, value, suffix):
    returns, contract_text = _read_preset("BM-A")
    contract = json.loads(contract_text)
    parent = contract
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value + suffix
    contract_text = json.dumps(contract)

    result, _, _ = run_audit(returns, contract_text)
    if suffix:
        with pytest.raises(ValueError):
            load_bundle(returns, contract_text)
        assert result.verdict == "INVALID"
    else:
        load_bundle(returns, contract_text)
        assert result.verdict == "RECONCILED"
    assert contract_validator.is_valid(contract) == (suffix == "")


@pytest.mark.parametrize(
    "path",
    [("target_contract", "base_currency"), ("cumulative", "raw_spread"), ("input_sha256",)],
)
@pytest.mark.parametrize("suffix", ["\n", "\r", "\r\n", "\u2028", "\u2029"])
def test_rr4_01_report_schema_rejects_line_terminators(report_validator, path, suffix):
    _, report, _ = run_audit(*_read_preset("BM-A"))
    report_validator.validate(report)
    parent = report
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] += suffix
    assert not report_validator.is_valid(report)


@pytest.mark.parametrize("side", ["strategy", "benchmark"])
@pytest.mark.parametrize("label", ["", "  "])
def test_rr4_03_blank_label_is_absent_without_affecting_verdict(report_validator, side, label):
    returns, contract_text = _read_preset("BM-A")
    baseline, _, _ = run_audit(returns, contract_text)
    contract = json.loads(contract_text)
    contract["series"][side]["label"] = label
    contract_text = json.dumps(contract)

    bundle = load_bundle(returns, contract_text)
    result, report, _ = run_audit(returns, contract_text)
    assert result.verdict == report["verdict"] == baseline.verdict == "RECONCILED"
    assert getattr(bundle.contract.series, side).label is None
    assert report["contracts"][side]["label"] is None
    report_validator.validate(report)


@pytest.mark.parametrize(
    ("preset", "expected_digest"),
    [
        ("BM-A", "4e680de8247db9238f1b3c3ecbcbd2b9bbdf65a42baae580935c6d34af183454"),
        ("BM-B", "4304e0c91056ec954b779c69dd6763169fe66aed4e9f12fb3e5a0450cfef8150"),
        ("BM-C", "9df9cf69f0604f557822e51c2436039fa0d3002e65bcce5e4e5b1ed6476e5681"),
        ("BM-D", "8310f4508b9a9d3f2394b5339f9c7a223fa6d6f6efc759a6c081f8e447b8220c"),
        ("BM-E", "ee5b0b960d0867341921a5ec15cc9fd7736c6bb3ad9ece1d9581ee8f821a02c7"),
        ("BM-F", "edd445e630ae8f51610f19cb49a2baec54d455713b6e3dea2cb3da979024fda1"),
        ("BM-G", "384ea2bf5927c555cfe76df6f1584777038f9137b530eebfdc8f0cbd142db989"),
    ],
)
def test_preset_round_trip(preset, expected_digest, report_validator):
    returns, contract = _read_preset(preset)
    expected_path = REPO / "examples" / preset / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    bundle = load_bundle(returns, contract)
    canonical_csv = returns_to_csv_text(bundle.returns)
    canonical_contract = bundle.contract.model_dump_json(by_alias=True)
    contract_schema = REPO / "schemas" / "basismatch.contract.v1.schema.json"
    Draft202012Validator(json.loads(contract_schema.read_text(encoding="utf-8"))).validate(
        json.loads(canonical_contract)
    )
    assert load_bundle(canonical_csv, canonical_contract) == bundle
    assert canonical_csv.splitlines()[0] == (
        "date,series_id,period_return,price_return,gross_dividend_yield,"
        "withholding_tax_rate,fx_rate_start,fx_rate_end,fee_drag"
    )

    result, report, normalized = run_audit(returns, contract)
    report_json = report_to_json(report)
    report_validator.validate(json.loads(report_json))
    assert report["input_sha256"] == expected_digest
    assert result.verdict == report["verdict"] == expected["expected_verdict"]
    assert report_json == report_to_json(run_audit(returns, contract)[1])
    assert report_json == report_to_json(run_audit(canonical_csv, canonical_contract)[1])
    assert "/home/" not in report_json
    assert "C:\\" not in report_json

    if preset == "BM-C":
        assert normalized is None
        _assert_cumulative_values_are_null(report)
        return
    assert normalized is not None
    assert normalized.endswith("\n")
    assert "\r" not in normalized
    reader = csv.DictReader(StringIO(normalized))
    assert reader.fieldnames == ["date", *NORMALIZED_FIELDS]
    parsed_rows = list(reader)
    for parsed, row in zip(parsed_rows, normalize_pair(bundle), strict=True):
        assert parsed["date"] == row.date.isoformat()
        for field in NORMALIZED_FIELDS:
            assert abs(Decimal(parsed[field]) - getattr(row, field)) <= TOLERANCE
    assert parsed_rows[-1]["active_spread"] == report["cumulative"]["normalized_spread"]
    if preset == "BM-F":
        assert report["reconciliation"]["max_abs_error"] is None
    if preset == "BM-E":
        assert report["contracts"]["benchmark"]["reported_cumulative_return"] == "0.019"


def test_r16_input_digest_tracks_values_independently_of_json_key_order():
    returns, text = _read_preset("BM-A")
    contract = json.loads(text)
    reordered = json.dumps(contract, sort_keys=True, indent=4)
    assert list(json.loads(reordered)) != list(contract)

    original_digest = run_audit(returns, text)[1]["input_sha256"]
    assert run_audit(returns, reordered)[1]["input_sha256"] == original_digest
    contract["series"]["strategy"]["source_name"] = "different synthetic source"
    assert run_audit(returns, json.dumps(contract))[1]["input_sha256"] != original_digest


def test_bm_a_spreads_and_waterfall():
    _, report, _ = run_audit(*_read_preset("BM-A"))
    cumulative = report["cumulative"]
    assert cumulative["raw_spread"] == "0.004566048375"
    assert cumulative["normalized_spread"] == "-0.001525039625"
    assert report["reconciliation"]["max_abs_error"] == "0"
    steps = report["waterfall"]["steps"]
    assert [step["step"] for step in steps] == report["waterfall"]["order"]
    effects = sum(Decimal(step["effect"]) for step in steps)
    spread_change = Decimal(cumulative["normalized_spread"]) - Decimal(cumulative["raw_spread"])
    assert abs(effects - spread_change) <= TOLERANCE


def test_bm_a_missing_dividends_prevent_normalization(report_validator):
    returns, contract = _read_preset("BM-A")
    bundle = load_bundle(returns, contract)
    for row in bundle.benchmark_rows:
        row.gross_dividend_yield = None

    result, report, normalized = run_audit(returns_to_csv_text(bundle.returns), contract)
    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert normalized is None
    # R-07 suppresses all reported cumulatives for unresolved comparisons.
    assert result.raw_spread == Decimal("0.004566048375")
    _assert_cumulative_values_are_null(report)
    report_validator.validate(report)


def test_bm_c_with_fx_components_reconciles(report_validator):
    returns, contract = _read_preset("BM-C")
    bundle = load_bundle(returns, contract)
    for row in bundle.benchmark_rows:
        row.fx_rate_start = row.fx_rate_end = Decimal("1.1")

    result, report, normalized = run_audit(returns_to_csv_text(bundle.returns), contract)
    assert result.verdict == "RECONCILED"
    assert normalized is not None
    assert report["cumulative"]["normalized_spread"] is not None
    assert report["cumulative"]["raw_spread"] is None
    report_validator.validate(report)


def test_bm_g_waterfall_closes_without_a_cross_currency_raw_spread():
    _, report, _ = run_audit(*_read_preset("BM-G"))
    assert report["cumulative"]["strategy_raw"] is None
    assert report["cumulative"]["benchmark_raw"] is None
    assert report["cumulative"]["raw_spread"] is None
    steps = report["waterfall"]["steps"]
    spread_change = Decimal(steps[-1]["spread_after"]) - Decimal(steps[0]["spread_before"])
    assert abs(sum(Decimal(step["effect"]) for step in steps) - spread_change) <= TOLERANCE


def test_date_coverage_counts_both_sides_of_a_gap(report_validator):
    _, contract = _read_preset("BM-F")
    returns = (
        "date,series_id,period_return\n"
        "2025-01-02,strategy,0.01\n2025-01-03,strategy,0.02\n"
        "2025-01-03,benchmark,0.01\n2025-01-06,benchmark,0.02\n"
    )
    result, report, normalized = run_audit(returns, contract)
    assert result.verdict == "MISMATCH_UNRESOLVED"
    assert report["coverage"] == {
        "first_date": "2025-01-02",
        "last_date": "2025-01-06",
        "strategy_rows": 2,
        "benchmark_rows": 2,
        "missing_rows": 2,
        "duplicate_rows": 0,
    }
    _assert_cumulative_values_are_null(report)
    assert normalized is None
    report_validator.validate(report)


def test_reconstruction_error_is_reported(report_validator):
    returns, contract = _read_preset("BM-A")
    result, report, normalized = run_audit(returns.replace("0.0115", "0.0125"), contract)
    assert result.verdict == "INVALID"
    assert report["reconciliation"] == {
        "max_abs_error": "0.001",
        "first_divergence_date": "2025-01-03",
    }
    assert normalized is None
    report_validator.validate(report)


@pytest.mark.parametrize(
    ("supplied_return", "residual", "verdict"),
    [
        ("0.010000000099", "9.9E-11", "RECONCILED"),
        ("0.0100000001", "1E-10", "RECONCILED"),
        ("0.010000000101", "1.01E-10", "INVALID"),
        ("0.01000000010000000000000000000000000001", "1.0000000000000000000000000001E-10", "INVALID"),
    ],
)
def test_rr4_02_reconstruction_compares_and_reports_exact_residual(
    report_validator, supplied_return, residual, verdict,
):
    returns, contract = _read_preset("BM-A")
    returns = returns.replace("benchmark,0.01,", f"benchmark,{supplied_return},", 1)
    result, report, normalized = run_audit(returns, contract)

    assert result.verdict == report["verdict"] == verdict
    assert (normalized is None) == (verdict == "INVALID")
    assert result.max_reconstruction_error == Decimal(residual)
    assert report["reconciliation"]["max_abs_error"] == format(Decimal(residual), "f")
    report_validator.validate(report)


def test_rr3_02_reconstruction_warning_is_value_free(report_validator):
    returns, contract = _read_preset("BM-A")
    supplied_return = "0.011500000101"
    result, report, normalized = run_audit(returns.replace("0.0115", supplied_return, 1), contract)

    assert result.verdict == "INVALID"
    assert normalized is None
    assert report["reconciliation"]["first_divergence_date"] == "2025-01-03"
    assert Decimal(report["reconciliation"]["max_abs_error"]) == Decimal("1.01E-10")
    assert report["warnings"] == result.warnings
    for marker in ("2025-01-03", "1.01E-10", supplied_return):
        assert all(marker not in warning for warning in result.warnings)
    assert "Reconstruction contradiction detected; see reconstruction evidence." in result.warnings
    report_validator.validate(report)


def test_rr3_02_missing_fx_fixing_warning_is_value_free(report_validator):
    returns, contract_text = _read_preset("BM-A")
    contract = json.loads(contract_text)
    contract["series"]["strategy"].update(currency="EUR", fx_fixing=None)
    result, report, _ = run_audit(returns, json.dumps(contract))

    assert result.verdict == "UNKNOWN"
    assert report["warnings"] == result.warnings
    assert all("EUR" not in warning for warning in result.warnings)
    assert any("fx_fixing" in warning for warning in result.warnings)
    report_validator.validate(report)


def test_declared_match_can_lack_normalization_evidence(report_validator):
    returns, contract_text = _read_preset("BM-F")
    contract = json.loads(contract_text)
    contract["target"]["return_basis"] = "price"
    result, report, normalized = run_audit(returns, json.dumps(contract))
    assert result.verdict == "MATCH_DECLARED"
    assert normalized is None
    assert report["cumulative"]["normalized_spread"] is None
    assert report["cumulative"]["raw_spread"] == "0.001998954"
    report_validator.validate(report)


def test_optional_timestamp_is_omitted_and_local_paths_are_redacted(report_validator):
    returns, contract_text = _read_preset("BM-A")
    contract = json.loads(contract_text)
    contract["series"]["strategy"]["source_name"] = "/home/private/source.csv"
    contract["series"]["benchmark"]["calendar_id"] = r"C:\private\calendar"
    contract["series"]["strategy"]["methodology_url"] = "https://example.test/methodology"
    bundle = load_bundle(returns, json.dumps(contract))
    result = audit_bundle(bundle)
    report = build_report(bundle, result, None, generated_at="2026-01-01T00:00:00Z")
    report_json = report_to_json(report)
    assert report_json == report_to_json(build_report(bundle, result, None))
    assert "generated_at" not in report_json
    assert "/home/" not in report_json
    assert "C:\\" not in report_json
    assert report["contracts"]["strategy"]["methodology_url"] == "https://example.test/methodology"
    assert report["provenance"]["input_files"] == ["returns.csv", "contract.json"]
    report_validator.validate(report)


@pytest.mark.parametrize(
    ("returns", "message", "private_value"),
    [
        ("date,series_id,period_return\n2025-01-03,strategy,91.234%\n",
         r"line 2.*period_return", "91.234%"),
        ("date,series_id\n2025-01-03,private-series\n",
         r"line 1.*period_return", "private-series"),
        ("date,series_id,period_return\n2025-01-03,strategy,0.01\n"
         "2025-01-03,strategy,0.932101\n", "Duplicate date", "0.932101"),
        ("date,series_id,period_return\n2025-01-06,strategy,0.01\n"
         "2025-01-03,strategy,0.823210\n", "strictly increasing", "0.823210"),
        ("date,series_id,period_return\nprivate-date,strategy,0.01\n",
         r"line 2.*date", "private-date"),
        ("2025-01-03,strategy,0.293210\n",
         r"line 1.*unknown columns", "0.293210"),
    ],
)
def test_csv_errors_exclude_user_values(returns, message, private_value):
    _, contract = _read_preset("BM-A")
    with pytest.raises(ValueError, match=message) as error:
        load_bundle(returns, contract)
    assert private_value not in str(error.value)
    assert returns.splitlines()[-1] not in str(error.value)


def test_unsupported_frequency_has_field_context():
    returns, contract = _read_preset("BM-A")
    with pytest.raises(ValueError, match=r"contract\.json.*frequency") as error:
        load_bundle(returns, contract.replace('"daily"', '"weekly"'))
    assert "weekly" not in str(error.value)


@pytest.mark.parametrize("file_index", [0, 1])
def test_size_limit_counts_utf8_bytes_for_each_file(file_index):
    files = list(_read_preset("BM-A"))
    files[file_index] = "é" * (5 * 1024 * 1024 // 2 + 1)
    filename = (r"returns\.csv", r"contract\.json")[file_index]
    with pytest.raises(ValueError, match=rf"{filename}.*5 MiB"):
        load_bundle(*files)


def test_templates_load_and_audit():
    directory = REPO / "examples" / "templates"
    returns = (directory / "returns_template.csv").read_text(encoding="utf-8")
    contract = (directory / "contract_template.json").read_text(encoding="utf-8")
    contract_schema = REPO / "schemas" / "basismatch.contract.v1.schema.json"
    Draft202012Validator(json.loads(contract_schema.read_text(encoding="utf-8"))).validate(
        json.loads(contract)
    )
    bundle = load_bundle(returns, contract)
    assert len(bundle.returns) == 2
    assert {series.source_name for _, series in bundle.contract.series} == {"synthetic"}
    result, report, _ = run_audit(returns, contract)
    assert result.verdict == report["verdict"] == "RECONCILED"


def test_input_hash_is_deterministic_and_sensitive_to_each_text():
    returns, contract = "synthetic CSV", '{"label":"exemple synthétique"}'
    expected = sha256(f"{returns}\n{contract}".encode("utf-8")).hexdigest()
    assert input_sha256(returns, contract) == input_sha256(returns, contract) == expected
    assert input_sha256(returns + "\n", contract) != expected
    assert input_sha256(returns, contract + "\n") != expected


@pytest.mark.parametrize("wrapped", [False, True], ids=["direct", "bundle"])
@pytest.mark.parametrize(
    "returns,diagnostic,marker",
    [
        ("date,series_id,period_return\n2025-01-03,strategy,91.234%\n",
         r"line 2.*period_return.*value_error", "91.234%"),
        ("date,series_id,period_return,private-header,other-private-header\n",
         r"line 1.*has unknown columns$", "private-header"),
        ("date,series_id,period_return,period_return\n",
         r"line 1.*duplicate column", "period_return"),
        ("date,series_id,period_return,private-header,private-header\n",
         r"line 1.*duplicate column", "private-header"),
    ],
)
def test_r10_parser_errors_are_value_free(wrapped, returns, diagnostic, marker):
    _, contract = _read_preset("BM-F")
    with pytest.raises(ValueError) as error:
        if wrapped:
            load_bundle(returns, contract)
        else:
            parse_returns_csv(returns)
    assert marker not in str(error.value)
    assert re.search(diagnostic, str(error.value))
    assert error.value.__cause__ is None


@pytest.mark.parametrize(
    "path",
    [
        ("base_currency",),
        ("target", "return_basis"),
        ("target", "fee_basis"),
        *[
            ("series", side, field)
            for side in ("strategy", "benchmark")
            for field in (
                "return_basis", "fee_basis", "currency", "calendar_id", "valuation_cutoff", "source_name"
            )
        ],
    ],
)
@pytest.mark.parametrize("value", [None, "", " "], ids=["absent", "empty", "whitespace"])
def test_r05_missing_key_metadata_has_unknown_report(path, value, contract_validator, report_validator):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    parent = contract
    for part in path[:-1]:
        parent = parent[part]
    if value is None:
        del parent[path[-1]]
    else:
        parent[path[-1]] = value
    field = ".".join(path)
    text = json.dumps(contract)

    assert not contract_validator.is_valid(contract)
    result, report, normalized = run_audit(returns, text)
    assert result.verdict == report["verdict"] == "UNKNOWN"
    assert result.evidence_level == report["evidence_level"] == "insufficient"
    assert [difference.field for difference in result.differences] == [field]
    assert report["differences"][0]["required_evidence"] == [field]
    assert any(field in warning for warning in report["warnings"])
    echo = report["contracts"][path[1]] if path[0] == "series" else report["target_contract"]
    assert echo[path[-1]] is None
    assert report["contracts"]["strategy"]["source_name"] == (
        None if field == "series.strategy.source_name" else contract["series"]["strategy"]["source_name"]
    )
    assert report["coverage"]["strategy_rows"] == 3
    assert report["coverage"]["benchmark_rows"] == 3
    assert report["coverage"]["first_date"] is None
    assert report["coverage"]["last_date"] is None
    _assert_cumulative_values_are_null(report)
    assert report["cumulative"]["raw_spread_comparable"] is False
    assert report["cumulative"]["raw_spread_basis"] == "source_basis_diagnostic"
    assert all(value is None for value in report["reconciliation"].values())
    assert report["waterfall"]["steps"] == []
    assert normalized is None
    assert report["input_sha256"] == input_sha256(returns, text)
    report_validator.validate(report)
    with pytest.raises(UnknownMetadataError) as error:
        load_bundle(returns, text)
    assert error.value.fields == (field,)


@pytest.mark.parametrize(
    "defect,expected_counts",
    [
        ("enum", (3, 3)), ("null", (3, 3)), ("wrong_type", (3, 3)),
        ("currency_pattern", (3, 3)), ("wire_decimal", (3, 3)), ("missing_parent", (3, 3)),
        ("invalid_json", (3, 3)), ("bad_csv", (0, 0)), ("empty_csv", (0, 0)),
        ("non_utf8", (0, 0)),
    ],
)
@pytest.mark.parametrize("blank", [False, True], ids=["absent", "blank"])
def test_r05_malformed_input_takes_priority_over_missing_metadata(defect, expected_counts, blank, report_validator):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    strategy = contract["series"]["strategy"]
    if blank:
        strategy["currency"] = " "
    else:
        del strategy["currency"]
    benchmark = contract["series"]["benchmark"]
    marker = "private-marker"
    if defect == "enum":
        benchmark["return_basis"] = marker
    elif defect == "null":
        benchmark["source_name"] = None
    elif defect == "wrong_type":
        benchmark["source_name"] = [marker]
    elif defect == "currency_pattern":
        benchmark["currency"] = "usd"
    elif defect == "wire_decimal":
        benchmark["reported_cumulative_return"] = "1_2"
    elif defect == "missing_parent":
        del contract["target"]
    elif defect == "bad_csv":
        returns = returns.replace("0.008", marker)
    elif defect == "empty_csv":
        returns = returns.splitlines()[0] + "\n"
    elif defect == "non_utf8":
        returns += "\udcff"
    text = "{" if defect == "invalid_json" else json.dumps(contract)

    result, report, normalized = run_audit(returns, text)
    assert result.verdict == report["verdict"] == "INVALID"
    assert report["evidence_level"] == "invalid"
    assert report["warnings"] and marker not in report_to_json(report)
    assert report["differences"] == []
    coverage = report["coverage"]
    assert (coverage["strategy_rows"], coverage["benchmark_rows"]) == expected_counts
    assert coverage["first_date"] is coverage["last_date"] is None
    assert report["contracts"]["strategy"]["currency"] is None
    if defect == "enum":
        assert report["contracts"]["benchmark"]["return_basis"] is None
    assert normalized is None
    report_validator.validate(report)


@pytest.mark.parametrize("missing_metadata", [False, True], ids=["complete", "incomplete"])
def test_r04_report_redacts_paths_in_all_free_text_fields(missing_metadata, report_validator):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    side = contract["series"]["strategy"]
    side.update(
        source_name="source:/home/synthetic/data.csv",
        label=r"Name (C:\Users\x\f.csv)",
        fx_fixing=r"Fixing: \\server\share\private.csv",
        calendar_id="Calendar from /home/Synthetic Data/Calendar Files/market days.csv (more)",
        valuation_cutoff='Cutoff "~/Synthetic Files/closing time" local',
        methodology_url="https://example.com/home/methodology",
    )
    if missing_metadata:
        del side["currency"]
    result, report, _ = run_audit(returns, json.dumps(contract))
    report_validator.validate(report)
    expected = {
        "source_name": "[redacted-path]",
        "label": "Name [redacted-path]",
        "fx_fixing": "Fixing: [redacted-path]",
        "calendar_id": "Calendar from [redacted-path]",
        "valuation_cutoff": "Cutoff [redacted-path]",
        "methodology_url": "https://example.com/home/methodology",
    }
    echo = report["contracts"]["strategy"]
    assert {name: echo[name] for name in expected} == expected
    if missing_metadata:
        assert result.verdict == "UNKNOWN"
    else:
        for difference in report["differences"]:
            assert difference["strategy_value"] == expected[difference["field"]]


def test_r04_report_preserves_web_urls_alongside_local_paths(report_validator):
    returns, text = _read_preset("BM-F")
    bundle = load_bundle(returns, text)
    result = audit_bundle(bundle)
    result.warnings = [
        "See https://example.com/methodology and source:/home/private/file.csv for details.",
        "See http://example.com/home/guide then ~/private/file.csv.",
    ]
    report = build_report(bundle, result, None)
    report_validator.validate(report)
    assert report["warnings"] == [
        "See https://example.com/methodology and [redacted-path]",
        "See http://example.com/home/guide then [redacted-path]",
    ]
    assert "/home/private" not in report_to_json(report)


@pytest.mark.parametrize("path", [
    "from:/home/Private Data/End SECRET",
    "from:/home/Private (SECRET)/data.csv",
])
@pytest.mark.parametrize("field", [
    "label", "source_name", "fx_fixing", "calendar_id", "valuation_cutoff", "methodology_url",
])
def test_r04_report_redacts_entire_spaced_path(path, field, report_validator):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"][field] = path
    _, report, _ = run_audit(returns, json.dumps(contract))

    report_validator.validate(report)
    assert report["contracts"]["strategy"][field] == "[redacted-path]"
    assert all(
        marker not in report_to_json(report) for marker in ("SECRET", "Private", "Data/End")
    )
    if field in ("fx_fixing", "calendar_id", "valuation_cutoff"):
        difference = next(item for item in report["differences"] if item["field"] == field)
        assert difference["strategy_value"] == "[redacted-path]"


def test_r04_report_keeps_url_after_a_spaced_path():
    returns, text = _read_preset("BM-F")
    bundle = load_bundle(returns, text)
    result = audit_bundle(bundle)
    url = "https://example.org/home/guide"
    result.warnings = [
        f"see /home/user/report final.csv for details {url}",
        f"see /home/Private Data/End SECRET {url}",
    ]

    report = build_report(bundle, result, None)
    assert report["warnings"] == [
        f"see [redacted-path] {url}",
        f"see [redacted-path] {url}",
    ]


@pytest.fixture(scope="module")
def bm_f_normalized_csv():
    _, _, output = run_audit(*_read_preset("BM-F"))
    assert output is not None
    return output


@pytest.mark.parametrize("path", _R04_PATHS)
@pytest.mark.parametrize("field", [
    "label", "source_name", "methodology_url", "calendar_id", "valuation_cutoff", "fx_fixing",
])
@pytest.mark.parametrize("side", ["strategy", "benchmark"])
@pytest.mark.parametrize("unknown", [False, True], ids=["complete", "unknown"])
def test_r04_whitelist_metadata_matrix(path, field, side, unknown, report_validator, bm_f_normalized_csv):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"][side][field] = path
    if unknown:
        del contract["base_currency"]
    _, report, output = run_audit(returns, json.dumps(contract))

    report_validator.validate(report)
    if unknown:
        assert report["verdict"] == "UNKNOWN"
        assert output is None
    elif field in ("calendar_id", "valuation_cutoff"):
        assert report["verdict"] == "MISMATCH_UNRESOLVED"
        assert output is None
    else:
        assert report["verdict"] == "MATCH_DECLARED"
        # The existing CSV test validates its date and decimal columns. Byte
        # equality here checks that the changed metadata never enters the CSV.
        assert output == bm_f_normalized_csv

    if not unknown and field in ("calendar_id", "valuation_cutoff", "fx_fixing"):
        difference = next(item for item in report["differences"] if item["field"] == field)
        assert difference[f"{side}_value"] == report["contracts"][side][field]

    rendered = report_to_json(report)
    for marker in ("SECRET", "Private"):
        assert marker not in rendered
        assert marker not in (output or "")
    expected = "home [redacted-path]" if path == "home /SECRET" else "[redacted-path]"
    assert report["contracts"][side][field] == expected


@pytest.mark.parametrize("path", _R04_PATHS)
def test_r04_whitelist_warning_and_required_evidence_echoes(path, report_validator):
    bundle = load_bundle(*_read_preset("BM-F"))
    bundle.contract.series.benchmark.calendar_id = "OTHER"
    result = audit_bundle(bundle)
    text = f"see {path} {_R04_URL}"
    result.warnings = [text]
    result.differences[0].required_evidence = [text]

    report = build_report(bundle, result, None)
    report_validator.validate(report)
    rendered = report_to_json(report)
    assert all(marker not in rendered for marker in ("SECRET", "Private"))
    prefix = "see home" if path == "home /SECRET" else "see"
    expected = f"{prefix} [redacted-path] {_R04_URL}"
    assert report["warnings"] == [expected]
    assert report["differences"][0]["required_evidence"] == [expected]


@pytest.mark.parametrize("field", ["label", "source_name", "fx_fixing"])
@pytest.mark.parametrize(("value", "expected"), [
    ("C:SECRET", "[redacted-path]"),
    ("~sam/Private/SECRET", "[redacted-path]"),
    (r"..\..\Private\SECRET", "[redacted-path]"),
    ("../Private/SECRET", "[redacted-path]"),
    ("base/local", "base/local"),
    ("ratio 1/2", "ratio 1/2"),
    ("TR/NTR basis", "TR/NTR basis"),
    ("e.g. value", "e.g. value"),
    ("version 1.2", "version 1.2"),
    ("time 10:30", "time 10:30"),
    ("see 1a:b", "see 1a:b"),
    ("see data:b", "see data:b"),
    ("http://example.org/C:SECRET", "http://example.org/C:SECRET"),
    (_R04_URL, _R04_URL),
])
def test_r04_relative_path_starts_in_report(value, expected, field, bm_f_normalized_csv):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"][field] = value
    _, report, output = run_audit(returns, json.dumps(contract))

    assert report["verdict"] == "MATCH_DECLARED"
    assert output == bm_f_normalized_csv
    if "[redacted-path]" in expected:
        rendered = report_to_json(report)
        assert all(marker not in rendered for marker in ("SECRET", "Private"))
    assert report["contracts"]["strategy"][field] == expected


@pytest.mark.parametrize(("value", "expected"), [
    (r"\home\SECRET\data.csv", "[redacted-path]"),
    ("$HOME/SECRET/data.csv", "[redacted-path]"),
    (r"%USERPROFILE%\SECRET\data.csv", "[redacted-path]"),
    ("data/SECRET.csv", "[redacted-path]"),
    ("x/y/SECRET", "[redacted-path]"),
    ("file:%2Fhome%2FSECRET", "[redacted-path]"),
    (f"see /home/SECRET/a.csv {_R04_URL}", f"see [redacted-path] {_R04_URL}"),
    (r"C:SECRET\data.csv", "[redacted-path]"),
    ("c:Users/Sam/SECRET.csv", "[redacted-path]"),
    ("~sam/SECRET/data.csv", "[redacted-path]"),
    ("../SECRET/data.csv", "[redacted-path]"),
    ("../../SECRET", "[redacted-path]"),
    ("./SECRET/data.csv", "[redacted-path]"),
    ("x/SECRET.v2", "[redacted-path]"),
    ("SECRET/UsErS", "[redacted-path]"),
    ("$HOME/SECRET", "[redacted-path]"),
    ("${HOME}/SECRET", "[redacted-path]"),
    (r"${HOME}\SECRET", "[redacted-path]"),
    ("${USERPROFILE}/SECRET/data.csv", "[redacted-path]"),
    (r"$env:USERPROFILE\SECRET", "[redacted-path]"),
    ("$env:USERPROFILE/SECRET", "[redacted-path]"),
    ('see "[$HOME2/SECRET]"', "see [redacted-path]"),
    ("%PROFILE2%/SECRET", "[redacted-path]"),
    ("source:${HOME}/SECRET", "[redacted-path]"),
    ("https:///SECRET", "[redacted-path]"),
    (r"https://example.org\SECRET", "[redacted-path]"),
    ("https://[invalid]/SECRET", "[redacted-path]"),
    ("mailto:a@b", "[redacted-path]"),
    ("x.y/SECRET", "[redacted-path]"),
    ("12345678901234567/SECRET", "[redacted-path]"),
    ("SECRET/DoWnLoAdS", "[redacted-path]"),
    ("SECRET/User", "[redacted-path]"),
    ("SECRET/_word", "[redacted-path]"),
    ("\u200bbase/local", "[redacted-path]"),
    ("keep\vthis\f/home/SECRET", "keep\vthis\f[redacted-path]"),
    (
        f'keep\tthis\u00a0"/home/SECRET\r\n({_R04_URL})\tmore /etc/SECRET\nhttps://[::1]',
        f"keep\tthis\u00a0[redacted-path] ({_R04_URL}) https://[::1]",
    ),
])
def test_r04_token_classifier_redacts_path_exports(value, expected, bm_f_normalized_csv):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["label"] = value
    result, report, output = run_audit(returns, json.dumps(contract))

    assert result.verdict == "MATCH_DECLARED"
    assert output == bm_f_normalized_csv
    rendered = report_to_json(report)
    assert "SECRET" not in rendered
    assert "SECRET" not in output
    assert json.loads(rendered)["contracts"]["strategy"]["label"] == expected


@pytest.mark.parametrize("value", [
    "1/2", "2025/01/03", "base/local", "and/or", "NYSE/NASDAQ", "TR/NTR", _R04_URL,
    "https://example.org/x,/home/SECRET/y", "ratio 1/2 and base/local",
    '"[https://[::1]]"',
    "$HOME", "${HOME}", "%PATH%", "$env:USERPROFILE",
    "cost $5/2", "100% coverage",
    # Unicode lookalikes and zero-width characters are ordinary text in W2.
    "\u2044home\u2044SECRET \uff3chome\uff3cSECRET \u29f5home\u29f5SECRET \u200bbase",
])
def test_r04_token_classifier_preserves_prose_and_urls(value, bm_f_normalized_csv):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["label"] = value
    _, report, output = run_audit(returns, json.dumps(contract))

    assert output == bm_f_normalized_csv
    exported = json.loads(report_to_json(report))["contracts"]["strategy"]["label"]
    assert exported.encode("utf-8") == value.encode("utf-8")


@pytest.mark.parametrize(("value", "expected"), [
    ("https://user:pass@example.org/method", "https://redacted@example.org/method"),
    # FIX-R1-04c default-deny: y and x are not public allowlist names, so
    # their values redact even though they look innocuous.
    ("https://user@example.org:8080/x?y=1#z",
     "https://redacted@example.org:8080/x?y=[redacted-path]#z"),
    ("https://example.org/method", "https://example.org/method"),
    ("https://example.org/@user", "https://example.org/@user"),
    ("https://user%3Apass@example.org/", "https://redacted@example.org/"),
    ('"(HtTp://user@[2001:DB8::1]:080/%2f?x=%2B#)"',
     '"(HtTp://redacted@[2001:DB8::1]:080/%2f?x=[redacted-path]#)"'),
])
@pytest.mark.parametrize("after_path", [False, True], ids=["initial", "after-path"])
def test_r04_preserved_urls_mask_userinfo(value, expected, after_path):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["methodology_url"] = (
        f"see /home/SECRET/data.csv and {value}" if after_path else value
    )
    _, report, _ = run_audit(returns, json.dumps(contract))

    exported = json.loads(report_to_json(report))["contracts"]["strategy"]["methodology_url"]
    assert exported == (f"see [redacted-path] {expected}" if after_path else expected)


@pytest.mark.parametrize(("value", "expected"), [
    ("a:b", "[redacted-path]"),
    ("see C:SECRET end", "see [redacted-path]"),
    ("see C:", "see [redacted-path]"),
    ("from:C:value", "[redacted-path]"),
    ('see "C:SECRET"', "see [redacted-path]"),
    ("see 'C:SECRET'", "see [redacted-path]"),
    ("see [C:SECRET]", "see [redacted-path]"),
    ("path=C:value", "path=C:value"),
    ("x:/data", "[redacted-path]"),
    (r"~sam\Private\SECRET", "[redacted-path]"),
    ("from~sam/Private/SECRET", "[redacted-path]"),
    ("home:~sam", "home:~sam"),
    ("~sam", "~sam"),
    ("./Private/SECRET", "[redacted-path]"),
    (r"see (.\Private\SECRET)", "see [redacted-path]"),
    (f"see ../Private/SECRET then {_R04_URL}", f"see [redacted-path] {_R04_URL}"),
])
def test_r04_relative_path_start_boundaries(value, expected):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["label"] = value
    _, report, _ = run_audit(returns, json.dumps(contract))

    assert report["contracts"]["strategy"]["label"] == expected


@pytest.mark.parametrize(("value", "expected"), [
    ("see /x/SECRET.csv, keep this prose", "see [redacted-path]"),
    ("see /x/SECRET.csv and ~/Private.csv", "see [redacted-path]"),
    ("/x/SECRET.csv", "[redacted-path]"),
    ("from:/home/Private/SECRET", "[redacted-path]"),
    ("from=/home/Private/SECRET", "[redacted-path]"),
    (_R04_URL, _R04_URL),
    (f"see /home/x/y.csv and {_R04_URL}", f"see [redacted-path] {_R04_URL}"),
    (f"/x/SECRET {_R04_URL} then /y/Private", f"[redacted-path] {_R04_URL}"),
    ("base/local", "base/local"),
    ("a/b ratio", "a/b ratio"),
    ("ratio /", "ratio [redacted-path]"),
])
def test_r04_redacts_to_url_or_field_end(value, expected):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["strategy"]["methodology_url"] = value
    _, report, _ = run_audit(returns, json.dumps(contract))

    assert report["contracts"]["strategy"]["methodology_url"] == expected


@pytest.mark.parametrize("verdict", ["INVALID", "UNKNOWN"])
def test_r07_unavailable_audit_cumulatives_stay_null(verdict, report_validator):
    if verdict == "INVALID":
        returns, contract = _read_preset("BM-E")
        returns = returns.replace("strategy,0.015,", "strategy,0.016,")
        returns = returns.replace("strategy,-0.01,", "strategy,-0.03,")
    else:
        returns, text = _read_preset("BM-F")
        data = json.loads(text)
        for side in data["series"].values():
            side["currency"] = "EUR"
        contract = json.dumps(data)

    result, report, normalized = run_audit(returns, contract)
    assert result.verdict == verdict
    assert result.raw_spread is result.normalized_spread is normalized is None
    _assert_cumulative_values_are_null(report)
    report_validator.validate(report)


def test_r07_direct_bundle_reports_duplicate_pairs(report_validator):
    bundle = load_bundle(*_read_preset("BM-F"))
    bundle.returns.append(bundle.strategy_rows[0])
    result = audit_bundle(bundle)
    report = build_report(bundle, result, None)
    assert result.verdict == report["verdict"] == "INVALID"
    assert report["coverage"]["strategy_rows"] == 4
    assert report["coverage"]["benchmark_rows"] == 3
    assert report["coverage"]["duplicate_rows"] == 1
    assert report["coverage"]["missing_rows"] == 0
    _assert_cumulative_values_are_null(report)
    assert report["cumulative"]["raw_spread_comparable"] is True
    assert report["cumulative"]["raw_spread_basis"] == "comparable"
    report_validator.validate(report)


def test_r07_fee_mismatch_suppresses_cumulatives(report_validator):
    returns, text = _read_preset("BM-F")
    contract = json.loads(text)
    contract["series"]["benchmark"]["fee_basis"] = "gross"
    result, report, normalized = run_audit(returns, json.dumps(contract))

    assert result.verdict == report["verdict"] == "MISMATCH_UNRESOLVED"
    assert result.raw_spread == Decimal("0.001998954")
    assert normalized is None
    _assert_cumulative_values_are_null(report)
    report_validator.validate(report)


def test_r07_bm_a_exports_exact_spreads_and_waterfall_units(report_validator):
    result, report, _ = run_audit(*_read_preset("BM-A"))
    assert result.verdict == "RECONCILED"
    assert report["cumulative"]["raw_spread"] == "0.004566048375"
    assert report["cumulative"]["normalized_spread"] == "-0.001525039625"
    assert report["waterfall"]["units"] == "decimal_return"
    report_validator.validate(report)
    del report["waterfall"]["units"]
    assert not report_validator.is_valid(report)


@pytest.mark.parametrize(
    ("member", "duplicate", "location"),
    [
        ('"currency": "USD"', '"currency": "EUR", "currency": "USD"', "$.series.strategy"),
        ('"currency": "USD"', '"currency": "USD", "currency": "EUR"', "$.series.strategy"),
        ('"compounding": "geometric"', '"compounding": "SYNTHETIC", "compounding": "geometric"', "$.target"),
        ('"compounding": "geometric"', '"compounding": "geometric", "SYNTHETIC": [{"x": 1, "x": 2}]', "$.target.*[0]"),
    ],
)
def test_rr2_02_duplicate_members_are_structural_errors(member, duplicate, location, report_validator):
    returns, contract = _read_preset("BM-F")
    raw = contract.replace(member, duplicate, 1)
    assert raw != contract
    diagnostic = f"contract.json: {location} (duplicate_member)"

    result, report, normalized = run_audit(returns, raw)
    assert result.verdict == report["verdict"] == "INVALID"
    assert normalized is None
    assert report["warnings"] == [diagnostic]
    report_validator.validate(report)
    with pytest.raises(ValueError) as error:
        parse_contract_json(raw)
    assert str(error.value) == diagnostic


def test_rr2_02_duplicate_member_digest_hashes_raw_input():
    returns, contract = _read_preset("BM-F")
    raw = contract.replace('"currency": "USD"', '"currency": "EUR", "currency": "USD"', 1)
    expected = sha256(f"{returns}\n{raw}".encode()).hexdigest()

    first = run_audit(returns, raw)[1]
    second = run_audit(returns, raw)[1]
    assert first["input_sha256"] == second["input_sha256"] == expected
    assert first["input_sha256"] != run_audit(returns, contract)[1]["input_sha256"]


@pytest.mark.parametrize("use_field_name", [True, False], ids=["internal-name-on-wire", "missing-schema"])
def test_rr2_03_wire_requires_schema_alias(use_field_name):
    returns, contract = _read_preset("BM-F")
    data = json.loads(contract)
    version = data.pop("schema")
    if use_field_name:
        data["schema_version"] = version

    raw = json.dumps(data)
    result, report, normalized = run_audit(returns, raw)
    assert result.verdict == report["verdict"] == "INVALID"
    assert normalized is None
    with pytest.raises(ValueError, match="schema"):
        parse_contract_json(raw)


def test_rr2_03_internal_contract_accepts_field_name():
    _, contract = _read_preset("BM-F")
    preset_contract = parse_contract_json(contract)
    model_type = type(preset_contract)
    assert model_type(**preset_contract.model_dump()) == preset_contract


@pytest.mark.parametrize("compounding", [None, "arithmetic", 1])
def test_rr2_04_wire_rejects_invalid_compounding(compounding):
    returns, contract = _read_preset("BM-F")
    data = json.loads(contract)
    data["target"]["compounding"] = compounding
    result, report, normalized = run_audit(returns, json.dumps(data))
    assert result.verdict == report["verdict"] == "INVALID"
    assert normalized is None


@pytest.mark.parametrize("missing_currency", [False, True])
def test_rr2_04_missing_compounding_is_structural(missing_currency):
    returns, contract = _read_preset("BM-F")
    data = json.loads(contract)
    data["target"].pop("compounding")
    # Missing a required target field makes the contract structurally INVALID
    # (plan 5.3). UNKNOWN covers series declarations under 4.4.2.
    if missing_currency:
        data["series"]["strategy"].pop("currency")

    raw = json.dumps(data)
    result, report, normalized = run_audit(returns, raw)
    assert result.verdict == report["verdict"] == "INVALID"
    assert normalized is None
    with pytest.raises(ValueError, match="compounding"):
        parse_contract_json(raw)


def test_rr2_04_contract_schema_requires_target_compounding():
    _, contract = _read_preset("BM-F")
    data = json.loads(contract)
    data["target"].pop("compounding")
    schema = json.loads((REPO / "schemas/basismatch.contract.v1.schema.json").read_text())
    issues = list(Draft202012Validator(schema).iter_errors(data))
    assert [(list(issue.path), issue.validator) for issue in issues] == [(["target"], "required")]


@pytest.mark.parametrize("label", ["", 42])
def test_rr2_05_optional_label_uses_wire_string_or_null(label, report_validator):
    returns, contract = _read_preset("BM-F")
    clean_result, _, clean_normalized = run_audit(returns, contract)
    data = json.loads(contract)
    data["series"]["strategy"]["label"] = label
    raw = json.dumps(data)

    result, report, normalized = run_audit(returns, raw)
    report_validator.validate(report)
    if label == "":
        assert result.verdict == report["verdict"] == clean_result.verdict
        assert normalized == clean_normalized
        assert report["contracts"]["strategy"]["label"] is None
        assert parse_contract_json(raw).series.strategy.label is None
    else:
        assert result.verdict == report["verdict"] == "INVALID"
        assert normalized is None
        with pytest.raises(ValueError, match="label"):
            parse_contract_json(raw)


@pytest.mark.parametrize(
    ("field", "diagnostic"),
    [
        ("base_currency", "base_currency (string_pattern_mismatch)"),
        ("SYNTHETIC_MARKER", "root (extra_forbidden)"),
        ("source_name", "series.strategy.source_name (string_type)"),
    ],
)
def test_rr2_06_contract_diagnostics_omit_input_and_exception_chain(field, diagnostic):
    returns, contract = _read_preset("BM-F")
    data = json.loads(contract)
    marker = "SYNTHETIC_MARKER"
    if field == "source_name":
        data["series"]["strategy"][field] = {marker: marker}
    else:
        data[field] = marker
    raw = json.dumps(data)
    expected = f"contract.json: {diagnostic}"

    result, report, _ = run_audit(returns, raw)
    assert result.verdict == report["verdict"] == "INVALID"
    assert marker not in report_to_json(report)

    for parse in (parse_contract_json, lambda text: load_bundle(returns, text)):
        with pytest.raises(ValueError) as error:
            parse(raw)
        assert marker not in str(error.value)
        assert error.value.__cause__ is None
        assert error.value.__context__ is None
        assert str(error.value) == expected

    assert result.warnings == report["warnings"] == [expected]


@pytest.mark.parametrize("entry_point", [parse_returns_csv, load_bundle])
@pytest.mark.parametrize(
    ("original", "diagnostic"),
    [
```
