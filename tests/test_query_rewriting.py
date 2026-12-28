"""Tests for app/query_rewriting.py and its use in the three retrievers (offline)."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from app import hybrid_retrieval, rag, reranking
from app.models import MAX_QUESTION_LENGTH
from app.query_rewriting import ABBREVIATIONS, SYNONYM_GROUPS, rewrite_query
from app.retrieval import InvalidQueryError, SearchResult

REWRITTEN_CAB = "taxi OR cab OR ground transportation airport"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("cab to airport", REWRITTEN_CAB),
        ("CABS to airport?", REWRITTEN_CAB),
        ("cab or taxi to airport", REWRITTEN_CAB),
        ("Is MFA needed?", "Is multi-factor authentication needed?"),
        ("PTO limit", "annual leave OR paid time off OR vacation OR holiday limit"),
        ("doctor\u2019s note", "medical certificate OR doctor's note OR sick note"),
        (
            "Vendor quote above Rs 1,00,000",
            "vendor OR supplier quotation OR quote above Rs 1,00,000",
        ),
    ],
)
def test_rewrites(question: str, expected: str) -> None:
    assert rewrite_query(question) == expected


@pytest.mark.parametrize(
    "question", ["What are core hours?", "Is the cabin approved?", "What does POL-HR-001 say?"]
)
def test_question_without_a_known_term_is_unchanged(question: str) -> None:
    assert rewrite_query(question) == question


def test_too_long_rewrite_falls_back_to_the_question() -> None:
    question = "cab " + "x" * (MAX_QUESTION_LENGTH - 4)

    assert rewrite_query(question) == question


def test_rules_are_consistent() -> None:
    terms = [term.lower() for group in SYNONYM_GROUPS for term in group]

    assert len(terms) == len(set(terms))  # a term in two groups would be ambiguous
    assert all(key == key.lower() for key in ABBREVIATIONS)


class FakeEmbedder:
    model_name = "fake"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        return [[1.0] for _ in texts]


class FakeReranker:
    def __init__(self) -> None:
        self.question = ""

    def score(self, question: str, texts: Sequence[str]) -> Sequence[float]:
        self.question = question
        return [0.0 for _ in texts]


@pytest.fixture
def searched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace vector search and record the queries it gets."""
    queries: list[str] = []

    def fake_search(question: str, **_: Any) -> list[SearchResult]:
        queries.append(question)
        return [
            SearchResult(rank=1, chunk_id="a", text="Taxi rides.", doc_id="D", section="1.1",
                         distance=0.4, score=0.6, metadata={})
        ]

    monkeypatch.setattr(rag, "search", fake_search)
    monkeypatch.setattr(hybrid_retrieval, "search", fake_search)
    return queries


@pytest.mark.parametrize("retrieve", [rag.retrieve_chunks, hybrid_retrieval.retrieve_chunks_hybrid])
def test_retrievers_rewrite_only_when_asked(
    retrieve: Callable[..., Any], searched: list[str]
) -> None:
    retrieve("cab to airport", embedder=FakeEmbedder())
    retrieve("cab to airport", embedder=FakeEmbedder(), rewrite=True)

    assert searched == ["cab to airport", REWRITTEN_CAB]


def test_bm25_uses_the_rewritten_query(searched: list[str]) -> None:
    def bm25_rank(rewrite: bool) -> int | None:
        return hybrid_retrieval.retrieve_chunks_hybrid(
            "cab to airport", embedder=FakeEmbedder(), rewrite=rewrite
        )[0].bm25_rank

    assert bm25_rank(rewrite=False) is None
    assert bm25_rank(rewrite=True) == 1


def test_reranker_reads_the_original_question(searched: list[str]) -> None:
    model = FakeReranker()

    reranking.retrieve_chunks_reranked(
        "cab to airport", embedder=FakeEmbedder(), reranker=model, rewrite=True
    )

    assert searched == [REWRITTEN_CAB]
    assert model.question == "cab to airport"


@pytest.mark.parametrize("retrieve", [rag.retrieve_chunks, hybrid_retrieval.retrieve_chunks_hybrid])
def test_blank_question_is_rejected(retrieve: Callable[..., Any], tmp_path: Path) -> None:
    with pytest.raises(InvalidQueryError):
        retrieve("  ", tmp_path, FakeEmbedder(), rewrite=True)
