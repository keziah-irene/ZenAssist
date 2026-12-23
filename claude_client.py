"""Minimal Claude client for ZenAssist, routed through OpenRouter.

Uses the OpenAI Python SDK against OpenRouter's OpenAI-compatible API.
Configuration comes from environment variables (loaded from .env):
    OPENROUTER_API_KEY   - OpenRouter API key (required)
    OPENROUTER_BASE_URL  - e.g. https://openrouter.ai/api/v1 (required)
    CLAUDE_MODEL         - OpenRouter model ID (required)
    MODEL_TIMEOUT_SECONDS - per-request timeout in seconds (optional, default 30)
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from openai import APIError, OpenAI, OpenAIError

load_dotenv()

SYSTEM_PROMPT = (
    "You answer HR policy questions briefly. If you do not know the company's "
    "specific policy, say so instead of guessing."
)

DEFAULT_MAX_TOKENS = 500
# Without a timeout the OpenAI SDK waits up to 600 s, which would leave callers hanging.
DEFAULT_TIMEOUT_SECONDS = 30.0
TIMEOUT_ENV_VAR = "MODEL_TIMEOUT_SECONDS"

REQUIRED_ENV_VARS =("OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "CLAUDE_MODEL")


class ClaudeClientError(Exception):
    """Raised for configuration problems or failed model calls."""


@dataclass(frozen=True)
class ModelResponse:
    """The model's answer plus token usage and why the response ended.

    finish_reason is OpenRouter's normalised value (e.g. "stop", "length",
    "content_filter", "error"); native_finish_reason is the provider's own value
    (e.g. "end_turn", "max_tokens", "refusal"); refusal is the provider's refusal
    message, if any. All three are None when not reported.
    """

    answer: str
    input_tokens: int
    output_tokens: int
    finish_reason: str | None = None
    native_finish_reason: str | None = None
    refusal: str | None = None


@dataclass(frozen=True)
class ClientConfig:
    """Settings read from the environment."""

    api_key: str
    base_url: str
    model: str
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


def load_config(model: str | None = None) -> ClientConfig:
    """Read required settings from the environment, failing clearly if any are missing.

    If model is given it overrides CLAUDE_MODEL, which is then not required.
    """
    model = (model or "").strip() or None
    names = [n for n in REQUIRED_ENV_VARS if not (model and n == "CLAUDE_MODEL")]
    values = {name: os.getenv(name, "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ClaudeClientError(
            f"Missing environment variable(s): {', '.join(missing)}. "
            "Set them in your .env file."
        )
    return ClientConfig(
        api_key=values["OPENROUTER_API_KEY"],
        base_url=values["OPENROUTER_BASE_URL"],
        model=model or values["CLAUDE_MODEL"],
        timeout_seconds=load_timeout(),
    )


def load_timeout() -> float:
    """Read MODEL_TIMEOUT_SECONDS (a positive number), or use the default when unset."""
    raw = os.getenv(TIMEOUT_ENV_VAR, "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        timeout = float(raw)
    except ValueError:
        timeout = 0.0
    if not 0 < timeout < float("inf"):
        raise ClaudeClientError(f"{TIMEOUT_ENV_VAR} must be a positive number of seconds.")
    return timeout


def build_client(config: ClientConfig) -> OpenAI:
    """Create an OpenAI SDK client pointed at OpenRouter."""
    return OpenAI(api_key=config.api_key, base_url=config.base_url, timeout=config.timeout_seconds)


def build_messages(question: str, system_prompt: str | None = None) -> list[dict[str, str]]:
    """Build the chat messages: system prompt (default HR prompt) plus the user's question."""
    return [
        {"role": "system", "content": system_prompt or SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]


def ask_model(
    question: str,
    temperature: float = 0,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    model: str | None = None,
    system_prompt: str | None = None,
) -> ModelResponse:
    """Send a question to the model and return answer and token counts.

    model overrides CLAUDE_MODEL for this call (pass a value read from the
    environment, e.g. FAST_MODEL). system_prompt replaces the default HR
    system prompt for this call. max_tokens caps the reply; without it
    OpenRouter reserves the model's full output limit against your credits.
    """
    if not question or not question.strip():
        raise ClaudeClientError("Question must not be empty.")

    config = load_config(model)
    client = build_client(config)

    try:
        completion = client.chat.completions.create(
            model=config.model,
            messages=build_messages(question, system_prompt),  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except APIError as exc:
        status = getattr(exc, "status_code", None)
        detail = f" (HTTP {status})" if status else ""
        raise ClaudeClientError(f"OpenRouter API error{detail}: {exc.message}") from exc
    except OpenAIError as exc:
        raise ClaudeClientError(f"OpenRouter request failed: {exc}") from exc

    if not completion.choices:
        raise ClaudeClientError("OpenRouter returned no choices.")

    choice = completion.choices[0]
    answer = choice.message.content or ""
    usage = completion.usage
    return ModelResponse(
        answer=answer.strip(),
        input_tokens=usage.prompt_tokens if usage else 0,
        output_tokens=usage.completion_tokens if usage else 0,
        finish_reason=_optional_str(getattr(choice, "finish_reason", None)),
        native_finish_reason=_optional_str(getattr(choice, "native_finish_reason", None)),
        refusal=_optional_str(getattr(choice.message, "refusal", None)),
    )


def _optional_str(value: object) -> str | None:
    """Return value as a non-empty string, or None."""
    return str(value) if value else None


if __name__ == "__main__":
    try:
        result = ask_model("At ZenCorp, how many unused annual leave days can I carry forward, and when do they expire?")
    except ClaudeClientError as error:
        raise SystemExit(f"Error: {error}") from error
    print(f"Answer: {result.answer}")
    print(f"Input tokens: {result.input_tokens}")
    print(f"Output tokens: {result.output_tokens}")
