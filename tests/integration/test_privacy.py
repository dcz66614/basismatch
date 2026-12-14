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
