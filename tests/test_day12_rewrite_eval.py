"""Tests for eval/day12_rewrite_eval.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import day12_rewrite_eval as we
from day12_baseline_eval import HardQuestion
from day12_rerank_eval import Retriever, run

from app.ingestion import VectorStoreError
from app.retrieval import SearchResult

QUESTION = HardQuestion(
    id="H1", type="synonym", question="cab to airport", expected_chunks=["a"]
)


def retriever(chunk_id: str, score: float) -> Retriever:
    """A retriever that always returns one chunk."""
    chunk = SearchResult(rank=1, chunk_id=chunk_id, text="Text.", doc_id="D", section="1.1",
                         distance=1 - score, score=score, metadata={})
    return lambda question: [chunk]


def test_report_shows_queries_ranks_and_threshold_rejections() -> None:
    runs = [
        run("Vector", retriever("a", 0.7), [QUESTION], [QUESTION]),
        run("Vector + rewrite", retriever("b", 0.3), [QUESTION], [QUESTION]),
    ]

    report = we.build_report(runs, [[True, False], [False, False]])

    assert "| H1 | taxi OR cab OR ground transportation airport |" in report
    assert "| H1 | a (1) | a (missed) |" in report
    assert "threshold (lower is better) | 0 of 2 | 2 of 2 |" in report
    assert "threshold (higher is better) | 1 of 2 | 2 of 2 |" in report


def test_store_failure_exits_without_writing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str) -> list[SearchResult]:
        raise VectorStoreError("no store")

    monkeypatch.setattr(we, "RETRIEVERS", {"Vector": fail})
    monkeypatch.setattr(we, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no store"):
        we.main()
    assert not (tmp_path / "report.md").exists()
