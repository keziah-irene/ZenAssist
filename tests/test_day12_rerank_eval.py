"""Tests for eval/day12_rerank_eval.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import day12_rerank_eval as re_eval
from day12_baseline_eval import HardQuestion

from app.reranking import RerankedResult, RerankingError

QUESTION = HardQuestion(id="H1", type="synonym", question="Why?", expected_chunks=["a"])


def retriever(*chunk_ids: str) -> re_eval.Retriever:
    """A retriever that always returns these chunks."""
    chunks = [
        RerankedResult(rank=rank, chunk_id=cid, text="Text.", doc_id="D", section="1.1",
                       distance=0.4, score=0.6, metadata={}, rrf_score=0.02, vector_rank=rank,
                       bm25_rank=None, hybrid_rank=7, rerank_score=-1.5)
        for rank, cid in enumerate(chunk_ids, start=1)
    ]
    return lambda question: chunks


def test_report_compares_every_retriever() -> None:
    runs = [
        re_eval.run("Vector only", retriever("b", "a"), [QUESTION], [QUESTION]),
        re_eval.run("Hybrid + re-rank", retriever("b"), [QUESTION], [QUESTION]),
    ]

    report = re_eval.build_report(runs)

    assert "Vector only 1 of 1 (100.0%); Hybrid + re-rank 0 of 1 (0.0%)" in report
    assert "| H1 | Why? | a (2) | a (missed) |" in report
    assert "| H1 | b (h7, -1.50) |" in report
    assert "- Hybrid + re-rank: Why? (expected a)" in report
    assert "- Vector only: Why?" not in report


def test_model_failure_exits_without_writing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str) -> list[RerankedResult]:
        raise RerankingError("no model")

    monkeypatch.setattr(re_eval, "retrieve_chunks", retriever("a"))
    monkeypatch.setattr(re_eval, "retrieve_chunks_hybrid", retriever("a"))
    monkeypatch.setattr(re_eval, "retrieve_chunks_reranked", fail)
    monkeypatch.setattr(re_eval, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no model"):
        re_eval.main()
    assert not (tmp_path / "report.md").exists()
