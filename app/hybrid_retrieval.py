"""Day 12 hybrid retrieval: vector search + BM25 keyword search, combined with RRF.

    score(chunk) = sum over rankings of 1 / (60 + rank)

The vector ranking comes from app/retrieval.py. BM25 ranks the same stored chunks by the
words they share with the question. RRF uses only the ranks, so cosine similarities and
BM25 scores never have to be put on one scale.

Run:  python -m app.hybrid_retrieval "How many sick days do I get?"
"""

import argparse
import math
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic import Field

from app.ingestion import (
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_VECTOR_DB_DIR,
    Embedder,
    EmbeddingError,
    VectorStoreError,
)
from app.rag import RAG_TOP_K
from app.retrieval import InvalidQueryError, SearchResult, get_embedder, search

RRF_K = 60
# Usual BM25 defaults: K1 limits the effect of repeated words, B adjusts for text length.
BM25_K1 = 1.5
BM25_B = 0.75
# search() caps top_k at the number of stored chunks, so this ranks all of them.
ALL_CHUNKS = sys.maxsize

TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)*|[a-z0-9]+")
# "doctor's" -> "doctor"; otherwise a stray "s" would match every other possessive.
POSSESSIVE_RE = re.compile(r"['\u2019]s\b")
# Words that say nothing about the topic but are in most questions.
STOPWORDS = frozenset(
    {
        "a", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by", "can", "do",
        "does", "for", "from", "had", "has", "have", "how", "i", "if", "in", "into", "is",
        "it", "its", "me", "must", "my", "of", "on", "or", "our", "should", "so", "than",
        "that", "the", "their", "them", "then", "there", "they", "this", "to", "up", "was",
        "we", "were", "what", "when", "where", "which", "who", "will", "with", "would", "you",
        "your",
    }
)


class HybridResult(SearchResult):
    """A retrieved chunk with its fused rank.

    `rank` is the fused rank. `score` is still cosine similarity, because the abstention
    threshold (MIN_RETRIEVAL_SCORE) is defined on it; the fused score is `rrf_score`.
    """

    rrf_score: float = Field(description="Sum over rankings of 1 / (60 + rank)")
    vector_rank: int = Field(ge=1)
    bm25_rank: int | None = Field(description="None if no word is shared with the question")


def tokenize(text: str) -> list[str]:
    """Lowercase words and numbers without stopwords; '4,500' stays one token."""
    words = TOKEN_RE.findall(POSSESSIVE_RE.sub("", text.lower()))
    return [word for word in words if word not in STOPWORDS]


def keyword_text(chunk: SearchResult) -> str:
    """Text searched by BM25: title, doc_id, heading and clause, as in embedding_input()."""
    title = chunk.metadata.get("title", "")
    heading = chunk.metadata.get("heading", "")
    return f"{title} {chunk.doc_id} {heading} {chunk.text}"


def bm25_scores(question: str, documents: Mapping[str, str]) -> dict[str, float]:
    """BM25 score of each document (ID -> text) that shares a word with the question."""
    counts = {doc_id: Counter(tokenize(text)) for doc_id, text in documents.items()}
    lengths = {doc_id: count.total() for doc_id, count in counts.items()}
    total_length = sum(lengths.values())
    if not total_length:
        return {}
    average_length = total_length / len(documents)
    scores: dict[str, float] = {}
    for term in sorted(set(tokenize(question))):
        matching = [doc_id for doc_id, count in counts.items() if count[term]]
        idf = math.log(1 + (len(documents) - len(matching) + 0.5) / (len(matching) + 0.5))
        for doc_id in matching:
            frequency = counts[doc_id][term]
            length_factor = 1 - BM25_B + BM25_B * lengths[doc_id] / average_length
            weight = frequency * (BM25_K1 + 1) / (frequency + BM25_K1 * length_factor)
            scores[doc_id] = scores.get(doc_id, 0.0) + idf * weight
    return scores


def bm25_ranking(question: str, documents: Mapping[str, str]) -> list[str]:
    """Matching document IDs, best first (ties by ID)."""
    scores = bm25_scores(question, documents)
    return sorted(scores, key=lambda doc_id: (-scores[doc_id], doc_id))


def reciprocal_rank_fusion(rankings: Sequence[Sequence[str]]) -> dict[str, float]:
    """RRF score per ID: the sum over rankings of 1 / (RRF_K + rank), rank starting at 1.

    An ID that is missing from a ranking gets nothing from that ranking.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return scores


def fuse(question: str, vector_results: Sequence[SearchResult], top_k: int) -> list[HybridResult]:
    """Rank `vector_results` (all chunks) with BM25 too and return the best `top_k` by RRF.

    Ties go to the chunk that vector search ranked higher.
    """
    keywords = bm25_ranking(question, {c.chunk_id: keyword_text(c) for c in vector_results})
    keyword_ranks = {chunk_id: rank for rank, chunk_id in enumerate(keywords, start=1)}
    fused = reciprocal_rank_fusion([[c.chunk_id for c in vector_results], keywords])
    best = sorted(vector_results, key=lambda c: (-fused[c.chunk_id], c.rank))[:top_k]
    return [
        HybridResult(
            **chunk.model_dump(exclude={"rank"}),
            rank=rank,
            rrf_score=fused[chunk.chunk_id],
            vector_rank=chunk.rank,
            bm25_rank=keyword_ranks.get(chunk.chunk_id),
        )
        for rank, chunk in enumerate(best, start=1)
    ]


def retrieve_chunks_hybrid(
    question: str,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    top_k: int = RAG_TOP_K,
) -> list[HybridResult]:
    """Return the `top_k` chunks with the best fused rank, best first.

    Takes the same arguments and raises the same errors as app.rag.retrieve_chunks().
    """
    if top_k < 1:
        raise InvalidQueryError(f"top_k must be at least 1, got {top_k}")
    vector_results = search(
        question,
        top_k=ALL_CHUNKS,
        store_dir=store_dir,
        embedder=embedder or get_embedder(DEFAULT_EMBEDDING_MODEL),
    )
    return fuse(question, vector_results, top_k)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Hybrid (vector + BM25) policy search.")
    parser.add_argument("question")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        results = retrieve_chunks_hybrid(args.question)
    except (InvalidQueryError, VectorStoreError, EmbeddingError) as error:
        sys.exit(f"Search failed: {error}")
    for r in results:
        print(
            f"{r.rank}. {r.chunk_id}  rrf={r.rrf_score:.4f}  vector rank={r.vector_rank}  "
            f"bm25 rank={r.bm25_rank or '-'}  cosine={r.score:.3f}\n   {r.text}"
        )


if __name__ == "__main__":
    main()
