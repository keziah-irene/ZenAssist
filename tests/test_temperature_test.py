"""Tests for experiments/temperature_test.py. ask_model is mocked; no network calls."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

from claude_client import ClaudeClientError, ModelResponse

SCRIPT = Path(__file__).resolve().parent.parent / "experiments" / "temperature_test.py"


@pytest.fixture
def tt() -> ModuleType:
    spec = importlib.util.spec_from_file_location("temperature_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["temperature_test"] = module
    spec.loader.exec_module(module)
    return module


def test_run_once_success_sends_only_the_question(tt: ModuleType) -> None:
    with patch.object(tt, "ask_model", return_value=ModelResponse("I don't know.", 56, 10)) as m:
        result = tt.run_once(0.7, 1)
    m.assert_called_once_with(tt.QUESTION, temperature=0.7)
    assert (result.status, result.input_tokens, result.output_tokens) == (tt.STATUS_OK, 56, 10)


def test_unsupported_temperature_stops_early(tt: ModuleType) -> None:
    error = ClaudeClientError("OpenRouter API error (HTTP 400): temperature is not supported")
    with patch.object(tt, "ask_model", side_effect=error) as m:
        results = tt.run_temperature(0.7, 5)
    assert m.call_count == 1
    assert results[0].status == tt.STATUS_UNSUPPORTED


def test_other_errors_are_recorded_and_continue(tt: ModuleType) -> None:
    error = ClaudeClientError("OpenRouter API error (HTTP 402): more credits")
    with patch.object(tt, "ask_model", side_effect=error) as m:
        results = tt.run_temperature(0.0, 3)
    assert m.call_count == 3
    assert all(r.status == tt.STATUS_ERROR for r in results)


def test_outputs_written(tt: ModuleType, tmp_path: Path) -> None:
    results = [
        tt.RunResult(0.0, 1, tt.STATUS_OK, "A | b\nline two", 56, 10),
        tt.RunResult(0.7, 1, tt.STATUS_UNSUPPORTED, "temperature unsupported", 0, 0),
    ]
    csv_path, md_path = tmp_path / "r.csv", tmp_path / "r.md"
    tt.write_csv(results, csv_path)
    tt.write_report(results, md_path)

    assert csv_path.read_text(encoding="utf-8").startswith("temperature,run,status")
    report = md_path.read_text(encoding="utf-8")
    assert "| 0.0 | 1/1 | 1 | 56.0 | 10.0 |  |" in report
    assert "Temperature not supported by model" in report
    assert "> line two" in report
