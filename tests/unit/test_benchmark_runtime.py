"""Verify the benchmark command's exit status without running timed audits."""

from pathlib import Path
from runpy import run_path
from unittest.mock import Mock, call

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "benchmark_runtime.py"


@pytest.mark.parametrize(("median_seconds", "exit_code"), [(4.0, 1), (3.0, 0)])
def test_main_exits_with_status_for_10k_median(monkeypatch, median_seconds, exit_code):
    main = run_path(str(_SCRIPT))["main"]
    benchmark = Mock(side_effect=[median_seconds, 5.0])
    monkeypatch.setitem(main.__globals__, "benchmark", benchmark)

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == exit_code
    assert benchmark.call_args_list == [call(10_000), call(20_000)]
