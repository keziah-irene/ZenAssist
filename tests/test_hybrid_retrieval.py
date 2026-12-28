"""Tests for app/hybrid_retrieval.py (offline: synthetic chunks, fake embedder)."""

import math
from collections.abc import Sequence
from pathlib import Path

import pytest

from app import hybrid_retrieval as hr
from app.ingestion import ingest_chunks
from app.models import Chunk
from app.retrieval import InvalidQueryError, SearchResult, VectorStoreNotFoundError


class LengthEmbedder:
    """Offline embedder that ignores meaning, so only BM25 can find a keyword."""

    model_name = "length-model"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        return [[float(len(text)), 1.0] for text in texts]


def result(rank: int, chunk_id: str, text: str) -> SearchResult:
    """A vector search result."""
    return SearchResult(
        rank=rank, chunk_id=chunk_id, text=text, doc_id="POL-TEST-001", section="1.1",
        distance=rank / 10, score=1 - rank / 10, metadata={"title": "Test Policy"},
    )


def chunk(section: str, text: str) -> Chunk:
    """A synthetic chunk to ingest."""
    chunk_id = f"POL-TEST-001#{section}"
    return Chunk(
        section_id=chunk_id, chunk_id=chunk_id, doc_id="POL-TEST-001", title="Test Policy",
        owner="Test Team", version="1.0", category="TEST", source_file="POL-TEST-001.md",
        section=section, heading="1. Rules", text=text, chunk_index=1, chunk_count=1,
    )


def test_tokenize_drops_stopwords_and_keeps_amounts() -> None:
    assert hr.tokenize("What is the Hotel limit, Rs 4,500?") == ["hotel", "limit", "rs", "4,500"]
    assert hr.tokenize("POL-IT-002") == ["pol", "002"]
    assert hr.tokenize("doctor's employee\u2019s") == ["doctor", "employee"]
    assert hr.tokenize("???") == []


def test_bm25_matches_hand_calculated_score() -> None:
    # One match in 2 documents of equal length: weight 1, idf = ln(1 + 1.5 / 1.5).
    scores = hr.bm25_scores("hotel", {"a": "hotel cap", "b": "sick leave"})

    assert scores == {"a": pytest.approx(math.log(2))}


def test_bm25_prefers_rare_words_and_short_texts() -> None:
    documents = {"a": "leave leave form", "b": "leave visa", "c": "leave form rules apply here"}

    assert hr.bm25_ranking("visa leave", documents)[0] == "b"
    assert hr.bm25_ranking("form", documents) == ["a", "c"]


@pytest.mark.parametrize("documents", [{}, {"a": ""}, {"a": "sick leave"}])
def test_bm25_without_a_match_is_empty(documents: dict[str, str]) -> None:
    assert hr.bm25_ranking("hotel", documents) == []


def test_rrf_uses_the_given_formula() -> None:
    scores = hr.reciprocal_rank_fusion([["a", "b"], ["b", "c"]])

    assert scores == {
        "a": pytest.approx(1 / 61),
        "b": pytest.approx(1 / 62 + 1 / 61),
        "c": pytest.approx(1 / 62),
    }


def test_fuse_reranks_and_keeps_cosine_score() -> None:
    vector = [result(1, "a", "Sick leave."), result(2, "b", "Hotel cap."), result(3, "c", "Goals.")]

    top = hr.fuse("hotel", vector, top_k=2)

    assert [c.chunk_id for c in top] == ["b", "a"]
    assert [(c.rank, c.vector_rank, c.bm25_rank) for c in top] == [(1, 2, 1), (2, 1, None)]
    assert top[0].rrf_score == pytest.approx(1 / 62 + 1 / 61)
    assert top[0].score == pytest.approx(0.8)  # still cosine: the threshold depends on it


def test_fuse_without_keyword_match_keeps_vector_order() -> None:
    vector = [result(1, "b", "Sick leave."), result(2, "a", "Hotel cap.")]

    assert [c.chunk_id for c in hr.fuse("visa", vector, top_k=4)] == ["b", "a"]
    assert hr.fuse("visa", [], top_k=4) == []


def test_keyword_match_is_found_in_a_real_store(tmp_path: Path) -> None:
    chunks = [chunk(f"1.{n}", f"Filler clause {'x' * n * 9}.") for n in range(1, 8)]
    chunks.append(chunk("2.1", "Visa " + "y" * 300))
    ingest_chunks(chunks, LengthEmbedder(), tmp_path)

    top = hr.retrieve_chunks_hybrid("visa", tmp_path, LengthEmbedder())

    assert len(top) == 4
    assert top[0].rank == 1
    assert top[0].chunk_id == "POL-TEST-001#2.1"
    assert top[0].bm25_rank == 1


def test_bad_input_and_missing_store_raise(tmp_path: Path) -> None:
    with pytest.raises(InvalidQueryError):
        hr.retrieve_chunks_hybrid("   ", tmp_path, LengthEmbedder())
    with pytest.raises(InvalidQueryError, match="top_k"):
        hr.retrieve_chunks_hybrid("visa", tmp_path, LengthEmbedder(), top_k=0)
    with pytest.raises(VectorStoreNotFoundError):
        hr.retrieve_chunks_hybrid("visa", tmp_path / "missing", LengthEmbedder())
