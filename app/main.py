"""ZenAssist FastAPI application."""

import json
import logging
import re
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import StreamingResponse
from openai import APIConnectionError, APIStatusError, OpenAIError

from app.ingestion import IngestionError
from app.models import Answer, Question
from app.rag import PromptTemplateError
from app.rag_answer import answer_with_rag
from app.reranking import RerankingError
from app.settings import get_retrieval_settings
from app.structured_output import StructuredOutputError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Read the retriever setting at startup, so a wrong value stops the app at once."""
    logger.info("retriever=%s", get_retrieval_settings().retriever.value)
    yield


app = FastAPI(title="ZenAssist", lifespan=lifespan)

# Messages shown to the caller. They never include provider text, keys or model output.
UNAVAILABLE_MESSAGE = "The answer service is busy or took too long to respond. Please try again shortly."
PROVIDER_ERROR_MESSAGE = "The answer service could not complete this request. Please contact the helpdesk if it continues."
SEARCH_UNAVAILABLE_MESSAGE = "The policy search is unavailable. Please contact the helpdesk if it continues."

# Provider failures that are temporary: worth trying again later (HTTP 503).
TEMPORARY_STATUS_CODES = {408, 429}
SERVER_ERROR_MIN = 500

# Streaming: the answer text is sent a few words at a time as Server-Sent Events.
STREAM_MEDIA_TYPE = "text/event-stream"
STREAM_WORDS_PER_CHUNK = 3
STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
WORD_WITH_SPACE = re.compile(r"\s*\S+\s*")


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the service is running."""
    return {"status": "ok"}


@app.post("/ask", response_model=Answer)
def ask(question: Question) -> Answer:
    """Answer an employee question from the policy documents, with citations.

    Defined with `def` (not `async def`) so FastAPI runs the blocking model call
    in a worker thread instead of blocking the event loop.

    Returns 503 for temporary provider problems (timeout, connection, rate limit,
    provider server error) or if the policies cannot be searched, and 502 for other
    provider or configuration failures.
    """
    return answer_question(question)


@app.post("/ask/stream")
def ask_stream(question: Question) -> StreamingResponse:
    """Stream a validated answer as Server-Sent Events (text/event-stream).

    The full Answer is obtained and validated first, exactly as in POST /ask, so
    errors still return a normal 422 / 502 / 503 before any streaming starts, and
    no unvalidated model text is ever sent. Then the stream contains:
        event: chunk   data: {"text": "..."}   (repeated; the answer text, in order)
        event: answer  data: {the complete Answer: answer, citations, confidence, abstained}
    The final "answer" event marks the end of the stream.
    """
    answer = answer_question(question)
    return StreamingResponse(
        answer_events(answer), media_type=STREAM_MEDIA_TYPE, headers=STREAM_HEADERS
    )


def answer_question(question: Question) -> Answer:
    """Get a validated Answer for the question, or raise a safe 502/503 HTTPException."""
    request_id = uuid.uuid4().hex[:8]
    try:
        return answer_with_rag(question.text, question_id=request_id)
    except StructuredOutputError as exc:
        raise provider_failure(exc, request_id) from None
    except (IngestionError, PromptTemplateError, RerankingError) as exc:
        # Vector store, embedding or re-ranking model, or prompt file problem. Log the type
        # only: the message contains server paths.
        logger.error(
            "policy search failed request_id=%s error=%s", request_id, type(exc).__name__
        )
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, SEARCH_UNAVAILABLE_MESSAGE
        ) from None


def split_into_chunks(text: str, words_per_chunk: int = STREAM_WORDS_PER_CHUNK) -> list[str]:
    """Split text into chunks of a few words. Joining the chunks gives back the exact text."""
    words = WORD_WITH_SPACE.findall(text)
    return [
        "".join(words[start : start + words_per_chunk])
        for start in range(0, len(words), words_per_chunk)
    ]


def sse_event(event: str, data: dict[str, object]) -> str:
    """Format one Server-Sent Event. json.dumps keeps the data on a single line."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def answer_events(answer: Answer) -> Iterator[str]:
    """Yield the answer text in chunks, then the complete validated Answer."""
    for chunk in split_into_chunks(answer.answer):
        yield sse_event("chunk", {"text": chunk})
    yield sse_event("answer", answer.model_dump(mode="json"))


def provider_failure(exc: StructuredOutputError, request_id: str) -> HTTPException:
    """Log a failed model call safely and turn it into a 502 or 503 response."""
    cause = find_sdk_error(exc)
    temporary = is_temporary(cause)
    # Log only the error type and HTTP status: provider messages are not logged.
    logger.error(
        "ask failed request_id=%s error=%s provider_status=%s temporary=%s",
        request_id,
        type(cause).__name__ if cause else type(exc).__name__,
        getattr(cause, "status_code", None),
        temporary,
    )
    if temporary:
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE_MESSAGE)
    return HTTPException(status.HTTP_502_BAD_GATEWAY, PROVIDER_ERROR_MESSAGE)


def find_sdk_error(exc: BaseException) -> OpenAIError | None:
    """Return the original OpenAI SDK error from the exception chain, if there is one.

    structured_output and claude_client re-raise with `raise ... from exc`, so the
    SDK error (timeout, 401, 429, ...) is kept in __cause__.
    """
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        if isinstance(current, OpenAIError):
            return current
        seen.add(id(current))
        current = current.__cause__
    return None


def is_temporary(error: OpenAIError | None) -> bool:
    """True for timeouts, connection failures, rate limits and provider server errors."""
    if isinstance(error, APIConnectionError):  # includes APITimeoutError
        return True
    if isinstance(error, APIStatusError):
        return error.status_code in TEMPORARY_STATUS_CODES or error.status_code >= SERVER_ERROR_MIN
    return False
