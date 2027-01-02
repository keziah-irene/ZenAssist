"""Tests for claude_client. The API is mocked; no network calls are made."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx2
import openai
import pytest
from openai import APIStatusError

import claude_client
from claude_client import ClaudeClientError, ask_model, load_config

ENV = {
    "OPENROUTER_API_KEY": "test-key",
    "OPENROUTER_BASE_URL": "https://example.test/api/v1",
    "CLAUDE_MODEL": "test/model",
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)


def _completion(text: str, prompt_tokens: int, completion_tokens: int) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
    )


def test_load_config_reads_env(env: None) -> None:
    config = load_config()
    assert config.api_key == "test-key"
    assert config.model == "test/model"


@pytest.mark.parametrize("missing", list(ENV))
def test_load_config_missing_var(
    env: None, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    with pytest.raises(ClaudeClientError, match=missing):
        load_config()


def test_ask_model_returns_answer_and_tokens(env: None) -> None:
    fake = MagicMock()
    fake.chat.completions.create.return_value = _completion(" 20 days. ", 42, 7)
    with patch.object(claude_client, "build_client", return_value=fake):
        result = ask_model("Annual leave?", temperature=0.5)

    assert result.answer == "20 days."
    assert result.input_tokens == 42
    assert result.output_tokens == 7
    kwargs = fake.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "test/model"
    assert kwargs["temperature"] == 0.5
    assert kwargs["max_tokens"] == claude_client.DEFAULT_MAX_TOKENS
    assert kwargs["messages"][0] == {"role": "system", "content": claude_client.SYSTEM_PROMPT}
    assert kwargs["messages"][1] == {"role": "user", "content": "Annual leave?"}


def test_model_argument_overrides_env(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAUDE_MODEL")
    fake = MagicMock()
    fake.chat.completions.create.return_value = _completion("ok", 1, 1)
    with patch.object(claude_client, "build_client", return_value=fake):
        ask_model("Q?", model="other/model")
    assert fake.chat.completions.create.call_args.kwargs["model"] == "other/model"


def test_custom_system_prompt_replaces_default(env: None) -> None:
    fake = MagicMock()
    fake.chat.completions.create.return_value = _completion("ok", 1, 1)
    with patch.object(claude_client, "build_client", return_value=fake):
        ask_model("Q?", system_prompt="Custom rules")
    messages = fake.chat.completions.create.call_args.kwargs["messages"]
    assert messages[0] == {"role": "system", "content": "Custom rules"}
    assert messages[1] == {"role": "user", "content": "Q?"}


def test_finish_and_refusal_details_captured(env: None) -> None:
    completion = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="", refusal="I can't help with that."),
                finish_reason="content_filter",
                native_finish_reason="refusal",
            )
        ],
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=0),
    )
    fake = MagicMock()
    fake.chat.completions.create.return_value = completion
    with patch.object(claude_client, "build_client", return_value=fake):
        result = ask_model("Q?")
    assert result.finish_reason == "content_filter"
    assert result.native_finish_reason == "refusal"
    assert result.refusal == "I can't help with that."


def test_missing_finish_details_default_to_none(env: None) -> None:
    fake = MagicMock()
    fake.chat.completions.create.return_value = _completion("ok", 1, 1)
    with patch.object(claude_client, "build_client", return_value=fake):
        result = ask_model("Q?")
    assert (result.finish_reason, result.native_finish_reason, result.refusal) == (None, None, None)


def test_ask_model_wraps_api_error(env: None) -> None:
    request = httpx2.Request("POST", ENV["OPENROUTER_BASE_URL"])
    error = APIStatusError(
        "Unauthorized", response=httpx2.Response(401, request=request), body=None
    )
    fake = MagicMock()
    fake.chat.completions.create.side_effect = error
    with (
        patch.object(claude_client, "build_client", return_value=fake),
        pytest.raises(ClaudeClientError, match="HTTP 401"),
    ):
        ask_model("Annual leave?")


def test_ask_model_rejects_empty_question(env: None) -> None:
    with pytest.raises(ClaudeClientError, match="empty"):
        ask_model("   ")


# ---------- request timeout (MODEL_TIMEOUT_SECONDS) ----------


def test_timeout_defaults_to_30_seconds(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(claude_client.TIMEOUT_ENV_VAR, raising=False)

    assert load_config().timeout_seconds == claude_client.DEFAULT_TIMEOUT_SECONDS == 30.0


def test_timeout_read_from_environment(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(claude_client.TIMEOUT_ENV_VAR, " 12.5 ")

    assert load_config().timeout_seconds == 12.5


@pytest.mark.parametrize("value", ["0", "-5", "abc", "inf", "nan"])
def test_invalid_timeout_rejected(env: None, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(claude_client.TIMEOUT_ENV_VAR, value)

    with pytest.raises(ClaudeClientError, match="MODEL_TIMEOUT_SECONDS must be a positive number"):
        load_config()


def test_build_client_uses_timeout(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(claude_client.TIMEOUT_ENV_VAR, "7")

    assert claude_client.build_client(load_config()).timeout == 7.0


# ---------- retries with exponential backoff ----------

RETRY_REQUEST = httpx2.Request("POST", "https://example.test/api/v1/chat/completions")
PROVIDER_TEXT = "PROVIDER-INTERNAL-DETAIL"


def http_error(
    cls: type[APIStatusError], code: int, headers: dict[str, str] | None = None
) -> APIStatusError:
    response = httpx2.Response(code, request=RETRY_REQUEST, headers=headers or {})
    return cls(PROVIDER_TEXT, response=response, body=None)


def timeout_error() -> openai.APITimeoutError:
    return openai.APITimeoutError(request=RETRY_REQUEST)


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []
    monkeypatch.setattr(claude_client, "_sleep", recorded.append)
    return recorded


def fake_client(*outcomes: object) -> MagicMock:
    fake = MagicMock()
    fake.chat.completions.create.side_effect = list(outcomes)
    return fake


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (timeout_error(), True),
        (openai.APIConnectionError(request=RETRY_REQUEST), True),
        (http_error(openai.RateLimitError, 429), True),
        (http_error(APIStatusError, 408), True),
        (http_error(openai.InternalServerError, 500), True),
        (http_error(openai.InternalServerError, 503), True),
        (http_error(openai.AuthenticationError, 401), False),
        (http_error(APIStatusError, 402), False),
        (http_error(openai.PermissionDeniedError, 403), False),
        (http_error(openai.BadRequestError, 400), False),
        (http_error(openai.NotFoundError, 404), False),
    ],
)
def test_is_retryable(error: openai.OpenAIError, expected: bool) -> None:
    assert claude_client.is_retryable(error) is expected


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({}, None),
        ({"retry-after": "3"}, 3.0),
        ({"retry-after": "2.5"}, 2.5),
        ({"retry-after-ms": "1500"}, 1.5),
        ({"retry-after-ms": "1500", "retry-after": "9"}, 1.5),  # ms is more precise
        ({"retry-after": "-4"}, 0.0),
        ({"retry-after": "soon"}, None),
        ({"retry-after": "inf"}, None),
    ],
)
def test_retry_after_seconds(headers: dict[str, str], expected: float | None) -> None:
    error = http_error(openai.RateLimitError, 429, headers)
    assert claude_client.retry_after_seconds(error) == expected


def test_retry_after_http_date() -> None:
    retry_at = format_datetime(datetime.now(UTC) + timedelta(seconds=10), usegmt=True)
    seconds = claude_client.retry_after_seconds(
        http_error(openai.RateLimitError, 429, {"retry-after": retry_at})
    )
    assert seconds is not None and 8 <= seconds <= 10


def test_retry_after_ignored_for_timeouts() -> None:
    assert claude_client.retry_after_seconds(timeout_error()) is None


@pytest.mark.parametrize(("attempt", "base"), [(1, 1.0), (2, 2.0), (3, 4.0), (4, 8.0), (10, 8.0)])
def test_backoff_doubles_with_jitter_and_cap(attempt: int, base: float) -> None:
    for _ in range(50):
        delay = claude_client.backoff_delay(attempt)
        assert base <= delay <= base * (1 + claude_client.BACKOFF_JITTER_RATIO)


def test_success_needs_no_retry(waits: list[float]) -> None:
    client = fake_client("ok")
    assert claude_client.create_with_retries(client, model="m") == "ok"
    assert client.chat.completions.create.call_count == 1 and waits == []


def test_retries_then_succeeds_with_exponential_backoff(waits: list[float]) -> None:
    client = fake_client(
        http_error(openai.InternalServerError, 502), http_error(openai.RateLimitError, 429), "ok"
    )

    assert claude_client.create_with_retries(client, model="m") == "ok"
    assert client.chat.completions.create.call_count == 3
    assert 1.0 <= waits[0] <= 1.25 and 2.0 <= waits[1] <= 2.5


def test_request_arguments_sent_on_every_attempt(waits: list[float]) -> None:
    client = fake_client(timeout_error(), "ok")

    claude_client.create_with_retries(client, model="m", max_tokens=5)

    for call in client.chat.completions.create.call_args_list:
        assert call.kwargs == {"model": "m", "max_tokens": 5}


def test_stops_after_three_attempts_and_reraises_last_error(waits: list[float]) -> None:
    errors = [timeout_error() for _ in range(5)]
    client = fake_client(*errors)

    with pytest.raises(openai.APITimeoutError) as exc_info:
        claude_client.create_with_retries(client, model="m")

    assert exc_info.value is errors[2]
    assert client.chat.completions.create.call_count == claude_client.MAX_ATTEMPTS == 3
    assert len(waits) == 2


def test_retry_after_header_is_respected(waits: list[float]) -> None:
    client = fake_client(http_error(openai.RateLimitError, 429, {"retry-after": "7"}), "ok")

    claude_client.create_with_retries(client, model="m")

    assert waits == [7.0]


def test_retry_after_too_long_fails_without_waiting(waits: list[float]) -> None:
    too_long = str(int(claude_client.MAX_RETRY_AFTER_SECONDS) + 1)
    client = fake_client(http_error(openai.RateLimitError, 429, {"retry-after": too_long}), "ok")

    with pytest.raises(openai.RateLimitError):
        claude_client.create_with_retries(client, model="m")

    assert client.chat.completions.create.call_count == 1 and waits == []


@pytest.mark.parametrize(
    "error",
    [
        http_error(openai.AuthenticationError, 401),
        http_error(APIStatusError, 402),
        http_error(openai.PermissionDeniedError, 403),
        http_error(openai.BadRequestError, 400),
    ],
)
def test_client_errors_are_never_retried(waits: list[float], error: APIStatusError) -> None:
    client = fake_client(error, "ok")

    with pytest.raises(type(error)):
        claude_client.create_with_retries(client, model="m")

    assert client.chat.completions.create.call_count == 1 and waits == []


def rate_limit(text: str, reset_in: float | None = None, in_body: bool = False) -> APIStatusError:
    """A free-model 429, with X-RateLimit-Reset as a header or in the error metadata."""
    reset = {} if reset_in is None else {"X-RateLimit-Reset": str((time.time() + reset_in) * 1000)}
    response = httpx2.Response(429, request=RETRY_REQUEST, headers={} if in_body else reset)
    body = {"message": text, "metadata": {"headers": reset if in_body else {}}}
    return openai.RateLimitError(text, response=response, body=body)


@pytest.mark.parametrize(
    ("error", "daily"),
    [
        (rate_limit("Rate limit exceeded: free-models-per-day"), True),
        (rate_limit("Rate limit exceeded", reset_in=7200), True),
        (rate_limit("Rate limit exceeded", reset_in=7200, in_body=True), True),
        (rate_limit("Rate limit exceeded", reset_in=40), False),
        (rate_limit("Rate limit exceeded: free-models-per-min"), False),
        (rate_limit("Provider returned error"), False),
        (http_error(APIStatusError, 402), False),
        (timeout_error(), False),
    ],
)
def test_daily_quota_is_recognised(error: openai.OpenAIError, daily: bool) -> None:
    assert claude_client.is_daily_quota(error) is daily


def test_daily_quota_is_not_retried(waits: list[float]) -> None:
    client = fake_client(rate_limit("free-models-per-day"), "ok")
    with pytest.raises(openai.RateLimitError):
        claude_client.create_with_retries(client, model="m")
    assert client.chat.completions.create.call_count == 1 and waits == []


def test_wrapped_error_has_the_details(monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now)  # so the wait is the same on every run
    limited = claude_client.wrap_error("x", rate_limit("Rate limit exceeded", reset_in=40))
    assert limited.status_code == 429 and limited.retryable and not limited.daily_quota
    assert limited.retry_after == pytest.approx(40, abs=0.001)

    header = claude_client.wrap_error(
        "x", http_error(openai.RateLimitError, 429, {"retry-after": "7"})
    )
    assert header.retry_after == 7.0

    offline = claude_client.wrap_error("x", openai.APIConnectionError(request=RETRY_REQUEST))
    timeout = claude_client.wrap_error("x", timeout_error())
    assert offline.offline and offline.status_code is None
    assert timeout.retryable and not timeout.offline


def test_ask_model_can_turn_off_retries(
    env: None, waits: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = fake_client(timeout_error(), "ok")
    monkeypatch.setattr(claude_client, "build_client", lambda config: fake)
    with pytest.raises(ClaudeClientError):
        ask_model("Q?", max_attempts=1)
    assert fake.chat.completions.create.call_count == 1 and waits == []


def test_retry_log_has_no_provider_text(
    waits: list[float], caplog: pytest.LogCaptureFixture
) -> None:
    client = fake_client(http_error(openai.InternalServerError, 500), "ok")

    with caplog.at_level(logging.WARNING, logger="claude_client"):
        claude_client.create_with_retries(client, model="m")

    [record] = caplog.records
    assert "attempt 1/3" in record.getMessage()
    assert "error=InternalServerError status=500" in record.getMessage()
    assert PROVIDER_TEXT not in caplog.text


def test_sdk_retries_disabled(env: None) -> None:
    """The SDK must not add its own retries on top of create_with_retries."""
    assert claude_client.build_client(load_config()).max_retries == 0


def test_ask_model_retries_then_wraps_error_keeping_cause(
    env: None, waits: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    errors = [timeout_error() for _ in range(3)]
    fake = fake_client(*errors)
    monkeypatch.setattr(claude_client, "build_client", lambda config: fake)

    with pytest.raises(ClaudeClientError) as exc_info:
        ask_model("Q?")

    assert exc_info.value.__cause__ is errors[2]  # main.py reads this to choose 503
    assert fake.chat.completions.create.call_count == 3


@pytest.mark.parametrize(
    ("served", "expected"),
    [("anthropic/served-model", "anthropic/served-model"), (None, "test/model"), ("  ", "test/model")],
)
def test_response_model_is_served_model_or_requested(
    env: None, monkeypatch: pytest.MonkeyPatch, served: str | None, expected: str
) -> None:
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="ok", refusal=None))],
        usage=SimpleNamespace(prompt_tokens=12, completion_tokens=4),
        model=served,
    )
    fake = fake_client(completion)
    monkeypatch.setattr(claude_client, "build_client", lambda config: fake)

    result = ask_model("Q?")

    assert result.model == expected
    assert (result.input_tokens, result.output_tokens) == (12, 4)


# ---------- prompt caching ----------


def test_messages_without_caching_are_plain_strings() -> None:
    messages = claude_client.build_messages("Q?", "Rules")

    assert messages == [{"role": "system", "content": "Rules"}, {"role": "user", "content": "Q?"}]


def test_cached_system_prompt_uses_cache_control_block() -> None:
    system, user = claude_client.build_messages("Q?", "Rules", cache_system_prompt=True)

    assert system == {
        "role": "system",
        "content": [{"type": "text", "text": "Rules", "cache_control": {"type": "ephemeral"}}],
    }
    assert user == {"role": "user", "content": "Q?"}  # dynamic part stays separate, uncached


def test_ask_model_sends_cache_control_only_when_asked(
    env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    completion = _completion("ok", 10, 2)
    fake = fake_client(completion, completion)
    monkeypatch.setattr(claude_client, "build_client", lambda config: fake)

    ask_model("Q?", system_prompt="Rules")
    ask_model("Q?", system_prompt="Rules", cache_system_prompt=True)

    first, second = (c.kwargs["messages"][0]["content"] for c in fake.chat.completions.create.call_args_list)
    assert first == "Rules"
    assert second[0]["cache_control"] == {"type": "ephemeral"} and second[0]["text"] == "Rules"


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        (SimpleNamespace(cached_tokens=0, cache_write_tokens=901), (0, 901)),  # cache write
        (SimpleNamespace(cached_tokens=901, cache_write_tokens=0), (901, 0)),  # cache hit
        (SimpleNamespace(cached_tokens=0), (0, None)),  # write count not reported
        (None, (None, None)),  # provider reported nothing: unknown, not "no cache"
    ],
)
def test_cache_usage_read_from_response(
    env: None,
    monkeypatch: pytest.MonkeyPatch,
    details: SimpleNamespace | None,
    expected: tuple[int | None, int | None],
) -> None:
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="ok", refusal=None))],
        usage=SimpleNamespace(prompt_tokens=934, completion_tokens=41, prompt_tokens_details=details),
    )
    monkeypatch.setattr(claude_client, "build_client", lambda config: fake_client(completion))

    result = ask_model("Q?", cache_system_prompt=True)

    assert (result.cache_read_tokens, result.cache_write_tokens) == expected
    assert result.input_tokens == 934  # cached tokens are part of the prompt total
