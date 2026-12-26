"""Embed policy chunks and store them in a persistent ChromaDB collection.

Pipeline: policies -> sections -> chunks (app/section_parser.py) -> embeddings
(BGE, runs locally) -> ChromaDB on disk (data/chroma/).

Ingestion is repeatable: chunks are upserted by their stable chunk_id
(e.g. POL-HR-001#2.1), and chunks that no longer exist in the policies are deleted,
so re-running never creates duplicates.

ingest_policies() is synchronous; ingest_policies_async() reads the files concurrently and
gives the same stored result.

Run:  python -m app.ingestion [--policy-dir DIR] [--db-dir DIR] [--chunk-size N] [--rebuild]
      [--async]
"""

import argparse
import asyncio
import logging
import math
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import chromadb
import numpy as np
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError

from app.models import Chunk
from app.section_parser import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_OVERLAP_RATIO,
    chunk_sections,
    documents_to_sections,
    parse_policy_sections,
)
from app.settings import DEFAULT_POLICY_DIR, PROJECT_ROOT
from loader import MAX_CONCURRENT_FILES, load_policy_documents_async

if TYPE_CHECKING:
    from chromadb.api.models.Collection import Collection

logger = logging.getLogger(__name__)

# Local transformer model (384 dimensions), run with onnxruntime. Downloaded from Hugging
# Face on first use and cached; chunk text never leaves the machine. On the 34 answerable
# Day 11 threshold questions it put the right clause in the top 4 for all 34; the previous
# model, minishlab/potion-base-8M, did so for 32.
DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
# A fixed version, so vectors stay comparable and a cached model needs no network access.
BGE_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
BGE_MAX_TOKENS = 512
BGE_BATCH_SIZE = 32
# Text some models expect before a question (never before a stored chunk).
QUESTION_PREFIXES = {
    DEFAULT_EMBEDDING_MODEL: "Represent this sentence for searching relevant passages: "
}
DEFAULT_VECTOR_DB_DIR = PROJECT_ROOT / "data" / "chroma"
DEFAULT_COLLECTION_NAME = "policy_chunks"
# Records per ChromaDB write; well below Chroma's maximum batch size.
UPSERT_BATCH_SIZE = 100


# ---------- Errors ----------


class IngestionError(Exception):
    """Ingestion failed; the message says why. Base class for the errors below."""


class EmbeddingError(IngestionError):
    """The embedding model could not be loaded or returned unusable vectors."""


class VectorStoreError(IngestionError):
    """ChromaDB could not be opened, read or written."""


# ---------- Embeddings ----------


class Embedder(Protocol):
    """Turns texts into vectors. model_name is stored with the collection."""

    model_name: str

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]: ...


class Model2VecEmbedder:
    """Embedder using a model2vec static model, loaded on first use."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: Any = None

    def _load(self) -> Any:
        """Load the model once, raising EmbeddingError if it cannot be loaded."""
        if self._model is None:
            try:
                from model2vec import StaticModel

                self._model = StaticModel.from_pretrained(self.model_name)
            except Exception as error:
                raise EmbeddingError(
                    f"Could not load embedding model '{self.model_name}' "
                    f"({type(error).__name__}: {error}). The first run needs internet "
                    "access to download it from Hugging Face."
                ) from error
        return self._model

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        """Return one vector per text."""
        model = self._load()
        try:
            vectors: list[list[float]] = model.encode(texts).tolist()
        except Exception as error:
            raise EmbeddingError(
                f"Embedding failed ({type(error).__name__}: {error})"
            ) from error
        return vectors


class BgeEmbedder:
    """Embedder for DEFAULT_EMBEDDING_MODEL using onnxruntime, loaded on first use."""

    model_name = DEFAULT_EMBEDDING_MODEL

    def __init__(self) -> None:
        self._loaded: tuple[Any, Any] | None = None

    def _load(self) -> tuple[Any, Any]:
        """Load (tokenizer, session) once, raising EmbeddingError if they cannot be loaded."""
        if self._loaded is None:
            try:
                from huggingface_hub import hf_hub_download
                from onnxruntime import InferenceSession  # type: ignore[import-untyped]
                from tokenizers import Tokenizer

                tokenizer_file, model_file = (
                    hf_hub_download(self.model_name, name, revision=BGE_REVISION)
                    for name in ("tokenizer.json", "onnx/model.onnx")
                )
                tokenizer = Tokenizer.from_file(tokenizer_file)
                tokenizer.enable_truncation(BGE_MAX_TOKENS)
                tokenizer.enable_padding()
                session = InferenceSession(model_file, providers=["CPUExecutionProvider"])
                self._loaded = tokenizer, session
            except Exception as error:
                raise EmbeddingError(
                    f"Could not load embedding model '{self.model_name}' "
                    f"({type(error).__name__}: {error}). The first run needs internet "
                    "access to download it from Hugging Face."
                ) from error
        return self._loaded

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        """Return one vector per text: the model's output for the first ([CLS]) token."""
        tokenizer, session = self._load()
        vectors: list[list[float]] = []
        try:
            for start in range(0, len(texts), BGE_BATCH_SIZE):
                encoded = tokenizer.encode_batch(texts[start : start + BGE_BATCH_SIZE])
                ids = np.array([item.ids for item in encoded], dtype=np.int64)
                mask = np.array([item.attention_mask for item in encoded], dtype=np.int64)
                output = session.run(
                    None,
                    {
                        "input_ids": ids,
                        "attention_mask": mask,
                        "token_type_ids": np.zeros_like(ids),
                    },
                )[0]
                vectors.extend(output[:, 0].tolist())
        except Exception as error:
            raise EmbeddingError(
                f"Embedding failed ({type(error).__name__}: {error})"
            ) from error
        return vectors


def create_embedder(model_name: str = DEFAULT_EMBEDDING_MODEL) -> Embedder:
    """The embedder for a model name. Names other than BGE are loaded with model2vec."""
    if model_name == BgeEmbedder.model_name:
        return BgeEmbedder()
    return Model2VecEmbedder(model_name)


def embedding_input(chunk: Chunk) -> str:
    """Text that is embedded: a short context header, then the chunk text.

    The header (policy title, doc_id, heading) lets a short clause such as
    'Passwords must be changed every 180 days.' match questions about its policy.
    """
    heading = f", {chunk.heading}" if chunk.heading else ""
    return f"{chunk.title} ({chunk.doc_id}{heading}): {chunk.text}"


def validate_embeddings(
    vectors: Sequence[Sequence[float]], expected_count: int
) -> list[list[float]]:
    """Check there is one finite, non-zero vector per chunk, all the same length.

    Raises EmbeddingError describing the first problem found.
    """
    if len(vectors) != expected_count:
        raise EmbeddingError(f"Expected {expected_count} embeddings, got {len(vectors)}")
    checked: list[list[float]] = []
    dimension = len(vectors[0]) if vectors else 0
    for index, vector in enumerate(vectors):
        values = [float(value) for value in vector]
        if not values or len(values) != dimension:
            raise EmbeddingError(
                f"Embedding {index} has {len(values)} dimensions, expected {dimension}"
            )
        if not all(math.isfinite(value) for value in values):
            raise EmbeddingError(f"Embedding {index} contains NaN or infinite values")
        if not any(values):
            raise EmbeddingError(f"Embedding {index} is all zeros (cannot be compared)")
        checked.append(values)
    return checked


def embed_chunks(chunks: list[Chunk], embedder: Embedder) -> list[list[float]]:
    """Embed every chunk, raising EmbeddingError if the result is unusable."""
    texts = [embedding_input(chunk) for chunk in chunks]
    try:
        vectors = embedder.embed(texts)
    except EmbeddingError:
        raise
    except Exception as error:
        raise EmbeddingError(f"Embedding failed ({type(error).__name__}: {error})") from error
    return validate_embeddings(vectors, len(chunks))


# ---------- ChromaDB ----------


def chunk_metadata(chunk: Chunk) -> dict[str, str | int]:
    """Metadata stored with each chunk. None values are left out (Chroma rejects them)."""
    metadata: dict[str, str | int | None] = {
        "doc_id": chunk.doc_id,
        "section": chunk.section,
        "owner": chunk.owner,
        "version": chunk.version,
        "category": chunk.category,
        "title": chunk.title,
        "heading": chunk.heading,
        "source_file": chunk.source_file,
        "section_id": chunk.section_id,
        "chunk_index": chunk.chunk_index,
        "chunk_count": chunk.chunk_count,
    }
    return {key: value for key, value in metadata.items() if value is not None}


def open_collection(
    store_dir: Path, collection_name: str, model_name: str, rebuild: bool = False
) -> "Collection":
    """Open (or create) the on-disk collection, checking it was built with `model_name`.

    rebuild=True deletes the collection first. Raises VectorStoreError on failure,
    or if the collection was built with a different embedding model (vectors from
    different models cannot be compared).
    """
    try:
        store_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(
            path=str(store_dir), settings=ChromaSettings(anonymized_telemetry=False)
        )
        if rebuild:
            try:
                client.delete_collection(collection_name)
            except NotFoundError:
                pass
        collection = client.get_or_create_collection(
            collection_name,
            embedding_function=None,  # embeddings are always supplied by this module
            configuration={"hnsw": {"space": "cosine"}},
            metadata={"embedding_model": model_name},
        )
    except Exception as error:
        raise VectorStoreError(
            f"Could not open vector store at {store_dir} ({type(error).__name__}: {error})"
        ) from error

    stored_model = (collection.metadata or {}).get("embedding_model")
    if stored_model != model_name:
        raise VectorStoreError(
            f"Collection '{collection_name}' was built with embedding model "
            f"'{stored_model}', not '{model_name}'. Re-run with --rebuild."
        )
    return collection


@dataclass(frozen=True)
class IngestionResult:
    """What one ingestion run did."""

    chunks: int
    added: int
    updated: int
    deleted: int
    total_in_store: int
    model_name: str
    store_dir: Path


def check_unique_ids(chunks: list[Chunk]) -> None:
    """Raise IngestionError if two chunks share a chunk_id."""
    counts = Counter(chunk.chunk_id for chunk in chunks)
    duplicates = sorted(chunk_id for chunk_id, count in counts.items() if count > 1)
    if duplicates:
        raise IngestionError(f"Duplicate chunk IDs: {', '.join(duplicates)}")


def sync_collection(
    collection: "Collection", chunks: list[Chunk], vectors: list[list[float]]
) -> tuple[int, int, int]:
    """Upsert chunks and delete stored chunks that no longer exist.

    Returns (added, updated, deleted). Raises VectorStoreError on failure.
    """
    ids = [chunk.chunk_id for chunk in chunks]
    try:
        existing = set(collection.get(include=[])["ids"])
        for start in range(0, len(chunks), UPSERT_BATCH_SIZE):
            end = start + UPSERT_BATCH_SIZE
            collection.upsert(
                ids=ids[start:end],
                embeddings=vectors[start:end],  # type: ignore[arg-type]
                documents=[chunk.text for chunk in chunks[start:end]],
                metadatas=[chunk_metadata(chunk) for chunk in chunks[start:end]],
            )
        stale = sorted(existing - set(ids))
        if stale:
            collection.delete(ids=stale)
    except Exception as error:
        raise VectorStoreError(
            f"Could not write to the vector store ({type(error).__name__}: {error})"
        ) from error
    added = len(set(ids) - existing)
    return added, len(ids) - added, len(stale)


def ingest_chunks(
    chunks: list[Chunk],
    embedder: Embedder,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    rebuild: bool = False,
) -> IngestionResult:
    """Embed `chunks` and make the collection match them exactly.

    Everything is embedded and checked before anything is written, so an embedding
    failure leaves the store unchanged. An empty chunk list is refused rather than
    emptying the store (it usually means a wrong policy folder).
    """
    if not chunks:
        raise IngestionError("No chunks to ingest; the vector store was not changed")
    check_unique_ids(chunks)
    vectors = embed_chunks(chunks, embedder)
    collection = open_collection(store_dir, collection_name, embedder.model_name, rebuild)
    added, updated, deleted = sync_collection(collection, chunks, vectors)
    try:
        total = collection.count()
    except Exception as error:
        raise VectorStoreError(f"Could not count stored chunks ({error})") from error
    return IngestionResult(
        chunks=len(chunks),
        added=added,
        updated=updated,
        deleted=deleted,
        total_in_store=total,
        model_name=embedder.model_name,
        store_dir=store_dir,
    )


def ingest_policies(
    policy_dir: Path = DEFAULT_POLICY_DIR,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
    rebuild: bool = False,
) -> IngestionResult:
    """Parse, chunk, embed and store every policy in `policy_dir`."""
    chunks = chunk_sections(parse_policy_sections(policy_dir), chunk_size, overlap_ratio)
    return ingest_chunks(
        chunks, embedder or create_embedder(), store_dir, DEFAULT_COLLECTION_NAME, rebuild
    )


async def ingest_policies_async(
    policy_dir: Path = DEFAULT_POLICY_DIR,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
    rebuild: bool = False,
    max_concurrency: int = MAX_CONCURRENT_FILES,
) -> IngestionResult:
    """Same result as ingest_policies(), reading the policy files concurrently.

    Only file loading is concurrent. Embedding is one batch and there is one writer, run
    in a worker thread so the event loop stays free. That keeps ingest_chunks()'s
    guarantees: nothing is written unless every embedding is valid, and chunks of
    removed policies are deleted.
    """
    documents = await load_policy_documents_async(policy_dir, max_concurrency)
    chunks = chunk_sections(documents_to_sections(documents), chunk_size, overlap_ratio)
    return await asyncio.to_thread(
        ingest_chunks,
        chunks,
        embedder or create_embedder(),
        store_dir,
        DEFAULT_COLLECTION_NAME,
        rebuild,
    )


# ---------- Command line ----------


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Command-line options."""
    parser = argparse.ArgumentParser(description="Embed policy chunks into ChromaDB.")
    parser.add_argument("--policy-dir", type=Path, default=DEFAULT_POLICY_DIR)
    parser.add_argument("--db-dir", type=Path, default=DEFAULT_VECTOR_DB_DIR)
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument("--overlap-ratio", type=float, default=DEFAULT_OVERLAP_RATIO)
    parser.add_argument(
        "--rebuild", action="store_true", help="delete and recreate the collection"
    )
    parser.add_argument(
        "--async", dest="use_async", action="store_true", help="read policy files concurrently"
    )
    return parser.parse_args(argv)


def run_ingestion(args: argparse.Namespace) -> IngestionResult:
    """Run the synchronous or asynchronous pipeline with the command-line options."""
    if args.use_async:
        return asyncio.run(
            ingest_policies_async(
                args.policy_dir,
                args.db_dir,
                chunk_size=args.chunk_size,
                overlap_ratio=args.overlap_ratio,
                rebuild=args.rebuild,
            )
        )
    return ingest_policies(
        args.policy_dir,
        args.db_dir,
        chunk_size=args.chunk_size,
        overlap_ratio=args.overlap_ratio,
        rebuild=args.rebuild,
    )


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if not args.policy_dir.is_dir():
        sys.exit(f"Policy directory not found: {args.policy_dir}")
    try:
        result = run_ingestion(args)
    except (IngestionError, ValueError) as error:
        sys.exit(f"Ingestion failed: {error}")
    print(
        f"Ingested {result.chunks} chunks with {result.model_name}: "
        f"{result.added} added, {result.updated} updated, {result.deleted} deleted; "
        f"{result.total_in_store} in store at {result.store_dir}"
    )


if __name__ == "__main__":
    main()
