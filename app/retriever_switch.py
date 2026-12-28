"""Day 12 config switch: choose the retriever behind /ask with the RETRIEVER setting.

    RETRIEVER=vector   vector search only (default; best in docs/day12_comparison.md)
    RETRIEVER=hybrid   vector + BM25, combined with RRF
    RETRIEVER=rerank   hybrid top 10, re-ranked by a local cross-encoder
    RETRIEVER=rewrite  vector search with abbreviations and synonyms expanded
    RETRIEVER=filter   vector search within the question's category, if it is obvious

Set it in the environment or .env and restart the app. Every retriever returns cosine
similarity as `score`, so the abstention threshold works the same with each of them.
"""

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from app.hybrid_retrieval import retrieve_chunks_hybrid
from app.ingestion import DEFAULT_VECTOR_DB_DIR, Embedder
from app.rag import retrieve_chunks
from app.reranking import retrieve_chunks_reranked
from app.retrieval import SearchResult
from app.settings import RetrieverName, get_retrieval_settings

RETRIEVERS: dict[RetrieverName, Callable[..., Sequence[SearchResult]]] = {
    RetrieverName.VECTOR: retrieve_chunks,
    RetrieverName.HYBRID: retrieve_chunks_hybrid,
    RetrieverName.RERANK: retrieve_chunks_reranked,
    RetrieverName.REWRITE: partial(retrieve_chunks, rewrite=True),
    RetrieverName.FILTER: partial(retrieve_chunks, filter_category=True),
}


def retrieve_configured(
    question: str,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
) -> list[SearchResult]:
    """Return the top chunks for `question` from the retriever chosen by RETRIEVER.

    Raises the chosen retriever's errors: those of app.retrieval.search(), plus
    RerankingError for 'rerank'.
    """
    retrieve = RETRIEVERS[get_retrieval_settings().retriever]
    return list(retrieve(question, store_dir, embedder))
