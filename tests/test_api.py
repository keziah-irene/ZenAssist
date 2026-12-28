"""API tests for GET /health and POST /ask.

POST /ask runs the real RAG answer and claude_client code; only retrieval (one fixed chunk)
and the OpenAI SDK client are replaced with fakes, so no real API request is ever made.
Provider failures are simulated by making the fake client raise real SDK errors.
"""

import json
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import app/ from any directory

import claude_client
from app import main
from app.ingestion import EmbeddingError
from app.main import (
    PROVIDER_ERROR_MESSAGE,
    SEARCH_UNAVAILABLE_MESSAGE,
    UNAVAILABLE_MESSAGE,
    app,
)
from app.models import MAX_QUESTION_LENGTH, Answer
from app.rag import PromptTemplateError, build_prompt
from app.reranking import RerankingError
from app.retrieval import SearchResult, VectorStoreNotFoundError
from app.structured_output import NOT_FOUND_ANSWER, fallback_answer

pytestmark = pytest.mark.usefixtures("leave_chunk")
client = TestClient(app)

FAKE_KEY = "sk-test-not-a-real-key-1234"
QUESTION = "How many days of annual leave do I get?"
PROVIDER_SECRET_TEXT = "PROVIDER-DETAIL-should-not-leak"
RAW_MODEL_TEXT = "RAW-MODEL-OUTPUT-should-not-leak"
ABSTAINED = {"answer": NOT_FOUND_ANSWER, "citations": [], "confidence": "low", "abstained": True}
CITED = {
    "answer": "You get 18 working days of annual leave per year. [POL-HR-001 1.1]",
    "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
    "confidence": "high",
    "abstained": False,
}
# What the model returns: chunk_ids, from which the API builds the citations.
MODEL_ABSTAINED = {
    "answer": NOT_FOUND_ANSWER, "chunk_ids": [], "confidence": "low", "abstained": True
}
MODEL_CITED = {
    "answer": "You get 18 working days of annual leave per year.",
    "chunk_ids": ["POL-HR-001#1.1"],
    "confidence": "high",
    "abstained": False,
}
REQUEST = httpx2.Request("POST", "https://openrouter.test/api/v1/chat/completions")


def completion(text: str) -> Any:
    """A minimal fake chat completion with one choice."""
    choice = MagicMock(finish_reason="stop", native_finish_reason="end_turn")
    choice.message.content = text
    choice.message.refusal = None
    return MagicMock(choices=[choice], usage=MagicMock(prompt_tokens=50, completion_tokens=20))


def status_error(cls: type[openai.APIStatusError], code: int) -> openai.APIStatusError:
    return cls(PROVIDER_SECRET_TEXT, response=httpx2.Response(code, request=REQUEST), body=None)


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Synthetic settings so claude_client never reads the real .env values."""
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://openrouter.test/api/v1")
    monkeypatch.setenv("CLAUDE_MODEL", "test/model")
    monkeypatch.delenv("MODEL_TIMEOUT_SECONDS", raising=False)


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> Callable[..., MagicMock]:
    """Replace the SDK client. Call with completions and/or exceptions, in order."""

    def install(*outcomes: Any) -> MagicMock:
        fake = MagicMock()
        fake.chat.completions.create.side_effect = list(outcomes)
        monkeypatch.setattr(claude_client, "build_client", lambda config: fake)
        return fake.chat.completions.create

    return install


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record retry waits instead of sleeping, so tests run instantly."""
    recorded: list[float] = []
    monkeypatch.setattr(claude_client, "_sleep", recorded.append)
    return recorded


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if a test reaches the real SDK client without installing a fake."""

    def blocked(config: Any) -> None:
        raise AssertionError("real API client must not be built in unit tests")

    monkeypatch.setattr(claude_client, "build_client", blocked)


def user_message(create: MagicMock, call: int = 0) -> str:
    return str(create.call_args_list[call].kwargs["messages"][1]["content"])


# ---------- GET /health ----------


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_does_not_call_the_model(sdk: Callable[..., MagicMock]) -> None:
    create = sdk()

    assert client.get("/health").status_code == 200
    create.assert_not_called()


# ---------- POST /ask: success ----------


def test_ask_returns_validated_answer(sdk: Callable[..., MagicMock]) -> None:
    create = sdk(completion(json.dumps(MODEL_CITED)))

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 200
    assert response.json() == CITED
    assert Answer.model_validate(response.json())
    assert create.call_count == 1


def test_ask_sends_question_with_retrieved_context(
    sdk: Callable[..., MagicMock], leave_chunk: SearchResult
) -> None:
    create = sdk(completion(json.dumps(MODEL_ABSTAINED)))

    client.post("/ask", json={"text": f"  {QUESTION}  "})

    assert user_message(create) == build_prompt(QUESTION, [leave_chunk])
    assert leave_chunk.text in user_message(create)


@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
@pytest.mark.parametrize(
    "error", [VectorStoreNotFoundError, EmbeddingError, PromptTemplateError, RerankingError]
)
def test_policy_search_failure_returns_safe_503(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    path: str,
    error: type[Exception],
) -> None:
    def fail(*args: object) -> None:
        raise error("C:/secret/path")

    monkeypatch.setattr("app.rag_answer.retrieve_configured", fail)

    response = client.post(path, json={"text": QUESTION})

    assert response.status_code == 503
    assert response.json() == {"detail": SEARCH_UNAVAILABLE_MESSAGE}
    assert error.__name__ in caplog.text
    assert "C:/secret/path" not in caplog.text


def test_ask_abstained_answer_returned(sdk: Callable[..., MagicMock]) -> None:
    sdk(completion(json.dumps(MODEL_ABSTAINED)))

    response = client.post("/ask", json={"text": QUESTION, "asked_by": "Test User"})

    assert response.status_code == 200
    assert response.json() == ABSTAINED


def test_ask_invalid_output_twice_returns_fallback_not_raw_text(
    sdk: Callable[..., MagicMock],
) -> None:
    create = sdk(completion(f"Sure! {RAW_MODEL_TEXT}"), completion(RAW_MODEL_TEXT))

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 200
    assert response.json() == fallback_answer().model_dump()
    assert RAW_MODEL_TEXT not in response.text
    assert create.call_count == 2


def test_ask_question_at_max_length_returns_200(sdk: Callable[..., MagicMock]) -> None:
    sdk(completion(json.dumps(MODEL_ABSTAINED)))

    response = client.post("/ask", json={"text": "a" * MAX_QUESTION_LENGTH})

    assert response.status_code == 200


# ---------- POST /ask: provider failures ----------


@pytest.mark.parametrize(
    "error",
    [
        openai.APITimeoutError(request=REQUEST),
        openai.APIConnectionError(message=PROVIDER_SECRET_TEXT, request=REQUEST),
        status_error(openai.RateLimitError, 429),
        status_error(openai.InternalServerError, 500),
        status_error(openai.InternalServerError, 503),
    ],
    ids=["timeout", "connection", "rate_limit_429", "server_500", "server_503"],
)
def test_temporary_provider_failure_returns_friendly_503(
    sdk: Callable[..., MagicMock], error: openai.OpenAIError
) -> None:
    create = sdk(*[error] * claude_client.MAX_ATTEMPTS)

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE_MESSAGE}
    # claude_client retries temporary errors; structured_output does not retry API errors.
    assert create.call_count == claude_client.MAX_ATTEMPTS


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (status_error(openai.AuthenticationError, 401), 401),
        (status_error(openai.PermissionDeniedError, 403), 403),
        (status_error(openai.APIStatusError, 402), 402),  # OpenRouter: out of credits
        (status_error(openai.BadRequestError, 400), 400),
    ],
    ids=["invalid_key_401", "forbidden_403", "no_credits_402", "bad_request_400"],
)
def test_other_provider_failure_returns_502(
    sdk: Callable[..., MagicMock], error: openai.OpenAIError, code: int
) -> None:
    sdk(error)

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 502
    assert response.json() == {"detail": PROVIDER_ERROR_MESSAGE}


def test_invalid_key_never_revealed(
    sdk: Callable[..., MagicMock], caplog: pytest.LogCaptureFixture
) -> None:
    sdk(status_error(openai.AuthenticationError, 401))

    with caplog.at_level(logging.DEBUG):
        response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 502
    for text in (response.text, caplog.text):
        assert FAKE_KEY not in text
        assert PROVIDER_SECRET_TEXT not in text


def test_failure_log_has_request_id_and_type_only(
    sdk: Callable[..., MagicMock], caplog: pytest.LogCaptureFixture
) -> None:
    sdk(*[openai.APITimeoutError(request=REQUEST)] * claude_client.MAX_ATTEMPTS)

    with caplog.at_level(logging.ERROR, logger=main.__name__):
        client.post("/ask", json={"text": QUESTION})

    [record] = [r for r in caplog.records if r.name == main.__name__]
    message = record.getMessage()
    assert "request_id=" in message and "error=APITimeoutError" in message
    assert "temporary=True" in message
    assert QUESTION not in message


def test_missing_configuration_returns_502_without_calling_model(
    monkeypatch: pytest.MonkeyPatch, sdk: Callable[..., MagicMock]
) -> None:
    create = sdk()
    monkeypatch.delenv("OPENROUTER_API_KEY")

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 502
    assert response.json() == {"detail": PROVIDER_ERROR_MESSAGE}
    create.assert_not_called()


def test_client_is_built_with_the_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real build_client passes the configured timeout to the SDK."""
    monkeypatch.undo()  # restore the real build_client
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://openrouter.test/api/v1")
    monkeypatch.setenv("CLAUDE_MODEL", "test/model")
    monkeypatch.setenv("MODEL_TIMEOUT_SECONDS", "12.5")

    sdk_client = claude_client.build_client(claude_client.load_config())

    assert sdk_client.timeout == 12.5


# ---------- POST /ask: request validation (model never called) ----------


def test_ask_empty_question_returns_422(sdk: Callable[..., MagicMock]) -> None:
    create = sdk()

    response = client.post("/ask", json={"text": ""})

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "text"]
    assert errors[0]["type"] == "value_error"
    assert "must not be empty or whitespace only" in errors[0]["msg"]
    create.assert_not_called()


def test_ask_missing_text_field_returns_422() -> None:
    response = client.post("/ask", json={})

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "text"]
    assert errors[0]["type"] == "missing"


def test_ask_missing_body_returns_422() -> None:
    response = client.post("/ask")

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body"]
    assert errors[0]["type"] == "missing"


def test_ask_short_question_returns_422() -> None:
    response = client.post("/ask", json={"text": "ab"})

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "text"]
    assert "must be at least 3 characters" in errors[0]["msg"]


def test_ask_question_over_max_length_returns_422() -> None:
    """F7 regression test: an over-long question is rejected before any processing."""
    response = client.post("/ask", json={"text": "a" * (MAX_QUESTION_LENGTH + 1)})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "text"]


# ---------- POST /ask/stream ----------


def parse_events(body: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse a Server-Sent Events body into (event, data) pairs."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_stream_sends_chunks_then_full_answer(sdk: Callable[..., MagicMock]) -> None:
    create = sdk(completion(json.dumps(MODEL_CITED)))

    response = client.post("/ask/stream", json={"text": QUESTION})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_events(response.text)
    chunks = [data["text"] for name, data in events if name == "chunk"]
    assert len(chunks) > 1  # streamed in several pieces
    assert "".join(chunks) == CITED["answer"]
    assert events[-1] == ("answer", CITED)  # final event: every Answer field, incl. citations
    assert Answer.model_validate(events[-1][1])
    assert [name for name, _ in events].count("answer") == 1
    assert create.call_count == 1


def test_stream_abstained_answer(sdk: Callable[..., MagicMock]) -> None:
    sdk(completion(json.dumps(MODEL_ABSTAINED)))

    events = parse_events(client.post("/ask/stream", json={"text": QUESTION}).text)

    assert "".join(d["text"] for n, d in events if n == "chunk") == NOT_FOUND_ANSWER
    assert events[-1] == ("answer", ABSTAINED)


def test_stream_matches_ask(sdk: Callable[..., MagicMock]) -> None:
    sdk(completion(json.dumps(MODEL_CITED)), completion(json.dumps(MODEL_CITED)))

    plain = client.post("/ask", json={"text": QUESTION}).json()
    streamed = parse_events(client.post("/ask/stream", json={"text": QUESTION}).text)[-1][1]

    assert streamed == plain


def test_stream_invalid_output_streams_fallback_not_raw_text(
    sdk: Callable[..., MagicMock],
) -> None:
    sdk(completion(f"Sure! {RAW_MODEL_TEXT}"), completion(RAW_MODEL_TEXT))

    response = client.post("/ask/stream", json={"text": QUESTION})

    assert response.status_code == 200
    assert RAW_MODEL_TEXT not in response.text
    assert parse_events(response.text)[-1] == ("answer", fallback_answer().model_dump())


@pytest.mark.parametrize(
    ("error", "code", "message"),
    [
        (openai.APITimeoutError(request=REQUEST), 503, UNAVAILABLE_MESSAGE),
        (status_error(openai.AuthenticationError, 401), 502, PROVIDER_ERROR_MESSAGE),
    ],
    ids=["timeout_503", "invalid_key_502"],
)
def test_stream_errors_return_status_before_streaming(
    sdk: Callable[..., MagicMock], error: openai.OpenAIError, code: int, message: str
) -> None:
    sdk(*[error] * claude_client.MAX_ATTEMPTS)

    response = client.post("/ask/stream", json={"text": QUESTION})

    assert response.status_code == code
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": message}
    assert FAKE_KEY not in response.text and PROVIDER_SECRET_TEXT not in response.text


def test_stream_empty_question_returns_422(sdk: Callable[..., MagicMock]) -> None:
    create = sdk()

    response = client.post("/ask/stream", json={"text": "  "})

    assert response.status_code == 422
    create.assert_not_called()


@pytest.mark.parametrize(
    "text",
    [
        "You get 18 days.",
        "  Leading and trailing spaces  ",
        "One",
        "Line one.\nLine two with \"quotes\" and ₹ symbol.",
        "a b c d e f g h i j",
    ],
)
def test_split_into_chunks_keeps_exact_text(text: str) -> None:
    chunks = main.split_into_chunks(text, words_per_chunk=3)

    assert "".join(chunks) == text
    assert all(len(chunk.split()) <= 3 for chunk in chunks)


def test_split_into_chunks_empty_text() -> None:
    assert main.split_into_chunks("") == []


def test_sse_event_data_is_one_line() -> None:
    event = main.sse_event("chunk", {"text": "line one\nline two"})

    assert event.count("\n") == 3  # "event:" line, "data:" line, blank separator line
    assert event.endswith("\n\n")


# ---------- retries seen through POST /ask ----------


def test_temporary_error_then_success_returns_answer(
    sdk: Callable[..., MagicMock], waits: list[float]
) -> None:
    create = sdk(status_error(openai.RateLimitError, 429), completion(json.dumps(MODEL_CITED)))

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 200
    assert response.json() == CITED
    assert create.call_count == 2
    assert len(waits) == 1


def test_invalid_key_is_not_retried(sdk: Callable[..., MagicMock], waits: list[float]) -> None:
    create = sdk(status_error(openai.AuthenticationError, 401))

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 502
    assert create.call_count == 1
    assert waits == []


def test_exhausted_timeouts_return_503_after_all_attempts(
    sdk: Callable[..., MagicMock], waits: list[float]
) -> None:
    create = sdk(*[openai.APITimeoutError(request=REQUEST)] * claude_client.MAX_ATTEMPTS)

    response = client.post("/ask", json={"text": QUESTION})

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE_MESSAGE}
    assert create.call_count == claude_client.MAX_ATTEMPTS == 3
    assert len(waits) == claude_client.MAX_ATTEMPTS - 1  # waits only between attempts
