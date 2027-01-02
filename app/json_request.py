"""Ask Claude for a small JSON object and validate it with a Pydantic model.

Used by the routing workflow and the conversation summary. An unusable reply is retried once, telling
Claude what was wrong. Raw model output is never returned or logged.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.cost_logger import log_model_call
from app.models import MAX_QUESTION_LENGTH
from app.rag import PromptTemplateError
from app.retrieval import InvalidQueryError
from app.structured_output import (
    StructuredOutputError,
    check_response,
    describe_validation_error,
    parse_json_object,
)
from claude_client import ClaudeClientError, ask_model

logger = logging.getLogger(__name__)

SCHEMA_PLACEHOLDER = "{schema}"
MAX_ATTEMPTS = 2  # first try + exactly one retry
MAX_TOKENS = 300
RETRY_INSTRUCTION = (
    "Your previous response was rejected: {error}\n"
    "Return ONLY one valid JSON object that matches the schema in the system prompt."
)

ModelT = TypeVar("ModelT", bound=BaseModel)


def check_message(message: str) -> str:
    """The message without outer spaces. Raises InvalidQueryError if blank or too long."""
    cleaned = message.strip()
    if not cleaned or len(cleaned) > MAX_QUESTION_LENGTH:
        raise InvalidQueryError(f"The message must be 1 to {MAX_QUESTION_LENGTH} characters.")
    return cleaned


def build_system_prompt(path: Path, output_model: type[BaseModel]) -> str:
    """The rules in the prompt file, with the JSON schema of `output_model` filled in."""
    try:
        template = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise PromptTemplateError(
            f"Could not read prompt file {path} ({type(exc).__name__})"
        ) from exc
    if SCHEMA_PLACEHOLDER not in template:
        raise PromptTemplateError(f"Prompt file {path} has no {SCHEMA_PLACEHOLDER} placeholder")
    schema = json.dumps(output_model.model_json_schema(), indent=2)
    return template.replace(SCHEMA_PLACEHOLDER, schema)


def _parse(raw: str, output_model: type[ModelT]) -> ModelT:
    """Turn the model's JSON text into `output_model`, or raise StructuredOutputError."""
    try:
        return output_model.model_validate(parse_json_object(raw))
    except ValidationError as exc:
        problems = describe_validation_error(exc)
        raise StructuredOutputError(f"Response failed validation: {problems}") from exc


def _call_model(user_message: str, system_prompt: str, request_id: str, max_tokens: int) -> str:
    """One model call: log its usage and return its text if usable."""
    started = time.perf_counter()
    response = ask_model(user_message, max_tokens=max_tokens, system_prompt=system_prompt)
    log_model_call(
        request_id=request_id,
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
    return check_response(response)


def request_json(
    output_model: type[ModelT],
    prompt_path: Path,
    user_message: str,
    request_id: str,
    max_tokens: int = MAX_TOKENS,
) -> ModelT | None:
    """Return a validated `output_model`, or None if both replies were unusable.

    Raises PromptTemplateError if the prompt cannot be read, and StructuredOutputError if the
    model call itself fails.
    """
    system_prompt = build_system_prompt(prompt_path, output_model)
    prompt = user_message
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return _parse(_call_model(prompt, system_prompt, request_id, max_tokens), output_model)
        except ClaudeClientError as exc:
            raise StructuredOutputError(f"Model call failed: {exc}") from exc
        except StructuredOutputError as exc:
            # The type only: a reason can name an unknown field, which is model output.
            logger.warning(
                "%s attempt %d of %d failed. request_id=%s failure=%s",
                output_model.__name__, attempt, MAX_ATTEMPTS, request_id, type(exc).__name__,
            )
            prompt = f"{user_message}\n\n{RETRY_INSTRUCTION.format(error=exc)}"
    return None
