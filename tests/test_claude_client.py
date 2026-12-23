"""Tests for claude_client. The API is mocked; no network calls are made."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx2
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
