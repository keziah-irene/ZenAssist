"""Semantic search over the policy chunks stored by app/ingestion.py.

The question is embedded with the same model that built the collection (read from
the collection's metadata), and ChromaDB returns the nearest chunks by cosine
distance. Retrieval only: no answer generation here.

Run:  python -m app.retrieval "How many sick days do I get?" [--top-k N] [--db-dir DIR]
"""

import argparse
import sys
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError
from pydantic import BaseModel, Field

from app.ingestion import (
    DEFAULT_COLLECTION_NAME,
    DEFAULT_VECTOR_DB_DIR,
    QUESTION_PREFIXES,
    Embedder,
    EmbeddingError,
    VectorStoreError,
    create_embedder,
    validate_embeddings,
)
from app.models import MAX_QUESTION_LENGTH, MIN_QUESTION_LENGTH

if TYPE_CHECKING:
    from chromadb.api.models.Collection import Collection
    from chromadb.api.types import QueryResult, Where

DEFAULT_TOP_K = 3
# Created by ChromaDB in its folder; if it is missing, nothing has been ingested.
CHROMA_DB_FILE = "chroma.sqlite3"
INGEST_HINT = "Run 'python -m app.ingestion' first."


class InvalidQueryError(ValueError):
    """The question is empty, too short or too long."""


class VectorStoreNotFoundError(VectorStoreError):
    """No ingested vector database or collection was found."""


MetadataValue = str | int | float | bool


class SearchResult(BaseModel):
    """One retrieved chunk, with its rank and how close it is to the question."""

    rank: int = Field(ge=1, description="1 = most relevant")
    chunk_id: str = Field(description="Stable chunk ID, e.g. POL-HR-001#2.1")
    text: str = Field(description="Chunk text as stored")
    doc_id: str
    section: str
    distance: float = Field(description="Cosine distance: 0 = same meaning; lower is closer")
    score: float = Field(description="Relevance score = 1 - distance; higher is closer")
    metadata: dict[str, MetadataValue] = Field(description="All stored chunk metadata")


def clean_question(question: str) -> str:
    """Strip the question and check its length, raising InvalidQueryError if unusable."""
    text = question.strip() if isinstance(question, str) else ""
    if not text:
        raise InvalidQueryError("Question must not be empty")
    if len(text) < MIN_QUESTION_LENGTH:
        raise InvalidQueryError(f"Question must be at least {MIN_QUESTION_LENGTH} characters")
    if len(text) > MAX_QUESTION_LENGTH:
        raise InvalidQueryError(f"Question must be at most {MAX_QUESTION_LENGTH} characters")
    return text


def open_existing_collection(
    store_dir: Path, collection_name: str = DEFAULT_COLLECTION_NAME
) -> "Collection":
    """Open an already-ingested collection without creating anything on disk.

    Raises VectorStoreNotFoundError if the database or collection does not exist,
    VectorStoreError if it cannot be opened.
    """
    if not (store_dir / CHROMA_DB_FILE).is_file():
        raise VectorStoreNotFoundError(f"No vector database found at {store_dir}. {INGEST_HINT}")
    try:
        client = chromadb.PersistentClient(
            path=str(store_dir), settings=ChromaSettings(anonymized_telemetry=False)
        )
        return client.get_collection(collection_name)
    except NotFoundError as error:
        raise VectorStoreNotFoundError(
            f"Collection '{collection_name}' not found in {store_dir}. {INGEST_HINT}"
        ) from error
    except Exception as error:
        raise VectorStoreError(
            f"Could not open vector store at {store_dir} ({type(error).__name__}: {error})"
        ) from error


@lru_cache(maxsize=4)
def get_embedder(model_name: str) -> Embedder:
    """The embedder for `model_name`, created once per process (loading is slow)."""
    return create_embedder(model_name)


def resolve_embedder(collection: "Collection", embedder: Embedder | None) -> Embedder:
    """Return an embedder for the model that built the collection.

    Raises VectorStoreError if the collection does not record its model, or if a
    given embedder uses a different model (its vectors would not be comparable).
    """
    stored_model = (collection.metadata or {}).get("embedding_model")
    if not isinstance(stored_model, str) or not stored_model:
        raise VectorStoreError(
            "Collection does not record its embedding model. Re-run ingestion with --rebuild."
        )
    if embedder is None:
        return get_embedder(stored_model)
    if embedder.model_name != stored_model:
        raise VectorStoreError(
            f"Collection was built with '{stored_model}', not '{embedder.model_name}'. "
            "Re-run ingestion with --rebuild."
        )
    return embedder


def embed_question(question: str, embedder: Embedder) -> list[float]:
    """Embed one question, with the prefix its model expects, if any.

    Raises EmbeddingError if the vector is unusable.
    """
    text = QUESTION_PREFIXES.get(embedder.model_name, "") + question
    try:
        vectors = embedder.embed([text])
    except EmbeddingError:
        raise
    except Exception as error:
        raise EmbeddingError(f"Embedding failed ({type(error).__name__}: {error})") from error
    return validate_embeddings(vectors, expected_count=1)[0]


def to_results(raw: "QueryResult") -> list[SearchResult]:
    """Turn a ChromaDB query result (one query) into SearchResults, closest first.

    Sorted by distance (then chunk_id for ties), so the order never depends on Chroma.
    """
    documents, metadatas, distances = raw["documents"], raw["metadatas"], raw["distances"]
    if documents is None or metadatas is None or distances is None:
        raise VectorStoreError("Vector search returned incomplete results")
    rows = sorted(
        zip(raw["ids"][0], documents[0], metadatas[0], distances[0], strict=True),
        key=lambda row: (row[3], row[0]),
    )
    results: list[SearchResult] = []
    for rank, (chunk_id, text, metadata, distance) in enumerate(rows, start=1):
        # Keep plain values only (ingestion stores nothing else).
        meta: dict[str, MetadataValue] = {
            key: value
            for key, value in (metadata or {}).items()
            if isinstance(value, (str, int, float, bool))
        }
        results.append(
            SearchResult(
                rank=rank,
                chunk_id=chunk_id,
                text=text,
                doc_id=str(meta.get("doc_id", "")),
                section=str(meta.get("section", "")),
                distance=distance,
                score=1.0 - distance,
                metadata=meta,
            )
        )
    return results


def search(
    question: str,
    top_k: int = DEFAULT_TOP_K,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    categories: Sequence[str] | None = None,
) -> list[SearchResult]:
    """Return the `top_k` chunks most relevant to `question`, most relevant first.

    With `categories`, only chunks whose 'category' metadata is one of them are searched.

    Raises InvalidQueryError for an unusable question or top_k, VectorStoreNotFoundError
    if nothing has been ingested, VectorStoreError / EmbeddingError on other failures.
    An empty collection returns [].
    """
    text = clean_question(question)
    if top_k < 1:
        raise InvalidQueryError(f"top_k must be at least 1, got {top_k}")

    collection = open_existing_collection(store_dir, collection_name)
    query_embedder = resolve_embedder(collection, embedder)
    try:
        count = collection.count()
    except Exception as error:
        raise VectorStoreError(f"Could not read the vector store ({error})") from error
    if count == 0:
        return []

    where: Where | None = None
    if categories:
        one_of: dict[Literal["$in", "$nin"], list[MetadataValue]] = {"$in": list(categories)}
        where = {"category": one_of}
    queries: list[Sequence[float]] = [embed_question(text, query_embedder)]
    try:
        raw = collection.query(
            query_embeddings=queries,
            n_results=min(top_k, count),
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as error:
        raise VectorStoreError(
            f"Vector search failed ({type(error).__name__}: {error})"
        ) from error
    return to_results(raw)


def format_result(result: SearchResult) -> str:
    """One readable block per result for the command line."""
    heading = result.metadata.get("heading", "")
    return (
        f"{result.rank}. {result.chunk_id}  score={result.score:.3f}  "
        f"distance={result.distance:.3f}\n"
        f"   {result.metadata.get('title', '')} | {heading} | owner: "
        f"{result.metadata.get('owner', '')} | v{result.metadata.get('version', '')}\n"
        f"   {result.text}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Search policy chunks.")
    parser.add_argument("question")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--db-dir", type=Path, default=DEFAULT_VECTOR_DB_DIR)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        results = search(args.question, args.top_k, args.db_dir)
    except (InvalidQueryError, VectorStoreError, EmbeddingError) as error:
        sys.exit(f"Search failed: {error}")
    if not results:
        print("No chunks found.")
    for result in results:
        print(format_result(result))


if __name__ == "__main__":
    main()
