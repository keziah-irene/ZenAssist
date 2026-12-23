"""Tests for app.structured_output. ask_model is mocked; no network calls."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from app import structured_output as so
from app.models import Answer
from claude_client import ClaudeClientError, ModelResponse

CONTEXT = "POL-HR-001 1.1 - Employees receive 18 working days of annual leave per calendar year."
QUESTION = "How many annual leave days do I get?"


def _reply(text: str) -> ModelResponse:
    return ModelResponse(answer=text, input_tokens=10, output_tokens=5)


def _ask(text: str) -> Answer:
    with patch.object(so, "ask_model", return_value=_reply(text)):
        return so.get_structured_answer(QUESTION, CONTEXT)


def test_valid_json_returns_answer() -> None:
    raw = json.dumps(
        {"answer": "You get 18 days.", "citations": ["POL-HR-001"], "confidence": "high"}
    )
    result = _ask(raw)
    assert isinstance(result, Answer)
    assert result.citations == ["POL-HR-001"] and result.abstained is False


def test_abstained_answer_without_citations_is_valid() -> None:
    raw = json.dumps(
        {"answer": so.NOT_FOUND_ANSWER, "citations": [], "confidence": "low", "abstained": True}
    )
    assert _ask(raw).abstained is True


def test_prompt_contains_schema_context_and_question() -> None:
    raw = json.dumps({"answer": "x", "citations": ["POL-HR-001"], "confidence": "high"})
    with patch.object(so, "ask_model", return_value=_reply(raw)) as mock:
        so.get_structured_answer(QUESTION, CONTEXT)
    kwargs = mock.call_args.kwargs
    assert json.dumps(Answer.model_json_schema(), indent=2) in kwargs["system_prompt"]
    assert "ONLY one JSON object" in kwargs["system_prompt"]
    assert kwargs["temperature"] == 0
    user = mock.call_args.args[0]
    assert f"<context>\n{CONTEXT}\n</context>" in user and QUESTION in user


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("Sure! You get 18 days.", "valid JSON"),
        ('```json\n{"answer": "x", "citations": ["P"], "confidence": "high"}\n```', "valid JSON"),
        ('["not", "an", "object"]', "expected an object"),
        ('{"answer": "18 days", "confidence": "high"}', "citations must contain"),
        ('{"answer": "  ", "citations": ["P"], "confidence": "high"}', "answer"),
        ('{"answer": "x", "citations": ["P"], "confidence": "sure"}', "confidence"),
    ],
)
def test_invalid_output_raises_and_never_returns_raw(raw: str, message: str) -> None:
    with pytest.raises(so.StructuredOutputError, match=message) as info:
        _ask(raw)
    assert info.value.raw_output == raw


def test_client_error_is_wrapped() -> None:
    error = ClaudeClientError("OpenRouter API error (HTTP 402): credits")
    with (
        patch.object(so, "ask_model", side_effect=error),
        pytest.raises(so.StructuredOutputError, match="Model call failed"),
    ):
        so.get_structured_answer(QUESTION, CONTEXT)


def test_empty_question_rejected_without_calling_model() -> None:
    with (
        patch.object(so, "ask_model") as mock,
        pytest.raises(so.StructuredOutputError, match="empty"),
    ):
        so.get_structured_answer("   ", CONTEXT)
    mock.assert_not_called()
