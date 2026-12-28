"""Tests for app/category_filter.py and its use in the three retrievers (offline)."""

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from app.category_filter import (
    METADATA_VALUES,
    PolicyCategory,
    category_values,
    detect_category,
)
from app.hybrid_retrieval import retrieve_chunks_hybrid
from app.ingestion import ingest_chunks
from app.models import Chunk
from app.rag import retrieve_chunks
from app.reranking import retrieve_chunks_reranked
from app.section_parser import parse_policy_sections


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What is the hotel limit?", PolicyCategory.FINANCE),
        ("Cabs to the airport?", PolicyCategory.FINANCE),
        ("Do I need a PR?", PolicyCategory.FINANCE),
        ("How long is paternity leave?", PolicyCategory.HR),
        ("How much PTO do I get?", PolicyCategory.HR),
        ("What must I tell HR?", PolicyCategory.HR),
        ("Is MFA needed?", PolicyCategory.IT),
        ("Who do I call in IT?", PolicyCategory.IT),
        ("What does POL-SEC-001 say?", PolicyCategory.IT),
    ],
)
def test_obvious_category(question: str, expected: PolicyCategory) -> None:
    assert detect_category(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "Is it allowed?",
        "WHO APPROVES IT?",
        "Report within 1 hr?",
        "When do I get my laptop?",
        "Can I expense a password app?",
        "Is a software purchase approved by HR?",
    ],
)
def test_no_filter_when_unclear_or_several_categories(question: str) -> None:
    assert category_values(question) is None


def test_metadata_values_cover_every_stored_category() -> None:
    values = [value for group in METADATA_VALUES.values() for value in group]

    assert sorted(values) == sorted({section.category for section in parse_policy_sections()})


class SameEmbedder:
    """Offline embedder that finds every chunk equally close."""

    model_name = "same"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        return [[1.0, 1.0] for _ in texts]


class SameReranker:
    def score(self, question: str, texts: Sequence[str]) -> Sequence[float]:
        return [0.0 for _ in texts]


@pytest.fixture
def store(tmp_path: Path) -> Path:
    """One chunk in each stored category."""
    chunks = [
        Chunk(
            section_id=f"POL-{code}-001#1.1", chunk_id=f"POL-{code}-001#1.1",
            doc_id=f"POL-{code}-001", title="Policy", owner="Team", version="1.0", category=code,
            source_file="x.md", section="1.1", heading="1. Rules", text="Some rule.",
            chunk_index=1, chunk_count=1,
        )
        for code in ("FIN", "HR", "IT", "SEC")
    ]
    ingest_chunks(chunks, SameEmbedder(), tmp_path)
    return tmp_path


rerank = partial(retrieve_chunks_reranked, reranker=SameReranker())


@pytest.mark.parametrize("retrieve", [retrieve_chunks, retrieve_chunks_hybrid, rerank])
@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("hotel limit", {"FIN"}),
        ("maternity rules", {"HR"}),
        ("password rules", {"IT", "SEC"}),
        ("some rule", {"FIN", "HR", "IT", "SEC"}),
    ],
)
def test_retrievers_filter_only_when_asked_and_obvious(
    retrieve: Callable[..., Any], question: str, expected: set[str], store: Path
) -> None:
    def categories(**options: bool) -> set[str]:
        return {c.metadata["category"] for c in retrieve(question, store, SameEmbedder(), **options)}

    assert categories(filter_category=True) == expected
    assert categories() == {"FIN", "HR", "IT", "SEC"}
