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

import logging
import sys
import uuid
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.json_request import check_message, request_json
from app.rag import PromptTemplateError, escape_delimiters
from app.retrieval import InvalidQueryError
from app.settings import PROJECT_ROOT
from app.structured_output import StructuredOutputError

logger = logging.getLogger(__name__)

PROMPT_PATH = PROJECT_ROOT / "prompts" / "intent_classifier_v1.txt"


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


def classify_intent(message: str) -> IntentResult:
    """Classify one employee message.

    Raises InvalidQueryError for a blank or too long message, PromptTemplateError if the
    prompt cannot be read, and StructuredOutputError if the model call itself fails.
    """
    request_id = uuid.uuid4().hex[:8]
    user_message = f"<question>\n{escape_delimiters(check_message(message))}\n</question>"
    result = request_json(IntentResult, PROMPT_PATH, user_message, request_id)
    if result is None:
        logger.error("No valid intent; returning the fallback. request_id=%s", request_id)
        return FALLBACK_RESULT
    logger.info(
        "Intent classified. request_id=%s intent=%s confidence=%s",
        request_id, result.intent, result.confidence,
    )
    return result


def main() -> None:
    """Classify the message given on the command line and print the JSON result."""
    try:
        result = classify_intent(" ".join(sys.argv[1:]))
    except (InvalidQueryError, PromptTemplateError, StructuredOutputError) as exc:
        sys.exit(f"Error: {exc}")
    print(result.model_dump_json())


if __name__ == "__main__":
    main()
