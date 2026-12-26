"""Tests for app/ingestion.py: embeddings and persistent ChromaDB storage.

A fake embedder is used so tests run offline; each test uses its own temporary store.
"""

import hashlib
import math
import sys
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import chromadb
import numpy as np
import pytest
from chromadb.config import Settings as ChromaSettings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so loader.py and app/ import from any working directory

from app.ingestion import (
    DEFAULT_COLLECTION_NAME,
    DEFAULT_EMBEDDING_MODEL,
    BgeEmbedder,
    EmbeddingError,
    IngestionError,
    Model2VecEmbedder,
    VectorStoreError,
    chunk_metadata,
    create_embedder,
    embedding_input,
    ingest_chunks,
    ingest_policies,
    main,
    validate_embeddings,
)
from app.models import Chunk

POLICY_DIR = PROJECT_ROOT / "data" / "policies"
DIMENSION = 8


class FakeEmbedder:
    """Deterministic offline embedder: vectors derived from a hash of each text."""

    def __init__(self, model_name: str = "fake-model") -> None:
        self.model_name = model_name
        self.calls = 0

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        self.calls += 1
        return [
            [byte / 255 + 0.01 for byte in hashlib.sha256(text.encode()).digest()[:DIMENSION]]
            for text in texts
        ]


class BrokenEmbedder(FakeEmbedder):
    """Embedder that returns the given vectors, or raises the given error."""

    def __init__(self, result: object) -> None:
        super().__init__()
        self.result = result

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result  # type: ignore[return-value]


def make_chunk(section: str = "1.1", text: str = "Synthetic rule.", **changes: object) -> Chunk:
    """A synthetic Chunk; keyword arguments override fields."""
    fields: dict[str, object] = {
        "section_id": f"POL-TEST-001#{section}",
        "chunk_id": f"POL-TEST-001#{section}",
        "doc_id": "POL-TEST-001",
        "title": "Test Policy",
        "owner": "Test Team",
        "version": "1.0",
        "category": "TEST",
        "source_file": "POL-TEST-001.md",
        "section": section,
        "heading": "1. Rules",
        "text": text,
        "chunk_index": 1,
        "chunk_count": 1,
    }
    fields.update(changes)
    return Chunk.model_validate(fields)


def open_store(store_dir: Path) -> chromadb.Collection:
    """Open the stored collection with a fresh client, as a later run would."""
    client = chromadb.PersistentClient(
        path=str(store_dir), settings=ChromaSettings(anonymized_telemetry=False)
    )
    return client.get_collection(DEFAULT_COLLECTION_NAME)


# ---------- Real policies ----------


def test_all_policy_chunks_are_stored_with_metadata(tmp_path: Path) -> None:
    result = ingest_policies(POLICY_DIR, tmp_path / "db", embedder=FakeEmbedder())

    assert (result.chunks, result.added, result.updated, result.deleted) == (57, 57, 0, 0)
    stored = open_store(tmp_path / "db").get(ids=["POL-FIN-001#3.1"])
    assert stored["documents"] == [
        (
            "Expense claims must be submitted within 15 days of returning from travel. "
            "Receipts are required for any expense above Rs 500."
        )
    ]
    metadata = stored["metadatas"][0]  # type: ignore[index]
    assert {key: metadata[key] for key in ("doc_id", "section", "owner", "version", "category")} == {
        "doc_id": "POL-FIN-001",
        "section": "3.1",
        "owner": "Finance Operations",
        "version": "2.1",
        "category": "FIN",
    }


def test_rerun_does_not_duplicate_chunks(tmp_path: Path) -> None:
    ingest_policies(POLICY_DIR, tmp_path / "db", embedder=FakeEmbedder())

    result = ingest_policies(POLICY_DIR, tmp_path / "db", embedder=FakeEmbedder())

    assert (result.added, result.updated, result.deleted, result.total_in_store) == (0, 57, 0, 57)
    assert open_store(tmp_path / "db").count() == 57


# ---------- Repeatable sync ----------


def test_changed_text_is_updated_in_place(tmp_path: Path) -> None:
    ingest_chunks([make_chunk(text="Old rule.")], FakeEmbedder(), tmp_path / "db")

    result = ingest_chunks([make_chunk(text="New rule.")], FakeEmbedder(), tmp_path / "db")

    assert (result.added, result.updated, result.total_in_store) == (0, 1, 1)
    assert open_store(tmp_path / "db").get(ids=["POL-TEST-001#1.1"])["documents"] == ["New rule."]


def test_removed_chunks_are_deleted(tmp_path: Path) -> None:
    ingest_chunks([make_chunk("1.1"), make_chunk("1.2")], FakeEmbedder(), tmp_path / "db")

    result = ingest_chunks([make_chunk("1.1")], FakeEmbedder(), tmp_path / "db")

    assert (result.deleted, result.total_in_store) == (1, 1)
    assert open_store(tmp_path / "db").get()["ids"] == ["POL-TEST-001#1.1"]


def test_data_persists_on_disk(tmp_path: Path) -> None:
    ingest_chunks([make_chunk()], FakeEmbedder(), tmp_path / "db")

    stored = open_store(tmp_path / "db").get(ids=["POL-TEST-001#1.1"], include=["embeddings"])

    assert len(stored["embeddings"][0]) == DIMENSION  # type: ignore[index]
    assert any((tmp_path / "db").iterdir())


def test_different_model_requires_rebuild(tmp_path: Path) -> None:
    ingest_chunks([make_chunk()], FakeEmbedder("model-a"), tmp_path / "db")

    with pytest.raises(VectorStoreError, match="built with embedding model 'model-a'.*--rebuild"):
        ingest_chunks([make_chunk()], FakeEmbedder("model-b"), tmp_path / "db")

    result = ingest_chunks([make_chunk()], FakeEmbedder("model-b"), tmp_path / "db", rebuild=True)
    assert (result.added, result.total_in_store) == (1, 1)


# ---------- Metadata and embedding input ----------


def test_missing_heading_is_left_out_of_metadata() -> None:
    metadata = chunk_metadata(make_chunk(heading=None))

    assert "heading" not in metadata
    assert metadata["chunk_index"] == 1


def test_embedding_input_has_context_header() -> None:
    assert embedding_input(make_chunk()) == "Test Policy (POL-TEST-001, 1. Rules): Synthetic rule."
    assert embedding_input(make_chunk(heading=None)) == "Test Policy (POL-TEST-001): Synthetic rule."


# ---------- Embedding errors ----------


@pytest.mark.parametrize(
    ("vectors", "message"),
    [
        ([[1.0, 2.0]], "Expected 2 embeddings, got 1"),
        ([[1.0, 2.0], [1.0]], "Embedding 1 has 1 dimensions, expected 2"),
        ([[1.0, math.nan], [1.0, 2.0]], "NaN or infinite"),
        ([[1.0, 2.0], [0.0, 0.0]], "all zeros"),
        ([[], []], "has 0 dimensions"),
    ],
)
def test_validate_embeddings_rejects_bad_vectors(vectors: list[list[float]], message: str) -> None:
    with pytest.raises(EmbeddingError, match=message):
        validate_embeddings(vectors, expected_count=2)


def test_embedding_failure_leaves_store_unchanged(tmp_path: Path) -> None:
    ingest_chunks([make_chunk(text="Original.")], FakeEmbedder(), tmp_path / "db")

    with pytest.raises(EmbeddingError, match="Embedding failed \\(RuntimeError: boom\\)"):
        ingest_chunks([make_chunk(text="Changed.")], BrokenEmbedder(RuntimeError("boom")), tmp_path / "db")

    assert open_store(tmp_path / "db").get()["documents"] == ["Original."]


def test_model_load_failure_is_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(name: str) -> None:
        raise OSError("offline")

    monkeypatch.setattr("model2vec.StaticModel.from_pretrained", fail)

    with pytest.raises(EmbeddingError, match="Could not load embedding model 'some/model'.*offline"):
        Model2VecEmbedder("some/model").embed(["text"])


class FakeTokenizer:
    """Encodes a text as its length, padded with a zero."""

    def encode_batch(self, texts: list[str]) -> list[SimpleNamespace]:
        return [SimpleNamespace(ids=[len(text), 0], attention_mask=[1, 0]) for text in texts]


class FakeSession:
    """Returns the first token ID as the [CLS] vector, and 99 for every other token."""

    def __init__(self) -> None:
        self.batch_sizes: list[int] = []

    def run(self, _: None, inputs: dict[str, np.ndarray]) -> list[np.ndarray]:
        ids = inputs["input_ids"]
        self.batch_sizes.append(len(ids))
        output = np.full((*ids.shape, 2), 99.0)
        output[:, 0] = ids[:, :1]
        return [output]


def test_bge_uses_first_token_and_keeps_order_across_batches() -> None:
    embedder, session = BgeEmbedder(), FakeSession()
    embedder._loaded = (FakeTokenizer(), session)

    vectors = embedder.embed(["x" * length for length in range(1, 41)])

    assert vectors == [[float(length)] * 2 for length in range(1, 41)]
    assert session.batch_sizes == [32, 8]


def test_bge_load_failure_is_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("offline")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fail)

    with pytest.raises(EmbeddingError, match="Could not load embedding model.*offline"):
        BgeEmbedder().embed(["text"])


def test_create_embedder_picks_the_class_by_model_name() -> None:
    other = create_embedder("some/model")

    assert create_embedder().model_name == DEFAULT_EMBEDDING_MODEL
    assert isinstance(create_embedder(), BgeEmbedder)
    assert isinstance(other, Model2VecEmbedder)
    assert other.model_name == "some/model"


# ---------- Storage and input errors ----------


def test_store_path_that_is_a_file_raises_vector_store_error(tmp_path: Path) -> None:
    not_a_dir = tmp_path / "file.txt"
    not_a_dir.write_text("x", encoding="utf-8")

    with pytest.raises(VectorStoreError, match="Could not open vector store"):
        ingest_chunks([make_chunk()], FakeEmbedder(), not_a_dir)


def test_empty_chunk_list_is_refused(tmp_path: Path) -> None:
    embedder = FakeEmbedder()

    with pytest.raises(IngestionError, match="No chunks to ingest"):
        ingest_chunks([], embedder, tmp_path / "db")

    assert embedder.calls == 0
    assert not (tmp_path / "db").exists()


def test_duplicate_chunk_ids_are_refused(tmp_path: Path) -> None:
    with pytest.raises(IngestionError, match="Duplicate chunk IDs: POL-TEST-001#1.1"):
        ingest_chunks([make_chunk(), make_chunk()], FakeEmbedder(), tmp_path / "db")


# ---------- CLI ----------


def test_main_reports_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("app.ingestion.create_embedder", FakeEmbedder)

    main(["--policy-dir", str(POLICY_DIR), "--db-dir", str(tmp_path / "db")])

    assert "Ingested 57 chunks with fake-model: 57 added, 0 updated, 0 deleted" in capsys.readouterr().out


def test_main_exits_with_message_on_failure(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    with pytest.raises(SystemExit, match="Ingestion failed: No chunks to ingest"):
        main(["--policy-dir", str(empty_dir), "--db-dir", str(tmp_path / "db")])
