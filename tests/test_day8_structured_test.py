"""Tests for experiments/day8_structured_test.py. All model calls are mocked."""

from __future__ import annotations

import json
import runpy
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

import claude_client
from app import structured_output as so
from app.models import Answer, Citation
from claude_client import ClaudeClientError, ModelResponse

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "experiments" / "day8_structured_test.py"

VALID = json.dumps({
    "answer": "You get 18 days.",
    "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
    "confidence": "high",
})
INVALID = "Sure! RAW-NOT-JSON"


@pytest.fixture(scope="module")
def mod() -> SimpleNamespace:
    return SimpleNamespace(**runpy.run_path(str(SCRIPT)))


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_: object, **__: object) -> None:
        raise AssertionError("real API client must not be built in unit tests")

    monkeypatch.setattr(claude_client, "build_client", blocked)


def reply(text: str) -> ModelResponse:
    return ModelResponse(answer=text, input_tokens=10, output_tokens=5, finish_reason="stop")


def run_with(mod: SimpleNamespace, *responses: Any, qid: str = "Q1") -> Any:
    test = next(q for q in mod.QUESTIONS if q.qid == qid)
    with patch.object(so, "ask_model", side_effect=list(responses)) as mock:
        result = mod.run_question(test)
    result.calls = mock.call_count
    return result


# ---------- question set and context ----------


def test_twenty_unique_questions(mod: SimpleNamespace) -> None:
    ids = [q.qid for q in mod.QUESTIONS]
    assert len(ids) == 20 and len(set(ids)) == 20


def test_every_context_section_exists_in_the_policies(mod: SimpleNamespace) -> None:
    for q in mod.QUESTIONS:
        assert mod.build_context(q.context_sections)


def test_expected_citation_is_in_the_context_sent(mod: SimpleNamespace) -> None:
    for q in mod.QUESTIONS:
        if q.expected_citation is not None:
            assert q.expected_citation in q.context_sections, q.qid


def test_unanswerable_questions_have_no_expected_citation(mod: SimpleNamespace) -> None:
    kinds = {q.qid: q.kind for q in mod.QUESTIONS if q.expected_citation is None}
    assert kinds == {"Q11": "Unanswerable", "Q12": "Unanswerable", "Q13": "Unanswerable"}


def test_read_section_joins_wrapped_lines(mod: SimpleNamespace, tmp_path: Path) -> None:
    (tmp_path / "POL-T-001.md").write_text(
        "---\ndoc_id: POL-T-001\n---\n## 1. A\n1.1 First line\ncontinues here.\n1.2 Next.\n",
        encoding="utf-8",
    )
    assert mod.read_section("POL-T-001", "1.1", tmp_path) == "First line continues here."
    assert mod.build_context((("POL-T-001", "1.2"),), tmp_path) == "POL-T-001 1.2 - Next."


def test_read_section_missing_raises(mod: SimpleNamespace, tmp_path: Path) -> None:
    (tmp_path / "POL-T-001.md").write_text("1.1 Only.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Section 9.9 not found"):
        mod.read_section("POL-T-001", "9.9", tmp_path)


# ---------- classification ----------


def test_valid_first_try(mod: SimpleNamespace) -> None:
    result = run_with(mod, reply(VALID))
    assert result.category == mod.VALID_FIRST_TRY
    assert result.calls == 1 and result.fallback_used is False
    assert result.failure_types == [] and result.expected_cited == "yes"


def test_valid_after_retry(mod: SimpleNamespace) -> None:
    result = run_with(mod, reply(INVALID), reply(VALID))
    assert result.category == mod.VALID_AFTER_RETRY
    assert result.calls == 2 and result.fallback_used is False
    assert result.failure_types == ["StructuredOutputError"]


def test_failed_fallback_used(mod: SimpleNamespace) -> None:
    result = run_with(mod, reply(INVALID), reply(""))
    assert result.category == mod.FAILED_FALLBACK
    assert result.calls == 2 and result.fallback_used is True
    assert result.answer == so.fallback_answer()
    assert result.failure_types == ["StructuredOutputError", "EmptyResponseError"]


def test_model_abstaining_on_first_try_is_not_counted_as_fallback(mod: SimpleNamespace) -> None:
    """A valid abstained answer looks like the fallback but is a first-try success."""
    abstained = so.fallback_answer().model_dump_json()
    result = run_with(mod, reply(abstained), qid="Q11")
    assert result.category == mod.VALID_FIRST_TRY and result.fallback_used is False
    assert result.expected_cited == "n/a"


def test_api_error_is_reported_separately(mod: SimpleNamespace) -> None:
    result = run_with(mod, ClaudeClientError("OpenRouter API error (HTTP 503)"))
    assert result.category == mod.API_ERROR and result.answer is None
    assert "HTTP 503" in (result.error or "")


def test_wrong_citation_marked_not_cited(mod: SimpleNamespace) -> None:
    other = VALID.replace('"1.1"', '"1.2"')
    assert run_with(mod, reply(other)).expected_cited == "no"


def test_handler_removed_after_each_run(mod: SimpleNamespace) -> None:
    before = list(so.logger.handlers)
    run_with(mod, reply(INVALID), reply(INVALID))
    assert so.logger.handlers == before


# ---------- report ----------


def make_results(mod: SimpleNamespace) -> list[Any]:
    q = mod.QUESTIONS
    good = Answer(answer="18 | days\nok", citations=[Citation(doc_id="POL-HR-001", section="1.1")],
                  confidence="high")
    return [
        mod.RunResult(q[0], mod.VALID_FIRST_TRY, good),
        mod.RunResult(q[1], mod.VALID_AFTER_RETRY, good, ["TruncatedResponseError"]),
        mod.RunResult(q[2], mod.FAILED_FALLBACK, so.fallback_answer(),
                      ["StructuredOutputError", "StructuredOutputError"]),
        mod.RunResult(q[3], mod.API_ERROR, error="Model call failed"),
    ]


def test_report_summary_counts(mod: SimpleNamespace) -> None:
    text = mod.render_markdown(make_results(mod), "test/model", "2026-12-23")
    assert "| Valid first try | 1 | 25% |" in text
    assert "| Valid after retry | 1 | 25% |" in text
    assert "| Failed (fallback used) | 1 | 25% |" in text
    assert "| API error (not classified) | 1 | 25% |" in text
    assert "**Schema-valid after retry:** 2/4 (50%)" in text
    assert "**Fallback used:** 1" in text


def test_report_rows_are_safe_markdown(mod: SimpleNamespace) -> None:
    text = mod.render_markdown(make_results(mod), "test/model", "2026-12-23")
    rows = [line for line in text.splitlines() if line.startswith("| Q")]
    assert len(rows) == 4
    assert all(row.count(" | ") == 11 for row in rows)  # 12 columns, no broken cells
    assert "18 \\| days ok" in rows[0]
    assert "POL-HR-001 1.1" in rows[0]


def test_report_without_api_errors_has_no_error_row(mod: SimpleNamespace) -> None:
    text = mod.render_markdown(make_results(mod)[:3], "test/model", "2026-12-23")
    assert "API error (not classified)" not in text
