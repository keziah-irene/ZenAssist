"""Tests for app/reranking.py (offline: synthetic chunks, fake models)."""

from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from app import reranking as rr
from app.hybrid_retrieval import HybridResult
from app.retrieval import InvalidQueryError, VectorStoreNotFoundError


class FakeReranker:
    """Returns fixed scores and records what it was asked."""

    def __init__(self, scores: Sequence[float]) -> None:
        self.scores = scores
        self.calls: list[tuple[str, list[str]]] = []

    def score(self, question: str, texts: Sequence[str]) -> Sequence[float]:
        self.calls.append((question, list(texts)))
        return self.scores


def candidate(rank: int, **metadata: str) -> HybridResult:
    """A hybrid result whose ID shows its hybrid rank."""
    return HybridResult(
        rank=rank, chunk_id=f"c{rank}", text=f"Clause {rank}.", doc_id="POL-TEST-001",
        section="1.1", distance=0.4, score=0.6, metadata=dict(metadata), rrf_score=0.02,
        vector_rank=rank, bm25_rank=None,
    )


def test_rerank_orders_by_score_and_keeps_the_other_scores() -> None:
    top = rr.rerank("q", [candidate(n) for n in (1, 2, 3)], FakeReranker([-1, 5, 2]), top_k=2)

    assert [(c.chunk_id, c.rank, c.hybrid_rank) for c in top] == [("c2", 1, 2), ("c3", 2, 3)]
    assert top[0].rerank_score == 5
    assert top[0].score == pytest.approx(0.6)  # still cosine: the threshold depends on it


def test_ties_keep_the_hybrid_order() -> None:
    top = rr.rerank("q", [candidate(n) for n in (1, 2, 3)], FakeReranker([1, 1, 1]), top_k=3)

    assert [c.chunk_id for c in top] == ["c1", "c2", "c3"]


def test_no_candidates_does_not_call_the_model() -> None:
    model = FakeReranker([])

    assert rr.rerank("q", [], model, top_k=4) == []
    assert model.calls == []


@pytest.mark.parametrize("scores", [[1.0], [1.0, float("nan")]])
def test_bad_scores_raise(scores: list[float]) -> None:
    with pytest.raises(rr.RerankingError, match="2 finite scores"):
        rr.rerank("q", [candidate(1), candidate(2)], FakeReranker(scores), top_k=2)


def test_rerank_text_adds_title_and_heading() -> None:
    with_context = candidate(1, title="Leave Policy", heading="2. Sick Leave")

    assert rr.rerank_text(with_context) == "Leave Policy, 2. Sick Leave: Clause 1."
    assert rr.rerank_text(candidate(1)) == "Clause 1."


def test_pipeline_reranks_the_top_10_hybrid_results(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[int] = []

    def fake_hybrid(*args: Any, top_k: int, **options: bool) -> list[HybridResult]:
        asked.append(top_k)
        return [candidate(n) for n in range(1, top_k + 1)]

    monkeypatch.setattr(rr, "retrieve_chunks_hybrid", fake_hybrid)
    model = FakeReranker(range(10))  # the last candidate scores best

    top = rr.retrieve_chunks_reranked("  visa rules  ", reranker=model)

    assert asked == [10]
    assert model.calls[0][0] == "visa rules"
    assert len(model.calls[0][1]) == 10
    assert [c.chunk_id for c in top] == ["c10", "c9", "c8", "c7"]


def test_bad_input_and_missing_store_raise(tmp_path: Path) -> None:
    for top_k in (0, 11):
        with pytest.raises(InvalidQueryError, match="top_k"):
            rr.retrieve_chunks_reranked("visa", tmp_path, top_k=top_k)
    with pytest.raises(VectorStoreNotFoundError):
        rr.retrieve_chunks_reranked("visa", tmp_path / "missing", reranker=FakeReranker([]))


def test_cross_encoder_sends_pairs_and_reads_first_column() -> None:
    seen: dict[str, Any] = {}

    def encode_batch(pairs: list[tuple[str, str]]) -> list[SimpleNamespace]:
        seen["pairs"] = pairs
        return [SimpleNamespace(ids=[1, 2], attention_mask=[1, 1], type_ids=[0, 1]) for _ in pairs]

    def run(_: None, inputs: dict[str, Any]) -> list[Any]:
        seen["types"] = inputs["token_type_ids"].tolist()
        return [np.array([[0.5], [-2.0]])]

    model = rr.CrossEncoderReranker()
    model._loaded = (SimpleNamespace(encode_batch=encode_batch), SimpleNamespace(run=run))

    assert model.score("q", ["a", "b"]) == [0.5, -2.0]
    assert seen == {"pairs": [("q", "a"), ("q", "b")], "types": [[0, 1], [0, 1]]}


def test_model_failures_are_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("offline")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fail)
    with pytest.raises(rr.RerankingError, match="Could not load re-ranking model.*offline"):
        rr.CrossEncoderReranker().score("q", ["a"])

    broken = rr.CrossEncoderReranker()
    broken._loaded = (SimpleNamespace(encode_batch=fail), None)
    with pytest.raises(rr.RerankingError, match="Re-ranking failed.*offline"):
        broken.score("q", ["a"])
