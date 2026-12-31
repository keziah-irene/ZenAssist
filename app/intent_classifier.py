"""Intent classifier: sorts an employee message into one of five intents.

    message -> Claude (prompts/intent_classifier_v1.txt) -> JSON -> IntentResult

Only a validated IntentResult is returned. An unusable reply is retried once; if that also
fails, the result is `clarify` with low confidence, so an unclear message never starts an action.

Each message is classified on its own, without the earlier conversation. A reply such as
"yes, create it" is therefore `clarify`: handle a pending confirmation before classifying.

Logs hold the intent and confidence, never the message or the model's text.

Try it (one model call):
    .venv312\\Scripts\\python -m app.intent_classifier "Who owns the travel policy?"
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.cost_logger import log_model_call
from app.models import MAX_QUESTION_LENGTH
from app.rag import PromptTemplateError, escape_delimiters
from app.retrieval import InvalidQueryError
from app.settings import PROJECT_ROOT
from app.structured_output import (
    StructuredOutputError,
    check_response,
    describe_validation_error,
    parse_json_object,
)
from claude_client import ClaudeClientError, ask_model

logger = logging.getLogger(__name__)

PROMPT_PATH = PROJECT_ROOT / "prompts" / "intent_classifier_v1.txt"
SCHEMA_PLACEHOLDER = "{schema}"
MAX_ATTEMPTS = 2  # first try + exactly one retry
MAX_TOKENS = 200  # the JSON needs about 30
RETRY_INSTRUCTION = (
    "Your previous response was rejected: {error}\n"
    "Return ONLY one valid JSON object that matches the schema in the system prompt."
)


class Intent(StrEnum):
    """What the employee wants. These are the only values the classifier can return."""

    POLICY_QA = "policy_qa"
    OWNER_LOOKUP = "owner_lookup"
    TICKET = "ticket"
    OUT_OF_SCOPE = "out_of_scope"
    CLARIFY = "clarify"


class IntentResult(BaseModel):
    """The classifier's structured output. Unknown fields and intents are rejected."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    intent: Intent
    confidence: Literal["low", "medium", "high"]


FALLBACK_RESULT = IntentResult(intent=Intent.CLARIFY, confidence="low")


def build_system_prompt(path: Path = PROMPT_PATH) -> str:
    """The classifier's rules with the IntentResult JSON schema filled in."""
    try:
        template = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise PromptTemplateError(
            f"Could not read prompt file {path} ({type(exc).__name__})"
        ) from exc
    if SCHEMA_PLACEHOLDER not in template:
        raise PromptTemplateError(f"Prompt file {path} has no {SCHEMA_PLACEHOLDER} placeholder")
    schema = json.dumps(IntentResult.model_json_schema(), indent=2)
    return template.replace(SCHEMA_PLACEHOLDER, schema)


def build_user_message(message: str) -> str:
    """The message as delimited data. Raises InvalidQueryError if it is blank or too long."""
    cleaned = message.strip()
    if not cleaned or len(cleaned) > MAX_QUESTION_LENGTH:
        raise InvalidQueryError(f"The message must be 1 to {MAX_QUESTION_LENGTH} characters.")
    return f"<question>\n{escape_delimiters(cleaned)}\n</question>"


def parse_intent(raw: str) -> IntentResult:
    """Turn the model's JSON text into an IntentResult, or raise StructuredOutputError."""
    try:
        return IntentResult.model_validate(parse_json_object(raw))
    except ValidationError as exc:
        problems = describe_validation_error(exc)
        raise StructuredOutputError(f"Response failed validation: {problems}") from exc


def _call_model(user_message: str, system_prompt: str, request_id: str) -> str:
    """One model call: log its usage and return its text if usable."""
    started = time.perf_counter()
    response = ask_model(user_message, max_tokens=MAX_TOKENS, system_prompt=system_prompt)
    log_model_call(
        request_id=request_id,
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
    return check_response(response)


def classify_intent(message: str) -> IntentResult:
    """Classify one employee message.

    Raises InvalidQueryError for a blank or too long message, PromptTemplateError if the
    prompt cannot be read, and StructuredOutputError if the model call itself fails.
    """
    user_message = build_user_message(message)
    system_prompt = build_system_prompt()
    request_id = uuid.uuid4().hex[:8]
    prompt = user_message

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = parse_intent(_call_model(prompt, system_prompt, request_id))
        except ClaudeClientError as exc:
            raise StructuredOutputError(f"Model call failed: {exc}") from exc
        except StructuredOutputError as exc:
            # The type only: a reason can name an unknown field, which is model output.
            logger.warning(
                "Intent attempt %d of %d failed. request_id=%s failure=%s",
                attempt, MAX_ATTEMPTS, request_id, type(exc).__name__,
            )
            prompt = f"{user_message}\n\n{RETRY_INSTRUCTION.format(error=exc)}"
            continue
        logger.info(
            "Intent classified. request_id=%s intent=%s confidence=%s",
            request_id, result.intent, result.confidence,
        )
        return result

    logger.error("No valid intent; returning the fallback. request_id=%s", request_id)
    return FALLBACK_RESULT


def main() -> None:
    """Classify the message given on the command line and print the JSON result."""
    try:
        result = classify_intent(" ".join(sys.argv[1:]))
    except (InvalidQueryError, PromptTemplateError, StructuredOutputError) as exc:
        sys.exit(f"Error: {exc}")
    print(result.model_dump_json())


if __name__ == "__main__":
    main()
