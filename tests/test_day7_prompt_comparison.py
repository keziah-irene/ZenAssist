"""Tests for experiments/day7_prompt_comparison.py. ask_model is mocked; no network calls."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

from claude_client import ClaudeClientError, ModelResponse

SCRIPT = Path(__file__).resolve().parent.parent / "experiments" / "day7_prompt_comparison.py"


@pytest.fixture
def pc() -> ModuleType:
    spec = importlib.util.spec_from_file_location("day7_prompt_comparison", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["day7_prompt_comparison"] = module
    spec.loader.exec_module(module)
    return module


def test_loads_all_ten_cases_with_labelled_context(pc: ModuleType) -> None:
    cases = pc.load_test_cases(pc.QUESTIONS_PATH)
    assert [c.qid for c in cases] == [f"Q{i}" for i in range(1, 11)]
    assert cases[0].question == "How many annual leave days do I get each year?"
    assert cases[0].context == (
        "POL-HR-001 1.1 - Employees receive 18 working days of annual leave per "
        "calendar year, accrued at 1.5 days per month."
    )
    assert cases[7].context.startswith("POL-FIN-001 3.2 - Hotel limit is Rs 6,000")


def test_expected_answers_are_not_sent(pc: ModuleType) -> None:
    for case in pc.load_test_cases(pc.QUESTIONS_PATH):
        sent = case.question + case.context
        assert "Expected answer" not in sent
        assert "Reasoning step" not in sent
    q8 = pc.load_test_cases(pc.QUESTIONS_PATH)[7]
    assert "Pune is not a metro" not in q8.context


def test_prompts_load_and_render(pc: ModuleType) -> None:
    prompts = pc.load_prompts(pc.PROMPT_VERSIONS)
    case = pc.TestCase("Q1", "Leave {days}?", "POL-HR-001 1.1 - 18 days.")
    for template in prompts.values():
        rendered = pc.render_prompt(template, case)
        assert "{context}" not in rendered and "{question}" not in rendered
        assert "POL-HR-001 1.1 - 18 days." in rendered and "Leave {days}?" in rendered


def test_missing_placeholder_rejected(pc: ModuleType, tmp_path: Path) -> None:
    bad = tmp_path / "bad.txt"
    bad.write_text("No placeholders here", encoding="utf-8")
    with pytest.raises(ValueError, match="context"):
        pc.load_prompts({"bad": bad})


def test_same_settings_for_both_versions_and_errors_recorded(pc: ModuleType) -> None:
    prompts = {"v1": "A {context} {question}", "v2": "B {context} {question}"}
    cases = [pc.TestCase("Q1", "Leave?", "CTX")]

    def fake(question: str, **kwargs: object) -> ModelResponse:
        if str(kwargs["system_prompt"]).startswith("B"):
            raise ClaudeClientError("OpenRouter API error (HTTP 500): boom")
        return ModelResponse("Eighteen days, friend.", 40, 5)

    with patch.object(pc, "ask_model", side_effect=fake) as m:
        results = pc.run_experiment(prompts, cases)

    temps = {c.kwargs["temperature"] for c in m.call_args_list}
    assert temps == {pc.TEMPERATURE}
    assert all("model" not in c.kwargs for c in m.call_args_list)
    assert [r.status for r in results] == ["ok", "error"]
    assert m.call_args_list[0].kwargs["system_prompt"] == "A CTX Leave?"


def test_report_has_empty_scoring_cells(pc: ModuleType) -> None:
    cases = [pc.TestCase("Q1", "Leave?", "CTX")]
    results = [
        pc.RunResult("v1", "Q1", "Leave?", "ok", "You get 18 days.", 1.0, 40, 6),
        pc.RunResult("v2", "Q1", "Leave?", "error", "HTTP 500", 0.5, 0, 0),
    ]
    report = pc.build_report(results, cases, "test/model")
    assert "| Q1 | v1 | 4 |  |  |  |" in report
    assert "| Q1 | v2 | error |  |  |  |" in report
    assert "Grounded in context (0/1)" in report
