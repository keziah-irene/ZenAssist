"""Minimal Claude client for ZenAssist, routed through OpenRouter.

Uses the OpenAI Python SDK against OpenRouter's OpenAI-compatible API.
Configuration comes from environment variables (loaded from .env):
    OPENROUTER_API_KEY   - OpenRouter API key (required)
    OPENROUTER_BASE_URL  - e.g. https://openrouter.ai/api/v1 (required)
    CLAUDE_MODEL         - OpenRouter model ID (required)
    MODEL_TIMEOUT_SECONDS - per-request timeout in seconds (optional, default 30)

Temporary failures (timeout, connection error, 429, 5xx) are retried with
exponential backoff, up to MAX_ATTEMPTS calls in total. Invalid-key (401) and
other client errors are never retried.
"""

from __future__ import annotations

import logging
import math
import os
import random
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    OpenAIError,
)

load_dotenv()

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You answer HR policy questions briefly. If you do not know the company's "
    "specific policy, say so instead of guessing."
)

DEFAULT_MAX_TOKENS = 500
# Without a timeout the OpenAI SDK waits up to 600 s, which would leave callers hanging.
DEFAULT_TIMEOUT_SECONDS = 30.0
TIMEOUT_ENV_VAR = "MODEL_TIMEOUT_SECONDS"

# Retries for temporary provider failures. MAX_ATTEMPTS counts every call, including the first.
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 1.0  # waits about 1 s, then 2 s (doubling each retry)
BACKOFF_MAX_SECONDS = 8.0
BACKOFF_JITTER_RATIO = 0.25  # up to 25% random extra, so clients don't retry in lockstep
# If the provider asks us to wait longer than this, fail now instead of holding the request.
MAX_RETRY_AFTER_SECONDS = 30.0
RETRYABLE_STATUS_CODES = {408, 429}  # plus every 5xx
SERVER_ERROR_MIN = 500
# Free-model 429s: the per-minute limit resets within a minute, so a later reset (or a message
# that names the daily limit) means the daily quota is used up and retrying cannot help.
DAILY_QUOTA_RE = re.compile(r"per[-_ ]day|daily", re.IGNORECASE)
MINUTE_LIMIT_RE = re.compile(r"per[-_ ]min", re.IGNORECASE)
DAILY_RESET_MIN_SECONDS = 120.0

# Anthropic prompt caching through OpenRouter: default 5-minute cache.
CACHE_CONTROL = {"type": "ephemeral"}

REQUIRED_ENV_VARS =("OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "CLAUDE_MODEL")


class ClaudeClientError(Exception):
    """Raised for configuration problems or failed model calls.

    For failed calls it also says what a caller needs to choose the next step:
    status_code (None if there was no HTTP response), retry_after (seconds until the limit
    resets, if known), retryable, daily_quota (free quota used up) and offline (no connection).
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
        retryable: bool = False,
        daily_quota: bool = False,
        offline: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after
        self.retryable = retryable
        self.daily_quota = daily_quota
        self.offline = offline


@dataclass(frozen=True)
class ToolCall:
    """One tool the model asked for. arguments is its JSON text, not checked yet."""

    id: str
    name: str
    arguments: str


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
    model: str = ""  # model that served the call (as reported by the API)
    # Prompt-cache usage from usage.prompt_tokens_details. None means the provider did not
    # report it, so it is unknown whether caching happened. Both are included in input_tokens.
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    tool_calls: tuple[ToolCall, ...] = ()  # only set by send_messages() with tools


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
    # max_retries=0: retries are handled by create_with_retries(), so the SDK must not add its own.
    return OpenAI(
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=config.timeout_seconds,
        max_retries=0,
    )


def is_retryable(error: OpenAIError) -> bool:
    """True for timeouts, connection errors, 408, 429 and 5xx; never for 401 or other 4xx.

    A 429 for a used-up daily quota is not retryable either.
    """
    if is_daily_quota(error):
        return False
    if isinstance(error, APIConnectionError):  # includes APITimeoutError
        return True
    if isinstance(error, APIStatusError):
        return error.status_code in RETRYABLE_STATUS_CODES or error.status_code >= SERVER_ERROR_MIN
    return False


def retry_after_seconds(error: OpenAIError) -> float | None:
    """Seconds the provider asked us to wait (retry-after-ms or Retry-After), if any.

    Retry-After may be a number of seconds or an HTTP date.
    """
    if not isinstance(error, APIStatusError):
        return None
    headers = error.response.headers
    milliseconds = _to_float(headers.get("retry-after-ms"))
    if milliseconds is not None:
        return max(milliseconds / 1000, 0.0)
    value = headers.get("retry-after")
    if not value:
        return None
    seconds = _to_float(value)
    if seconds is not None:
        return max(seconds, 0.0)
    try:
        retry_at = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    return max((retry_at - datetime.now(UTC)).total_seconds(), 0.0)


def rate_limit_reset_seconds(error: OpenAIError) -> float | None:
    """Seconds until X-RateLimit-Reset (milliseconds since 1970), if the provider sent it.

    Free-model 429s have this instead of Retry-After, as a header or in the error metadata.
    """
    if not isinstance(error, APIStatusError):
        return None
    value = error.response.headers.get("x-ratelimit-reset")
    if value is None and isinstance(error.body, dict):
        metadata = error.body.get("metadata")
        headers = metadata.get("headers") if isinstance(metadata, dict) else None
        if isinstance(headers, dict):
            lowered = {str(name).lower(): item for name, item in headers.items()}
            raw = lowered.get("x-ratelimit-reset")
            value = None if raw is None else str(raw)
    reset_ms = _to_float(value)
    return None if reset_ms is None else max(reset_ms / 1000 - time.time(), 0.0)


def is_daily_quota(error: OpenAIError) -> bool:
    """True for a 429 that means the daily free-model quota is used up."""
    if not isinstance(error, APIStatusError) or error.status_code != 429:
        return False
    text = f"{error.message} {error.body}"
    if MINUTE_LIMIT_RE.search(text):
        return False
    reset = rate_limit_reset_seconds(error)
    return bool(DAILY_QUOTA_RE.search(text)) or (
        reset is not None and reset > DAILY_RESET_MIN_SECONDS
    )


def wrap_error(message: str, error: OpenAIError) -> ClaudeClientError:
    """A ClaudeClientError carrying the details of the OpenAI SDK error."""
    retry_after = retry_after_seconds(error)
    return ClaudeClientError(
        message,
        status_code=getattr(error, "status_code", None),
        retry_after=rate_limit_reset_seconds(error) if retry_after is None else retry_after,
        retryable=is_retryable(error),
        daily_quota=is_daily_quota(error),
        offline=isinstance(error, APIConnectionError) and not isinstance(error, APITimeoutError),
    )


def _to_float(value: str | None) -> float | None:
    """Parse a finite number, or return None."""
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def backoff_delay(
    attempt: int, base: float = BACKOFF_BASE_SECONDS, cap: float = BACKOFF_MAX_SECONDS
) -> float:
    """Exponential backoff for the retry after `attempt` failed: ~1 s, ~2 s, ~4 s ... capped."""
    delay = min(cap, base * 2 ** (attempt - 1))
    return delay + random.uniform(0, delay * BACKOFF_JITTER_RATIO)


def _sleep(seconds: float) -> None:
    """Wait between retries (a separate function so tests can skip the real wait)."""
    time.sleep(seconds)


def create_with_retries(client: OpenAI, max_attempts: int = MAX_ATTEMPTS, **request: Any) -> Any:
    """Call chat.completions.create, retrying temporary failures with backoff.

    - Up to max_attempts calls in total.
    - Waits Retry-After when the provider sends it, otherwise exponential backoff.
    - Gives up at once on errors that cannot succeed by retrying (401 invalid key,
      402, 403, 400 ...) or when Retry-After is longer than MAX_RETRY_AFTER_SECONDS.
    - The last error is re-raised unchanged, so callers can still see its type.
    Logs only the attempt number, error type, HTTP status and wait, never provider text.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return client.chat.completions.create(**request)
        except OpenAIError as exc:
            if not is_retryable(exc) or attempt == max_attempts:
                raise
            wait = retry_after_seconds(exc)
            if wait is not None and wait > MAX_RETRY_AFTER_SECONDS:
                raise
            delay = wait if wait is not None else backoff_delay(attempt)
            logger.warning(
                "Model call attempt %d/%d failed; retrying in %.1fs. error=%s status=%s",
                attempt, max_attempts, delay, type(exc).__name__,
                getattr(exc, "status_code", None),
            )
            _sleep(delay)
    raise AssertionError("unreachable")  # the loop always returns or raises


def build_messages(
    question: str, system_prompt: str | None = None, cache_system_prompt: bool = False
) -> list[dict[str, Any]]:
    """Build the chat messages: system prompt (default HR prompt) plus the user's question.

    With cache_system_prompt, the system prompt is sent as a content block marked with
    cache_control (OpenRouter's format for Anthropic prompt caching). Everything up to
    that mark is cached; the user message (question and context) comes after it, so it
    is never part of the cached prefix. Only use this for a system prompt that is
    identical on every call: any change means a new cache entry.
    """
    text = system_prompt or SYSTEM_PROMPT
    system: dict[str, Any] = {"role": "system", "content": text}
    if cache_system_prompt:
        system["content"] = [{"type": "text", "text": text, "cache_control": CACHE_CONTROL}]
    return [system, {"role": "user", "content": question}]


def ask_model(
    question: str,
    temperature: float = 0,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    model: str | None = None,
    system_prompt: str | None = None,
    cache_system_prompt: bool = False,
    max_attempts: int = MAX_ATTEMPTS,
) -> ModelResponse:
    """Send a question to the model and return answer and token counts.

    model overrides CLAUDE_MODEL for this call (pass a value read from the
    environment, e.g. FAST_MODEL). system_prompt replaces the default HR
    system prompt for this call. max_tokens caps the reply; without it
    OpenRouter reserves the model's full output limit against your credits.
    cache_system_prompt marks the system prompt for prompt caching; whether it was
    actually cached is reported in cache_read_tokens / cache_write_tokens.
    max_attempts=1 turns off the built-in retries, for callers that do their own.
    """
    if not question or not question.strip():
        raise ClaudeClientError("Question must not be empty.")

    return send_messages(
        build_messages(question, system_prompt, cache_system_prompt),
        temperature=temperature,
        max_tokens=max_tokens,
        model=model,
        max_attempts=max_attempts,
    )


def send_messages(
    messages: list[dict[str, Any]],
    temperature: float = 0,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    model: str | None = None,
    max_attempts: int = MAX_ATTEMPTS,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str = "auto",
) -> ModelResponse:
    """Send a whole conversation, optionally with tool definitions, and return the reply.

    With tools, the model may ask for some instead of answering: see ModelResponse.tool_calls.
    tool_choice "auto" lets the model decide; "none" makes it answer in text.
    """
    config = load_config(model)
    client = build_client(config)
    tool_options = {"tools": tools, "tool_choice": tool_choice} if tools else {}

    try:
        completion = create_with_retries(
            client,
            max_attempts=max_attempts,
            model=config.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **tool_options,
        )
    except APIError as exc:
        status = getattr(exc, "status_code", None)
        detail = f" (HTTP {status})" if status else ""
        raise wrap_error(f"OpenRouter API error{detail}: {exc.message}", exc) from exc
    except OpenAIError as exc:
        raise wrap_error(f"OpenRouter request failed: {exc}", exc) from exc

    if not completion.choices:
        # OpenRouter reports some provider failures as HTTP 200 with an error and no choices.
        raise ClaudeClientError("OpenRouter returned no choices.", retryable=True)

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
        model=_served_model(completion, config.model),
        cache_read_tokens=_usage_detail(usage, "cached_tokens"),
        cache_write_tokens=_usage_detail(usage, "cache_write_tokens"),
        tool_calls=_tool_calls(choice.message),
    )


def _tool_calls(message: object) -> tuple[ToolCall, ...]:
    """The function calls in a reply, or () if there are none."""
    calls = getattr(message, "tool_calls", None)
    if not isinstance(calls, list):
        return ()
    return tuple(
        ToolCall(call.id, call.function.name, call.function.arguments or "")
        for call in calls
        if getattr(call, "function", None)
    )


def _usage_detail(usage: object, name: str) -> int | None:
    """A token count from usage.prompt_tokens_details, or None if not reported."""
    details = getattr(usage, "prompt_tokens_details", None)
    value = getattr(details, name, None)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _served_model(completion: object, requested: str) -> str:
    """The model ID the API reports for this call, or the requested ID if it sent none."""
    served = getattr(completion, "model", None)
    return served.strip() if isinstance(served, str) and served.strip() else requested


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
