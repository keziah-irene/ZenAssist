"""Tests for app/retrieval.py: semantic search over the persisted ChromaDB collection.

A keyword-count fake embedder makes relevance predictable and keeps tests offline.
"""

import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so loader.py and app/ import from any working directory

from app.ingestion import (
    QUESTION_PREFIXES,
    EmbeddingError,
    VectorStoreError,
    ingest_chunks,
)
from app.models import MAX_QUESTION_LENGTH, Chunk
from app.retrieval import (
    InvalidQueryError,
    SearchResult,
    VectorStoreNotFoundError,
    embed_question,
    main,
    search,
)

VOCABULARY = ("leave", "sick", "password", "hotel", "laptop", "purchase")


class KeywordEmbedder:
    """Offline embedder: one dimension per vocabulary word, plus a constant dimension."""

    def __init__(self, model_name: str = "keyword-model") -> None:
        self.model_name = model_name
        self.calls = 0

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        self.calls += 1
        return [
            [float(text.lower().count(word)) for word in VOCABULARY] + [0.1] for text in texts
        ]


class FailingEmbedder(KeywordEmbedder):
    """Embedder that raises on every call."""

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        raise RuntimeError("model crashed")


def make_chunk(section: str, text: str, heading: str | None = "1. Rules") -> Chunk:
    """A synthetic chunk of POL-TEST-001."""
    return Chunk(
        section_id=f"POL-TEST-001#{section}",
        chunk_id=f"POL-TEST-001#{section}",
        doc_id="POL-TEST-001",
        title="Test Policy",
        owner="Test Team",
        version="1.0",
        category="TEST",
        source_file="POL-TEST-001.md",
        section=section,
        heading=heading,
        text=text,
        chunk_index=1,
        chunk_count=1,
    )


CHUNKS = [
    make_chunk("1.1", "Sick leave is 10 days. Sick notes are needed after 2 days."),
    make_chunk("1.2", "Annual leave is 18 days."),
    make_chunk("2.1", "Passwords must be 14 characters."),
    make_chunk("3.1", "Hotel limit is Rs 6,000."),
    make_chunk("4.1", "Report a lost laptop within 1 hour.", heading=None),
]


@pytest.fixture
def store(tmp_path: Path) -> Path:
    """A temporary store with CHUNKS ingested by KeywordEmbedder."""
    ingest_chunks(CHUNKS, KeywordEmbedder(), tmp_path / "db")
    return tmp_path / "db"


# ---------- Results ----------


def test_returns_top_3_ordered_by_relevance(store: Path) -> None:
    results = search("How much sick leave do I get?", store_dir=store, embedder=KeywordEmbedder())

    assert len(results) == 3
    assert [r.rank for r in results] == [1, 2, 3]
    assert results[0].chunk_id == "POL-TEST-001#1.1"
    assert results[1].chunk_id == "POL-TEST-001#1.2"
    distances = [r.distance for r in results]
    assert distances == sorted(distances)
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)


def test_result_has_ids_text_metadata_and_score(store: Path) -> None:
    [result] = search("hotel", top_k=1, store_dir=store, embedder=KeywordEmbedder())

    assert isinstance(result, SearchResult)
    assert (result.chunk_id, result.doc_id, result.section) == ("POL-TEST-001#3.1", "POL-TEST-001", "3.1")
    assert result.text == "Hotel limit is Rs 6,000."
    assert result.score == pytest.approx(1 - result.distance)
    assert result.distance == pytest.approx(0, abs=0.01)  # same keyword direction
    assert {
        key: result.metadata[key] for key in ("owner", "version", "category", "title", "heading")
    } == {
        "owner": "Test Team",
        "version": "1.0",
        "category": "TEST",
        "title": "Test Policy",
        "heading": "1. Rules",
    }


def test_missing_heading_is_absent_from_metadata(store: Path) -> None:
    [result] = search("lost laptop", top_k=1, store_dir=store, embedder=KeywordEmbedder())

    assert result.chunk_id == "POL-TEST-001#4.1"
    assert "heading" not in result.metadata


def test_top_k_larger_than_store_returns_all(store: Path) -> None:
    results = search("leave", top_k=10, store_dir=store, embedder=KeywordEmbedder())

    assert len(results) == len(CHUNKS)


def test_question_whitespace_is_stripped(store: Path) -> None:
    padded = search("   password   ", top_k=1, store_dir=store, embedder=KeywordEmbedder())
    plain = search("password", top_k=1, store_dir=store, embedder=KeywordEmbedder())

    assert padded[0].chunk_id == plain[0].chunk_id == "POL-TEST-001#2.1"


# ---------- Invalid queries ----------


@pytest.mark.parametrize(
    ("question", "message"),
    [
        ("", "must not be empty"),
        ("   \n\t", "must not be empty"),
        ("ab", "at least 3 characters"),
        ("x" * (MAX_QUESTION_LENGTH + 1), f"at most {MAX_QUESTION_LENGTH} characters"),
    ],
)
def test_invalid_question_is_rejected_before_embedding(
    store: Path, question: str, message: str
) -> None:
    embedder = KeywordEmbedder()

    with pytest.raises(InvalidQueryError, match=message):
        search(question, store_dir=store, embedder=embedder)

    assert embedder.calls == 0


def test_top_k_below_one_is_rejected(store: Path) -> None:
    with pytest.raises(InvalidQueryError, match="top_k must be at least 1"):
        search("sick leave", top_k=0, store_dir=store, embedder=KeywordEmbedder())


# ---------- Missing or mismatched store ----------


def test_missing_database_folder_is_reported_and_not_created(tmp_path: Path) -> None:
    missing = tmp_path / "no_db"

    with pytest.raises(VectorStoreNotFoundError, match="No vector database found.*app.ingestion"):
        search("sick leave", store_dir=missing, embedder=KeywordEmbedder())

    assert not missing.exists()


def test_empty_database_folder_is_reported_and_left_empty(tmp_path: Path) -> None:
    empty = tmp_path / "empty_db"
    empty.mkdir()

    with pytest.raises(VectorStoreNotFoundError, match="No vector database found"):
        search("sick leave", store_dir=empty, embedder=KeywordEmbedder())

    assert list(empty.iterdir()) == []


def test_missing_collection_is_reported(store: Path) -> None:
    with pytest.raises(VectorStoreNotFoundError, match="Collection 'other' not found"):
        search("sick leave", store_dir=store, embedder=KeywordEmbedder(), collection_name="other")


def test_different_embedding_model_is_rejected(store: Path) -> None:
    with pytest.raises(VectorStoreError, match="built with 'keyword-model', not 'other-model'"):
        search("sick leave", store_dir=store, embedder=KeywordEmbedder("other-model"))


def test_default_embedder_uses_model_stored_with_collection(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requested: list[str] = []

    def fake_get_embedder(model_name: str) -> KeywordEmbedder:
        requested.append(model_name)
        return KeywordEmbedder(model_name)

    monkeypatch.setattr("app.retrieval.get_embedder", fake_get_embedder)

    results = search("sick leave", store_dir=store)

    assert requested == ["keyword-model"]
    assert results[0].chunk_id == "POL-TEST-001#1.1"


def test_embedding_failure_is_clear(store: Path) -> None:
    with pytest.raises(EmbeddingError, match="Embedding failed \\(RuntimeError: model crashed\\)"):
        search("sick leave", store_dir=store, embedder=FailingEmbedder())


class RecordingEmbedder(KeywordEmbedder):
    """Remembers the texts it was given."""

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        self.texts = texts
        return super().embed(texts)


def test_question_prefix_is_added_only_for_models_that_need_it() -> None:
    [(model_name, prefix)] = QUESTION_PREFIXES.items()
    with_prefix, without = RecordingEmbedder(model_name), RecordingEmbedder("other-model")

    embed_question("sick leave", with_prefix)
    embed_question("sick leave", without)

    assert with_prefix.texts == [f"{prefix}sick leave"]
    assert without.texts == ["sick leave"]


# ---------- CLI ----------


def test_main_prints_ranked_results(
    store: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("app.retrieval.get_embedder", KeywordEmbedder)

    main(["password rules", "--top-k", "2", "--db-dir", str(store)])

    out = capsys.readouterr().out
    assert out.startswith("1. POL-TEST-001#2.1  score=")
    assert "distance=" in out
    assert "2. " in out and "3. " not in out


def test_main_exits_with_message_on_empty_question(store: Path) -> None:
    with pytest.raises(SystemExit, match="Search failed: Question must not be empty"):
        main(["  ", "--db-dir", str(store)])
