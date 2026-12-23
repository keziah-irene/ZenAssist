"""Tests for app/cost_logger.py and its use in app/structured_output.py. No real API calls."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

import claude_client
from app import cost_logger
from app import structured_output as so
from app.cost_logger import ModelPrice, PricingError
from claude_client import ModelResponse

MODEL = "test/priced-model"
VALID_JSON = json.dumps(
    {
        "answer": "You get 18 days.",
        "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
        "confidence": "high",
    }
)
FIELDS = ["ts", "request_id", "model", "input_tokens", "output_tokens", "latency_ms", "cost_usd"]


@pytest.fixture
def pricing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A synthetic pricing file: $3 input and $15 output per million tokens."""
    path = tmp_path / "pricing.json"
    path.write_text(
        json.dumps({"models": {MODEL: {"input": 3.0, "output": 15.0}}}), encoding="utf-8"
    )
    monkeypatch.setenv(cost_logger.PRICING_FILE_ENV, str(path))
    cost_logger.load_pricing.cache_clear()
    cost_logger._warned_models.clear()
    return path


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_: object, **__: object) -> None:
        raise AssertionError("real API client must not be built in unit tests")

    monkeypatch.setattr(claude_client, "build_client", blocked)


def read_lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def reply(text: str, input_tokens: int, output_tokens: int, model: str = MODEL) -> ModelResponse:
    return ModelResponse(text, input_tokens, output_tokens, finish_reason="stop", model=model)


# ---------- cost calculation ----------


@pytest.mark.parametrize(
    ("input_tokens", "output_tokens", "expected"),
    [
        (1_000_000, 0, 3.0),
        (0, 1_000_000, 15.0),
        (1840, 96, 0.00696),  # 1840 x 3/1M + 96 x 15/1M
        (0, 0, 0.0),
    ],
)
def test_estimate_cost(input_tokens: int, output_tokens: int, expected: float) -> None:
    price = ModelPrice(input_per_mtok=3.0, output_per_mtok=15.0)
    assert cost_logger.estimate_cost(input_tokens, output_tokens, price) == pytest.approx(expected)


def test_real_pricing_file_is_valid_and_covers_configured_models() -> None:
    cost_logger.load_pricing.cache_clear()
    prices = cost_logger.load_pricing(cost_logger.DEFAULT_PRICING_PATH)

    assert {"anthropic/claude-haiku-5.5", "anthropic/claude-sonnet-5.6"} <= set(prices)
    assert all(p.input_per_mtok > 0 and p.output_per_mtok > 0 for p in prices.values())


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        json.dumps({"no_models": {}}),
        json.dumps({"models": {MODEL: {"input": "3", "output": 15}}}),
        json.dumps({"models": {MODEL: {"input": -1, "output": 15}}}),
        json.dumps({"models": {MODEL: {"output": 15}}}),
        json.dumps({"models": {MODEL: {"input": True, "output": 15}}}),
    ],
)
def test_bad_pricing_file_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(PricingError):
        cost_logger.load_pricing(path)


# ---------- records and file writing ----------


def test_record_has_exactly_the_required_fields(pricing_file: Path) -> None:
    record = cost_logger.build_record(
        "req-1", MODEL, 1840, 96, 2310, now=datetime(2026, 12, 17, 10, 42, 11, tzinfo=UTC)
    )

    assert list(record) == FIELDS
    assert record == {
        "ts": "2026-12-17T10:42:11Z",
        "request_id": "req-1",
        "model": MODEL,
        "input_tokens": 1840,
        "output_tokens": 96,
        "latency_ms": 2310,
        "cost_usd": pytest.approx(0.00696),
    }


def test_unknown_model_logged_with_null_cost_and_one_warning(
    pricing_file: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=cost_logger.__name__):
        first = cost_logger.build_record("r", "unknown/model", 10, 5, 100)
        cost_logger.build_record("r", "unknown/model", 10, 5, 100)

    assert first["cost_usd"] is None and first["input_tokens"] == 10
    assert caplog.text.count("no price configured for model unknown/model") == 1


def test_missing_pricing_file_gives_null_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(cost_logger.PRICING_FILE_ENV, str(tmp_path / "missing.json"))
    cost_logger.load_pricing.cache_clear()

    assert cost_logger.build_record("r", MODEL, 10, 5, 100)["cost_usd"] is None


def test_creates_logs_folder_and_appends_one_line_per_call(
    pricing_file: Path, usage_log_in_tmp: Path
) -> None:
    assert not usage_log_in_tmp.parent.exists()

    cost_logger.log_model_call("r1", MODEL, 100, 10, 50)
    cost_logger.log_model_call("r2", MODEL, 200, 20, 60)

    lines = read_lines(usage_log_in_tmp)
    assert [line["request_id"] for line in lines] == ["r1", "r2"]
    assert all(list(line) == FIELDS for line in lines)


def test_write_failure_does_not_raise(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")  # a file where a folder is needed

    with caplog.at_level(logging.WARNING, logger=cost_logger.__name__):
        ok = cost_logger.write_record({"ts": "x"}, blocked / "llm_usage.jsonl")

    assert ok is False
    assert "Usage log not written" in caplog.text


def test_relative_log_path_is_from_project_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cost_logger.LOG_PATH_ENV, "logs/other.jsonl")
    assert cost_logger.log_path() == cost_logger.PROJECT_ROOT / "logs" / "other.jsonl"


def test_default_log_path() -> None:
    assert cost_logger.DEFAULT_LOG_PATH == cost_logger.PROJECT_ROOT / "logs" / "llm_usage.jsonl"


# ---------- integration with structured_output ----------


def run(*responses: ModelResponse, question_id: str = "REQ-1") -> object:
    with patch.object(so, "ask_model", side_effect=list(responses)):
        return so.get_structured_answer("How many leave days?", "context", question_id=question_id)


def test_each_successful_call_logged_with_api_token_usage(
    pricing_file: Path, usage_log_in_tmp: Path
) -> None:
    run(reply(VALID_JSON, 1840, 96))

    [line] = read_lines(usage_log_in_tmp)
    assert line["request_id"] == "REQ-1"
    assert line["model"] == MODEL
    assert (line["input_tokens"], line["output_tokens"]) == (1840, 96)  # as returned by the API
    assert line["cost_usd"] == pytest.approx(0.00696)
    assert isinstance(line["latency_ms"], int) and line["latency_ms"] >= 0


def test_retried_request_logs_both_billed_calls(
    pricing_file: Path, usage_log_in_tmp: Path
) -> None:
    run(reply("not json", 500, 40), reply(VALID_JSON, 650, 30))

    lines = read_lines(usage_log_in_tmp)
    assert [(line["input_tokens"], line["output_tokens"]) for line in lines] == [(500, 40), (650, 30)]
    assert {line["request_id"] for line in lines} == {"REQ-1"}
    total = sum(float(str(line["cost_usd"])) for line in lines)
    assert total == pytest.approx((1150 * 3 + 70 * 15) / 1_000_000)


def test_failed_api_call_is_not_logged(pricing_file: Path, usage_log_in_tmp: Path) -> None:
    with (
        patch.object(so, "ask_model", side_effect=claude_client.ClaudeClientError("down")),
        pytest.raises(so.StructuredOutputError),
    ):
        so.get_structured_answer("Q?", "context", question_id="REQ-1")

    assert not usage_log_in_tmp.exists()


def test_log_contains_no_question_answer_or_key(
    pricing_file: Path, usage_log_in_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-secret-test-key")
    run(reply(VALID_JSON, 10, 5))

    text = usage_log_in_tmp.read_text(encoding="utf-8")
    for private in ("How many leave days?", "You get 18 days.", "sk-secret-test-key", "context"):
        assert private not in text


def test_logging_failure_does_not_break_the_answer(
    pricing_file: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")
    monkeypatch.setenv(cost_logger.LOG_PATH_ENV, str(blocked / "llm_usage.jsonl"))

    answer = run(reply(VALID_JSON, 10, 5))

    assert getattr(answer, "answer", None) == "You get 18 days."
