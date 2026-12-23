"""Tests for experiments/model_comparison.py. ask_model is mocked; no network calls."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

from claude_client import ClaudeClientError, ModelResponse

SCRIPT = Path(__file__).resolve().parent.parent / "experiments" / "model_comparison.py"
MODELS = {"FAST_MODEL": "fast/m", "CAPABLE_MODEL": "capable/m"}


@pytest.fixture
def mc() -> ModuleType:
    spec = importlib.util.spec_from_file_location("model_comparison", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["model_comparison"] = module
    spec.loader.exec_module(module)
    return module


def test_load_questions_reads_only_question_text(mc: ModuleType) -> None:
    questions = mc.load_questions(mc.QUESTIONS_PATH)
    assert [q.qid for q in questions] == ["Q1", "Q2", "Q3", "Q4", "Q5"]
    assert questions[0].text == "How many days of annual leave do I get at ZenCorp?"
    joined = " ".join(q.text for q in questions)
    for answer_fragment in ("18 working days", "31 March", "14 characters", "POL-"):
        assert answer_fragment not in joined


def test_load_models_missing(mc: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAST_MODEL", "fast/m")
    monkeypatch.delenv("CAPABLE_MODEL", raising=False)
    with pytest.raises(ClaudeClientError, match="CAPABLE_MODEL"):
        mc.load_models()


def test_same_settings_for_both_models(mc: ModuleType) -> None:
    questions = [mc.Question("Q1", "Leave?")]
    with patch.object(mc, "ask_model", return_value=ModelResponse("I don't know.", 50, 9)) as m:
        results = mc.run_experiment(MODELS, questions)
    calls = [{**c.kwargs, "q": c.args[0]} for c in m.call_args_list]
    assert [c["model"] for c in calls] == ["fast/m", "capable/m"]
    assert all(c["temperature"] == mc.TEMPERATURE and c["q"] == "Leave?" for c in calls)
    assert all(r.status == mc.STATUS_OK and r.latency_s >= 0 for r in results)


def test_api_error_does_not_stop_experiment(mc: ModuleType) -> None:
    questions = [mc.Question("Q1", "A?"), mc.Question("Q2", "B?")]
    error = ClaudeClientError("OpenRouter API error (HTTP 404): model not found")

    def fake(question: str, **kwargs: object) -> ModelResponse:
        if kwargs["model"] == "fast/m":
            raise error
        return ModelResponse("ok", 10, 5)

    with patch.object(mc, "ask_model", side_effect=fake):
        results = mc.run_experiment(MODELS, questions)
    assert len(results) == 4
    assert [r.status for r in results] == ["error", "ok", "error", "ok"]


def test_report_and_csv(mc: ModuleType, tmp_path: Path) -> None:
    results = [
        mc.RunResult("FAST_MODEL", "fast/m", "Q1", "Leave?", "ok", "No idea.", 1.25, 50, 9),
        mc.RunResult("CAPABLE_MODEL", "capable/m", "Q1", "Leave?", "error", "HTTP 404", 0.3, 0, 0),
    ]
    mc.write_csv(results, tmp_path / "r.csv")
    assert (tmp_path / "r.csv").read_text(encoding="utf-8").startswith("role,model,qid")
    report = mc.build_report(results, MODELS)
    assert "| FAST_MODEL (`fast/m`) | 1/1 | 1.25 | 50 | 9 | 0 |" in report
    assert "| CAPABLE_MODEL (`capable/m`) | 0/1 | - | 0 | 0 | 0 |" in report
    assert "### Q1 – Leave?" in report
