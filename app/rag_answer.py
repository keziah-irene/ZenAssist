"""Day 11 RAG pipeline: generate a validated Answer with citations built in code.

    question -> retrieve_configured() -> build_prompt() (prompt v3) -> Claude -> Answer

It abstains (fallback_answer(): standard text, no citations, low confidence) when the best
retrieval score is below MIN_RETRIEVAL_SCORE, or when Claude reports the answer is not there.

Claude never writes the citations. It returns the chunk_ids it used, each ID is checked
against the retrieved chunks, and doc_id / section are copied from those chunks.
Calling, retrying, the fallback answer and usage logging are in app/structured_output.py.
"""

import json
import logging
import re
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ingestion import DEFAULT_VECTOR_DB_DIR, Embedder
from app.models import Answer, Citation, NonBlankStr
from app.rag import build_prompt
from app.retrieval import SearchResult
from app.retriever_switch import retrieve_configured
from app.structured_output import (
    NOT_FOUND_ANSWER,
    StructuredOutputError,
    describe_validation_error,
    fallback_answer,
    parse_json_object,
    request_validated_answer,
    safe_log_id,
    validate_answer,
)

logger = logging.getLogger(__name__)

# Below this best score (1 - cosine distance), abstain without calling Claude. It is the
# highest 0.05 step that rejects none of the answerable test questions; evidence is in
# docs/day11_threshold_selection.md. Scores of answerable and unanswerable questions
# overlap, so unanswerable ones also get through and Claude decides those. Choose it
# again (experiments/day11_threshold_selection.py) if the policies or embedding model change.
MIN_RETRIEVAL_SCORE = 0.55

# More than the client default of 500. Answers are short, but the model sometimes uses 250 or
# more extra output tokens, which can cut off the JSON and cost a second call.
ANSWER_MAX_TOKENS = 1000

# Rule 2 must stay the abstain rule: the shared retry message refers to it by number.
OUTPUT_PROMPT_TEMPLATE = """The user message contains your rules, the policy context and the question. Follow those rules, but return your reply as JSON:

1. Put the reply text in "answer". Do not write citations in it: list the chunk_id of every context entry you used in "chunk_ids", copied exactly. They are turned into citations for you.
2. If the context does not contain the answer, set "abstained" to true, "chunk_ids" to [], "confidence" to "low", and "answer" to exactly: {not_found}
3. Otherwise set "abstained" to false and list at least one chunk_id. Do not list entries you did not use.
4. "confidence" is "high" if the context answers the question directly, "medium" if only partly, "low" if you are unsure.

Return ONLY one JSON object that matches this JSON schema. No Markdown code fences and no text before or after the JSON.

<schema>
{schema}
</schema>"""

# A bracketed source in the answer text, e.g. " [POL-FIN-001 3.2]".
INLINE_CITATION_RE = re.compile(r"\s*\[[^\[\]]*POL-[A-Z]+-[0-9]{3}[^\[\]]*\]")


class AnswerDraft(BaseModel):
    """What Claude returns: the Answer fields, with chunk_ids in place of citations."""

    model_config = ConfigDict(extra="forbid")

    answer: NonBlankStr
    chunk_ids: list[str] = Field(description="chunk_id of every context entry used")
    confidence: Literal["low", "medium", "high"]
    abstained: bool


def build_output_prompt() -> str:
    """System prompt with the JSON format. Identical on every call, so it can be cached."""
    schema = json.dumps(AnswerDraft.model_json_schema(), indent=2)
    return OUTPUT_PROMPT_TEMPLATE.format(not_found=NOT_FOUND_ANSWER, schema=schema)


def build_citations(chunk_ids: Sequence[str], chunks: Sequence[SearchResult]) -> list[Citation]:
    """Citations for the chunks used, with doc_id and section copied from those chunks.

    A section split into several chunks is cited once. Raises StructuredOutputError if an
    ID was not retrieved (the ID itself is model output, so it is not in the message).
    """
    by_id = {chunk.chunk_id: chunk for chunk in chunks}
    citations: list[Citation] = []
    for chunk_id in chunk_ids:
        chunk = by_id.get(chunk_id)
        if chunk is None:
            raise StructuredOutputError("chunk_ids contains an ID that is not in the context")
        citation = Citation(doc_id=chunk.doc_id, section=chunk.section)
        if citation not in citations:
            citations.append(citation)
    return citations


def cite_in_text(text: str, citations: Sequence[Citation]) -> str:
    """Replace any citations the model wrote in the text with the ones built in code."""
    body = INLINE_CITATION_RE.sub("", text).strip()
    if not body:
        raise StructuredOutputError("answer contained only citations")
    return " ".join([body, *(f"[{item.doc_id} {item.section}]" for item in citations)])


def parse_draft(raw: str) -> AnswerDraft:
    """Parse and validate the model's JSON. Error messages leave out the input values."""
    try:
        return AnswerDraft.model_validate(parse_json_object(raw))
    except ValidationError as error:
        problems = describe_validation_error(error)
        raise StructuredOutputError(f"Response failed validation: {problems}") from error


def reports_not_found(draft: AnswerDraft) -> bool:
    """True if Claude abstained, or gave the 'not found' text without setting the flag."""
    not_found = NOT_FOUND_ANSWER.rstrip(".").casefold()
    return draft.abstained or draft.answer.casefold().startswith(not_found)


def answer_from_response(raw: str, chunks: Sequence[SearchResult]) -> Answer:
    """Turn the model's JSON text into a validated Answer with citations from `chunks`."""
    draft = parse_draft(raw)
    if reports_not_found(draft):
        return fallback_answer()  # the standard "not found" Answer, without citations
    citations = build_citations(draft.chunk_ids, chunks)
    return validate_answer(
        {
            "answer": cite_in_text(draft.answer, citations),
            "citations": [citation.model_dump() for citation in citations],
            "confidence": draft.confidence,
            "abstained": False,
        }
    )


def best_score(chunks: Sequence[SearchResult]) -> float:
    """The highest retrieval score (0.0 for no chunks)."""
    return max((chunk.score for chunk in chunks), default=0.0)


def is_relevant(chunks: Sequence[SearchResult]) -> bool:
    """True if the best chunk scores at least MIN_RETRIEVAL_SCORE (False for no chunks)."""
    return best_score(chunks) >= MIN_RETRIEVAL_SCORE


def generate_answer(
    question: str, chunks: Sequence[SearchResult], question_id: str | None = None
) -> Answer:
    """Ask Claude to answer `question` from `chunks` and return a validated Answer.

    An unusable response is retried once, then the abstained fallback is returned.
    If no chunk is relevant enough it abstains without calling the model. Raises InvalidQueryError,
    PromptTemplateError, or StructuredOutputError if the model call itself fails.
    """
    prompt = build_prompt(question, chunks)
    if not is_relevant(chunks):
        logger.info(
            "Abstained before the model call: best retrieval score %.3f is below %.2f. "
            "question_id=%s",
            best_score(chunks),
            MIN_RETRIEVAL_SCORE,
            safe_log_id(question_id),
        )
        return fallback_answer()
    answer = request_validated_answer(
        prompt,
        build_output_prompt(),
        partial(answer_from_response, chunks=chunks),
        question_id,
        max_tokens=ANSWER_MAX_TOKENS,
    )
    logger.info(
        "Answer ready. question_id=%s abstained=%s confidence=%s citations=%d chunks=%d "
        "best_score=%.3f",
        safe_log_id(question_id), answer.abstained, answer.confidence, len(answer.citations),
        len(chunks), best_score(chunks),
    )
    return answer


def answer_with_rag(
    question: str,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    question_id: str | None = None,
) -> Answer:
    """Full pipeline: retrieve chunks with the configured retriever, then generate an Answer."""
    chunks = retrieve_configured(question, store_dir, embedder)
    return generate_answer(question, chunks, question_id)
