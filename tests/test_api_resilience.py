"""Resilience tests for POST /ask: timeouts, invalid keys, retries, backoff and cost logging.

Every test goes through the real FastAPI app, structured_output and claude_client code.
Only the OpenAI SDK client is replaced with a fake that returns synthetic completions or
raises real SDK errors, so no OpenRouter request is ever made. Retry waits are recorded
instead of slept, and usage logs go to a temporary file (see conftest.py).
"""

import json
import logging
import random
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
from app.main import PROVIDER_ERROR_MESSAGE, UNAVAILABLE_MESSAGE, app

pytestmark = pytest.mark.usefixtures("leave_chunk")
client = TestClient(app)

FAKE_KEY = "sk-or-v1-synthetic-test-key-0000"
MODEL = "test/model"
SERVED_MODEL = "test/model-served"
QUESTION = "How many days of annual leave do I get?"
REQUEST = httpx2.Request("POST", "https://openrouter.test/api/v1/chat/completions")
ANSWER = {
    "answer": "You get 18 working days of annual leave per year. [POL-HR-001 1.1]",
    "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
    "confidence": "high",
    "abstained": False,
}
# What the model returns: chunk_ids, from which the API builds the citations.
MODEL_ANSWER = {
    "answer": "You get 18 working days of annual leave per year.",
    "chunk_ids": ["POL-HR-001#1.1"],
    "confidence": "high",
    "abstained": False,
}
REQUEST_ID_LENGTH = 8  # app.main uses uuid4().hex[:8]


# ---------- helpers ----------


def completion(
    text: str = json.dumps(MODEL_ANSWER),
    input_tokens: int = 50,
    output_tokens: int = 20,
    model: str | None = SERVED_MODEL,
) -> Any:
    """A minimal fake chat completion with one choice and the given usage."""
    choice = MagicMock(finish_reason="stop", native_finish_reason="end_turn")
    choice.message.content = text
    choice.message.refusal = None
    usage = MagicMock(prompt_tokens=input_tokens, completion_tokens=output_tokens)
    return MagicMock(choices=[choice], usage=usage, model=model)


def status_error(
    cls: type[openai.APIStatusError],
    code: int,
    message: str = "provider error",
    headers: dict[str, str] | None = None,
) -> openai.APIStatusError:
    """A real SDK status error, as the OpenAI SDK would raise it."""
    response = httpx2.Response(code, request=REQUEST, headers=headers or {})
    return cls(message, response=response, body=None)


def timeout_error() -> openai.APITimeoutError:
    return openai.APITimeoutError(request=REQUEST)


def read_log(path: Path) -> list[dict[str, Any]]:
    """Every record in the usage log, or [] if nothing was written."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def ask() -> Any:
    return client.post("/ask", json={"text": QUESTION})


# ---------- fixtures ----------


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Synthetic settings, so the real .env values are never used."""
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://openrouter.test/api/v1")
    monkeypatch.setenv("CLAUDE_MODEL", MODEL)
    monkeypatch.delenv("MODEL_TIMEOUT_SECONDS", raising=False)


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if a test reaches the real SDK client without installing a fake."""

    def blocked(config: Any) -> None:
        raise AssertionError("real API client must not be built in unit tests")

    monkeypatch.setattr(claude_client, "build_client", blocked)


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record retry waits instead of sleeping, so tests run instantly."""
    recorded: list[float] = []
    monkeypatch.setattr(claude_client, "_sleep", recorded.append)
    return recorded


@pytest.fixture
def no_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the random jitter so backoff waits are exact."""
    monkeypatch.setattr(random, "uniform", lambda low, high: 0.0)


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> Callable[..., MagicMock]:
    """Replace the SDK client. Call with completions and/or exceptions, in order."""

    def install(*outcomes: Any) -> MagicMock:
        fake = MagicMock()
        fake.chat.completions.create.side_effect = list(outcomes)
        monkeypatch.setattr(claude_client, "build_client", lambda config: fake)
        return fake.chat.completions.create

    return install


@pytest.fixture
def pricing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Synthetic prices for the served model: $1 input and $4 output per million tokens."""
    path = tmp_path / "pricing.json"
    path.write_text(
        json.dumps({"models": {SERVED_MODEL: {"input": 1.0, "output": 4.0}}}), encoding="utf-8"
    )
    monkeypatch.setenv("MODEL_PRICING_FILE", str(path))


# ---------- 1. timeout -> 503 with a friendly error ----------


def test_timeout_returns_503_with_friendly_message(sdk: Callable[..., MagicMock]) -> None:
    sdk(*[timeout_error()] * claude_client.MAX_ATTEMPTS)

    response = ask()

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE_MESSAGE}
    # Friendly: no exception names, status codes or provider wording for the employee.
    for technical in ("Timeout", "APITimeoutError", "OpenRouter", "openai", "Traceback"):
        assert technical not in response.text


def test_timeout_then_success_returns_answer(sdk: Callable[..., MagicMock]) -> None:
    create = sdk(timeout_error(), completion())

    response = ask()

    assert response.status_code == 200
    assert response.json() == ANSWER
    assert create.call_count == 2


# ---------- 2. invalid API key -> 502 ----------


def test_invalid_key_returns_502(sdk: Callable[..., MagicMock]) -> None:
    sdk(status_error(openai.AuthenticationError, 401, "Invalid API key"))

    response = ask()

    assert response.status_code == 502
    assert response.json() == {"detail": PROVIDER_ERROR_MESSAGE}


# ---------- 3. invalid API key is not retried ----------


def test_invalid_key_is_not_retried(sdk: Callable[..., MagicMock], waits: list[float]) -> None:
    # A second outcome is queued: if the client retried, it would get a valid answer (200).
    create = sdk(status_error(openai.AuthenticationError, 401), completion())

    response = ask()

    assert response.status_code == 502
    assert create.call_count == 1
    assert waits == []


def test_invalid_key_is_not_retryable() -> None:
    assert claude_client.is_retryable(status_error(openai.AuthenticationError, 401)) is False


# ---------- 4. rate limit (429) triggers retries ----------


def test_rate_limit_is_retried_until_success(
    sdk: Callable[..., MagicMock], waits: list[float]
) -> None:
    rate_limited = status_error(openai.RateLimitError, 429)
    create = sdk(rate_limited, rate_limited, completion())

    response = ask()

    assert response.status_code == 200
    assert response.json() == ANSWER
    assert create.call_count == 3
    assert len(waits) == 2


def test_rate_limit_on_every_attempt_returns_503(
    sdk: Callable[..., MagicMock], waits: list[float]
) -> None:
    create = sdk(*[status_error(openai.RateLimitError, 429)] * claude_client.MAX_ATTEMPTS)

    response = ask()

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE_MESSAGE}
    assert create.call_count == claude_client.MAX_ATTEMPTS
    assert len(waits) == claude_client.MAX_ATTEMPTS - 1


def test_rate_limit_waits_for_retry_after_header(
    sdk: Callable[..., MagicMock], waits: list[float]
) -> None:
    sdk(status_error(openai.RateLimitError, 429, headers={"retry-after": "2"}), completion())

    assert ask().status_code == 200
    assert waits == [2.0]


def test_rate_limit_with_too_long_retry_after_fails_at_once(
    sdk: Callable[..., MagicMock], waits: list[float]
) -> None:
    too_long = str(int(claude_client.MAX_RETRY_AFTER_SECONDS) + 1)
    create = sdk(
        status_error(openai.RateLimitError, 429, headers={"retry-after": too_long}), completion()
    )

    response = ask()

    assert response.status_code == 503
    assert create.call_count == 1
    assert waits == []


# ---------- 5. server errors use exponential backoff ----------


@pytest.mark.parametrize("code", [500, 502, 503])
def test_server_errors_back_off_exponentially(
    sdk: Callable[..., MagicMock], waits: list[float], no_jitter: None, code: int
) -> None:
    create = sdk(*[status_error(openai.InternalServerError, code)] * claude_client.MAX_ATTEMPTS)

    response = ask()

    assert response.status_code == 503
    assert create.call_count == claude_client.MAX_ATTEMPTS
    assert waits == [1.0, 2.0]  # base wait, then doubled


def test_server_error_then_success_returns_answer(
    sdk: Callable[..., MagicMock], waits: list[float], no_jitter: None
) -> None:
    create = sdk(status_error(openai.InternalServerError, 500), completion())

    assert ask().status_code == 200
    assert create.call_count == 2
    assert waits == [1.0]


def test_backoff_doubles_each_attempt_and_is_capped(no_jitter: None) -> None:
    delays = [claude_client.backoff_delay(attempt) for attempt in range(1, 7)]

    assert delays == [1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


def test_backoff_jitter_stays_within_limit() -> None:
    for attempt in (1, 2, 3):
        base = claude_client.BACKOFF_BASE_SECONDS * 2 ** (attempt - 1)
        for _ in range(50):
            delay = claude_client.backoff_delay(attempt)
            assert base <= delay <= base * (1 + claude_client.BACKOFF_JITTER_RATIO)


# ---------- 6. API keys are never exposed in error responses ----------


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (status_error(openai.AuthenticationError, 401, f"Invalid key {FAKE_KEY}"), 502),
        (status_error(openai.PermissionDeniedError, 403, f"Key {FAKE_KEY} forbidden"), 502),
        (status_error(openai.BadRequestError, 400, f"Bad request, key={FAKE_KEY}"), 502),
        (status_error(openai.RateLimitError, 429, f"Slow down {FAKE_KEY}"), 503),
        (status_error(openai.InternalServerError, 500, f"Crash for {FAKE_KEY}"), 503),
        (openai.APIConnectionError(message=f"Failed with {FAKE_KEY}", request=REQUEST), 503),
    ],
    ids=["401", "403", "400", "429", "500", "connection"],
)
@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
def test_api_key_never_in_error_response_or_logs(
    sdk: Callable[..., MagicMock],
    caplog: pytest.LogCaptureFixture,
    usage_log_in_tmp: Path,
    error: openai.OpenAIError,
    code: int,
    path: str,
) -> None:
    """Even when the provider's error text contains the key, it must not reach the caller."""
    sdk(*[error] * claude_client.MAX_ATTEMPTS)

    with caplog.at_level(logging.DEBUG):
        response = client.post(path, json={"text": QUESTION})

    assert response.status_code == code
    assert FAKE_KEY not in response.text
    assert FAKE_KEY not in str(dict(response.headers))
    assert FAKE_KEY not in caplog.text
    assert read_log(usage_log_in_tmp) == []  # failed calls are not logged as usage


def test_api_key_never_in_usage_log(sdk: Callable[..., MagicMock], usage_log_in_tmp: Path) -> None:
    sdk(completion())

    assert ask().status_code == 200
    assert FAKE_KEY not in usage_log_in_tmp.read_text(encoding="utf-8")


# ---------- 7. cost logging records the correct tokens ----------


def test_cost_log_records_api_token_counts(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path, pricing: None
) -> None:
    sdk(completion(input_tokens=1234, output_tokens=56))

    assert ask().status_code == 200

    [record] = read_log(usage_log_in_tmp)
    assert record["input_tokens"] == 1234
    assert record["output_tokens"] == 56
    # $1/M input and $4/M output: (1234 * 1 + 56 * 4) / 1,000,000
    assert record["cost_usd"] == pytest.approx(0.001458)


def test_cost_log_records_each_billed_call(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path
) -> None:
    """Invalid output then a valid retry: both calls are billed, so both are logged."""
    sdk(
        completion("not json", input_tokens=900, output_tokens=10),
        completion(input_tokens=950, output_tokens=40),
    )

    assert ask().status_code == 200

    records = read_log(usage_log_in_tmp)
    assert [(r["input_tokens"], r["output_tokens"]) for r in records] == [(900, 10), (950, 40)]


def test_cost_log_counts_only_the_successful_call_after_retries(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path
) -> None:
    """A 429 returns no usage, so only the call that succeeded is logged."""
    sdk(status_error(openai.RateLimitError, 429), completion(input_tokens=700, output_tokens=30))

    assert ask().status_code == 200

    [record] = read_log(usage_log_in_tmp)
    assert (record["input_tokens"], record["output_tokens"]) == (700, 30)


def test_cost_log_unknown_price_records_tokens_with_null_cost(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path, pricing: None
) -> None:
    sdk(completion(input_tokens=300, output_tokens=12, model="test/unpriced-model"))

    assert ask().status_code == 200

    [record] = read_log(usage_log_in_tmp)
    assert (record["input_tokens"], record["output_tokens"]) == (300, 12)
    assert record["cost_usd"] is None


# ---------- 8. each cost log entry has a request ID and model ----------


def test_cost_log_entry_has_request_id_and_model(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path
) -> None:
    sdk(completion())

    assert ask().status_code == 200

    [record] = read_log(usage_log_in_tmp)
    assert isinstance(record["request_id"], str)
    assert len(record["request_id"]) == REQUEST_ID_LENGTH
    int(record["request_id"], 16)  # a hex ID, not question text
    assert record["model"] == SERVED_MODEL
    assert set(record) == {
        "ts", "request_id", "model", "input_tokens", "output_tokens", "latency_ms", "cost_usd",
    }


def test_cost_log_uses_requested_model_when_api_reports_none(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path
) -> None:
    sdk(completion(model=None))

    assert ask().status_code == 200

    [record] = read_log(usage_log_in_tmp)
    assert record["model"] == MODEL


def test_cost_log_calls_in_one_request_share_its_id(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path
) -> None:
    sdk(completion("not json"), completion())

    assert ask().status_code == 200

    records = read_log(usage_log_in_tmp)
    assert len(records) == 2
    assert records[0]["request_id"] == records[1]["request_id"]


def test_cost_log_requests_get_different_ids(
    sdk: Callable[..., MagicMock], usage_log_in_tmp: Path
) -> None:
    sdk(completion(), completion())

    assert ask().status_code == 200
    assert ask().status_code == 200

    first, second = read_log(usage_log_in_tmp)
    assert first["request_id"] != second["request_id"]
    assert first["model"] == second["model"] == SERVED_MODEL
