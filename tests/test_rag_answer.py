"""Tests for app/rag_answer.py. All model calls are mocked; nothing reaches the network."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import claude_client
from app import structured_output as so
from app.models import Answer, Citation
from app.rag import build_prompt
from app.rag_answer import (
    ANSWER_MAX_TOKENS,
    MIN_RETRIEVAL_SCORE,
    answer_with_rag,
    build_citations,
    generate_answer,
)
from app.retrieval import InvalidQueryError, SearchResult, VectorStoreNotFoundError
from claude_client import ClaudeClientError, ModelResponse

QUESTION = "What is the hotel cap in Pune?"
TEXT = "Pune is a non-metro city, so the hotel cap is Rs 4,500 per night."


@pytest.fixture(autouse=True)
def block_real_api_calls() -> Iterator[None]:
    """Fail if any test reaches the real client."""
    with patch.object(claude_client, "build_client", side_effect=AssertionError("real API call")):
        yield


def chunk(
    chunk_id: str, section: str, doc_id: str = "POL-FIN-001", score: float = 0.7
) -> SearchResult:
    """A synthetic retrieved chunk."""
    return SearchResult(
        rank=1, chunk_id=chunk_id, text=f"Text of {section}.", doc_id=doc_id,
        section=section, distance=1 - score, score=score, metadata={},
    )


CHUNKS = [
    chunk("POL-FIN-001#3.2", "3.2"),
    chunk("POL-FIN-001#2.1-1", "2.1"),
    chunk("POL-FIN-001#2.1-2", "2.1"),
    chunk("POL-HR-001#1.1", "1.1", doc_id="POL-HR-001"),
]


def draft(**changes: object) -> str:
    """Model JSON for a good answer, with any fields changed."""
    fields: dict[str, object] = {
        "answer": TEXT, "chunk_ids": ["POL-FIN-001#3.2"], "confidence": "high", "abstained": False,
    }
    return json.dumps(fields | changes)


def generate(*replies: str, chunks: list[SearchResult] | None = None) -> tuple[Answer, MagicMock]:
    """Run generate_answer with scripted model replies."""
    responses = [ModelResponse(reply, 10, 5, finish_reason="stop") for reply in replies]
    with patch.object(so, "ask_model", side_effect=responses) as mock:
        result = generate_answer(QUESTION, CHUNKS if chunks is None else chunks)
    return result, mock


def test_answer_matches_expected_output_format() -> None:
    result, mock = generate(draft())

    assert mock.call_count == 1
    assert result.model_dump() == {
        "answer": f"{TEXT} [POL-FIN-001 3.2]",
        "citations": [{"doc_id": "POL-FIN-001", "section": "3.2"}],
        "confidence": "high",
        "abstained": False,
    }


def test_model_gets_prompt_v2_and_json_format() -> None:
    _, mock = generate(draft())
    assert mock.call_args.kwargs["max_tokens"] == ANSWER_MAX_TOKENS

    assert mock.call_args.args[0] == build_prompt(QUESTION, CHUNKS)
    system = mock.call_args.kwargs["system_prompt"]
    assert '"chunk_ids"' in system
    assert so.NOT_FOUND_ANSWER in system


@pytest.mark.parametrize(
    "text",
    [
        f"{TEXT} [POL-FIN-001 3.2]",
        f"{TEXT[:-1]} [POL-HR-999 9.9].",
        f"{TEXT} [POL-FIN-001#3.2; POL-HR-999 9.9]",
    ],
)
def test_citations_written_by_the_model_are_replaced(text: str) -> None:
    result, _ = generate(draft(answer=text))

    assert result.answer == f"{TEXT} [POL-FIN-001 3.2]"
    assert result.citations == [Citation(doc_id="POL-FIN-001", section="3.2")]


def test_split_section_is_cited_once_and_order_is_kept() -> None:
    ids = ["POL-HR-001#1.1", "POL-FIN-001#2.1-2", "POL-FIN-001#2.1-1"]

    assert build_citations(ids, CHUNKS) == [
        Citation(doc_id="POL-HR-001", section="1.1"),
        Citation(doc_id="POL-FIN-001", section="2.1"),
    ]


BAD_REPLIES = {
    "invented_chunk": draft(chunk_ids=["POL-FIN-001#3.2", "POL-RAW-999#9.9"]),
    "no_chunks_cited": draft(chunk_ids=[]),
    "own_citations_field": draft(citations=[{"doc_id": "POL-RAW-999", "section": "9.9"}]),
    "bad_confidence": draft(confidence="POL-RAW-999"),
    "only_a_citation": draft(answer="[POL-RAW-999 9.9]"),
    "not_json": "POL-RAW-999 says so",
}


@pytest.mark.parametrize("bad", BAD_REPLIES.values(), ids=BAD_REPLIES.keys())
def test_unusable_reply_is_retried_once(bad: str, caplog: pytest.LogCaptureFixture) -> None:
    result, mock = generate(bad, draft())

    assert mock.call_count == 2
    assert "<previous_error>" in mock.call_args_list[1].args[0]
    assert result.citations == [Citation(doc_id="POL-FIN-001", section="3.2")]
    assert "POL-RAW-999" not in caplog.text


@pytest.mark.parametrize("bad", BAD_REPLIES.values(), ids=BAD_REPLIES.keys())
def test_two_unusable_replies_give_the_abstained_fallback(bad: str) -> None:
    result, mock = generate(bad, bad)

    assert mock.call_count == 2
    assert result == so.fallback_answer()


@pytest.mark.parametrize(
    "reply",
    [
        draft(answer=so.NOT_FOUND_ANSWER, chunk_ids=[], confidence="low", abstained=True),
        draft(answer="Not covered.", confidence="high", abstained=True),
        draft(answer=so.NOT_FOUND_ANSWER),
        draft(answer="I could not find this in the current policies"),
        draft(answer=f"{so.NOT_FOUND_ANSWER} [POL-FIN-001 3.2]"),
    ],
)
def test_abstained_reply_has_standard_text_and_no_citations(reply: str) -> None:
    result, mock = generate(reply)

    assert mock.call_count == 1
    assert result == so.fallback_answer()


def test_no_chunks_abstains_without_calling_the_model() -> None:
    result, mock = generate(chunks=[])

    assert mock.call_count == 0
    assert result.abstained


def test_low_scores_abstain_without_calling_the_model(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    low = MIN_RETRIEVAL_SCORE - 0.001

    result, mock = generate(chunks=[chunk("POL-FIN-001#3.2", "3.2", score=low)])

    assert mock.call_count == 0
    assert result.model_dump() == {
        "answer": "I could not find this in the current policies.",
        "citations": [],
        "confidence": "low",
        "abstained": True,
    }
    assert Answer.model_validate(result.model_dump()) == result
    assert f"below {MIN_RETRIEVAL_SCORE:.2f}" in caplog.text
    assert QUESTION not in caplog.text


def test_best_score_at_the_threshold_is_sent_to_the_model() -> None:
    chunks = [
        chunk("POL-FIN-001#2.1", "2.1", score=0.01),
        chunk("POL-FIN-001#3.2", "3.2", score=MIN_RETRIEVAL_SCORE),
    ]

    result, mock = generate(draft(), chunks=chunks)

    assert mock.call_count == 1
    assert not result.abstained


def test_blank_question_is_rejected() -> None:
    with pytest.raises(InvalidQueryError):
        generate_answer("  ", CHUNKS)


def test_model_call_failure_is_raised() -> None:
    with (
        patch.object(so, "ask_model", side_effect=ClaudeClientError("down")),
        pytest.raises(so.StructuredOutputError, match="Model call failed"),
    ):
        generate_answer(QUESTION, CHUNKS)


def test_answer_with_rag_retrieves_then_generates(tmp_path: Path) -> None:
    response = ModelResponse(draft(), 10, 5, finish_reason="stop")
    with (
        patch("app.rag_answer.retrieve_configured", return_value=CHUNKS) as retrieve,
        patch.object(so, "ask_model", return_value=response),
    ):
        result = answer_with_rag(QUESTION, tmp_path)

    retrieve.assert_called_once_with(QUESTION, tmp_path, None)
    assert result.citations == [Citation(doc_id="POL-FIN-001", section="3.2")]


def test_missing_store_is_reported(tmp_path: Path) -> None:
    with pytest.raises(VectorStoreNotFoundError):
        answer_with_rag(QUESTION, tmp_path / "missing")


def test_outcome_is_logged_without_question_or_answer_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="app.rag_answer"):
        generate(draft())
        generate(chunks=[chunk("POL-FIN-001#3.2", "3.2", score=0.4)])

    answered, abstained = [record.getMessage() for record in caplog.records]
    assert "abstained=False confidence=high citations=1 chunks=4 best_score=0.700" in answered
    assert "best retrieval score 0.400 is below 0.55" in abstained
    assert QUESTION not in caplog.text
    assert TEXT not in caplog.text
