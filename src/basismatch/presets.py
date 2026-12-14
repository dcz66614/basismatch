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
