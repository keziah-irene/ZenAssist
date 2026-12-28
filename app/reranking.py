"""Day 12 re-ranking: hybrid search finds 10 candidates, a cross-encoder puts them in order.

    question -> hybrid search (vector + BM25, RRF) -> top 10 -> cross-encoder -> top 4

Hybrid search compares the question with each chunk through separate vectors or shared
words. A cross-encoder reads the question and one chunk together, which judges relevance
better but is too slow for every chunk, so it only sees the candidates. The model runs
locally; no text leaves the machine.

Run:  python -m app.reranking "How many sick days do I get?"
"""

import argparse
import math
import sys
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from pydantic import Field

from app.hybrid_retrieval import HybridResult, retrieve_chunks_hybrid
from app.ingestion import (
    DEFAULT_VECTOR_DB_DIR,
    Embedder,
    EmbeddingError,
    VectorStoreError,
)
from app.rag import RAG_TOP_K
from app.retrieval import InvalidQueryError, SearchResult, clean_question

RERANK_CANDIDATES = 10
# Small English cross-encoder (91 MB, Apache-2.0), run with onnxruntime. Downloaded from
# Hugging Face on first use and cached; the revision is fixed so results are repeatable.
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANK_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
RERANK_MAX_TOKENS = 512


class RerankingError(Exception):
    """The re-ranking model could not be loaded or returned unusable scores."""


class RerankedResult(HybridResult):
    """A hybrid result after re-ranking.

    `rank` is the final rank. `score` is still cosine similarity, because the abstention
    threshold is defined on it; the cross-encoder's score is `rerank_score`.
    """

    hybrid_rank: int = Field(ge=1, description="Rank before re-ranking")
    rerank_score: float = Field(description="Cross-encoder output, unbounded; higher is better")


class Reranker(Protocol):
    """Scores how well each text answers the question."""

    def score(self, question: str, texts: Sequence[str]) -> Sequence[float]: ...


class CrossEncoderReranker:
    """Reranker for RERANK_MODEL using onnxruntime, loaded on first use."""

    def __init__(self) -> None:
        self._loaded: tuple[Any, Any] | None = None

    def _load(self) -> tuple[Any, Any]:
        """Load (tokenizer, session) once, raising RerankingError if they cannot be loaded."""
        if self._loaded is None:
            try:
                from huggingface_hub import hf_hub_download
                from onnxruntime import InferenceSession  # type: ignore[import-untyped]
                from tokenizers import Tokenizer

                tokenizer_file, model_file = (
                    hf_hub_download(RERANK_MODEL, name, revision=RERANK_REVISION)
                    for name in ("tokenizer.json", "onnx/model.onnx")
                )
                tokenizer = Tokenizer.from_file(tokenizer_file)
                tokenizer.enable_truncation(RERANK_MAX_TOKENS)
                tokenizer.enable_padding()
                session = InferenceSession(model_file, providers=["CPUExecutionProvider"])
                self._loaded = tokenizer, session
            except Exception as error:
                raise RerankingError(
                    f"Could not load re-ranking model '{RERANK_MODEL}' "
                    f"({type(error).__name__}: {error}). The first run needs internet "
                    "access to download it from Hugging Face."
                ) from error
        return self._loaded

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        """Return one relevance score per text."""
        tokenizer, session = self._load()
        try:
            encoded = tokenizer.encode_batch([(question, text) for text in texts])
            output = session.run(
                None,
                {
                    "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                    "attention_mask": np.array(
                        [e.attention_mask for e in encoded], dtype=np.int64
                    ),
                    "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
                },
            )[0]
            scores: list[float] = output[:, 0].tolist()
        except Exception as error:
            raise RerankingError(
                f"Re-ranking failed ({type(error).__name__}: {error})"
            ) from error
        return scores


@lru_cache(maxsize=1)
def get_reranker() -> Reranker:
    """The default re-ranker, created once per process (loading is slow)."""
    return CrossEncoderReranker()


def rerank_text(chunk: SearchResult) -> str:
    """Text the cross-encoder reads: policy title and heading for context, then the clause."""
    context = ", ".join(
        str(chunk.metadata[key]) for key in ("title", "heading") if chunk.metadata.get(key)
    )
    return f"{context}: {chunk.text}" if context else chunk.text


def rerank(
    question: str, candidates: Sequence[HybridResult], reranker: Reranker, top_k: int
) -> list[RerankedResult]:
    """Order `candidates` by re-ranker score and return the best `top_k`.

    Ties keep the hybrid order. Raises RerankingError for missing or non-finite scores.
    """
    if not candidates:
        return []
    scores = reranker.score(question, [rerank_text(chunk) for chunk in candidates])
    if len(scores) != len(candidates) or not all(math.isfinite(score) for score in scores):
        raise RerankingError(f"Expected {len(candidates)} finite scores from the re-ranker")
    ordered = sorted(
        zip(candidates, scores, strict=True), key=lambda pair: (-pair[1], pair[0].rank)
    )
    return [
        RerankedResult(
            **chunk.model_dump(exclude={"rank"}),
            rank=rank,
            hybrid_rank=chunk.rank,
            rerank_score=score,
        )
        for rank, (chunk, score) in enumerate(ordered[:top_k], start=1)
    ]


def retrieve_chunks_reranked(
    question: str,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    top_k: int = RAG_TOP_K,
    rewrite: bool = False,
    filter_category: bool = False,
) -> list[RerankedResult]:
    """Re-rank the top RERANK_CANDIDATES hybrid results and return the best `top_k`.

    With `rewrite`, the candidates are found with the rewritten query; the re-ranker still
    reads the original question. With `filter_category`, candidates come only from the
    question's category if it is obvious. Raises the same errors as
    retrieve_chunks_hybrid(), plus RerankingError.
    """
    if not 1 <= top_k <= RERANK_CANDIDATES:
        raise InvalidQueryError(f"top_k must be 1 to {RERANK_CANDIDATES}, got {top_k}")
    candidates = retrieve_chunks_hybrid(
        question,
        store_dir,
        embedder,
        top_k=RERANK_CANDIDATES,
        rewrite=rewrite,
        filter_category=filter_category,
    )
    return rerank(clean_question(question), candidates, reranker or get_reranker(), top_k)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Hybrid policy search with re-ranking.")
    parser.add_argument("question")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        results = retrieve_chunks_reranked(args.question)
    except (InvalidQueryError, VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Search failed: {error}")
    for r in results:
        print(
            f"{r.rank}. {r.chunk_id}  rerank={r.rerank_score:.3f}  "
            f"hybrid rank={r.hybrid_rank}  cosine={r.score:.3f}\n   {r.text}"
        )


if __name__ == "__main__":
    main()
