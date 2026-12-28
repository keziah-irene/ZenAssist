"""Tests for eval/day12_hybrid_eval.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import day12_hybrid_eval as he
from day12_baseline_eval import HardQuestion, Outcome

from app.hybrid_retrieval import HybridResult
from app.ingestion import VectorStoreError
from app.retrieval import SearchResult


def outcome(expected: list[str], retrieved: list[str]) -> Outcome:
    """An outcome whose chunks were retrieved in the given order."""
    chunks = [
        HybridResult(rank=rank, chunk_id=cid, text="Text.", doc_id="D", section="1.1",
                     distance=0.4, score=0.6, metadata={}, rrf_score=0.02, vector_rank=rank,
                     bm25_rank=None)
        for rank, cid in enumerate(retrieved, start=1)
    ]
    item = HardQuestion(id="H1", type="synonym", question="Why?", expected_chunks=expected)
    return Outcome(item, chunks)


HIT = outcome(["a"], ["a", "b"])
MISS = outcome(["a"], ["b", "c"])


def test_change_compares_the_two_retrievers() -> None:
    assert he.change(HIT, MISS) == "New miss"
    assert he.change(MISS, HIT) == "New hit"
    assert he.change(HIT, HIT) == "Hit in both"
    assert he.change(MISS, MISS) == "Miss in both"


def test_report_compares_both_retrievers() -> None:
    report = he.build_report([HIT], [MISS], [HIT], [HIT])

    assert "**hit@4:** 0 of 1 (0.0%); vector-only baseline 1 of 1 (100.0%)" in report
    assert "| H1 | Why? | a (1) | a (missed) | New miss |" in report
    assert "| H1 | b (v1, b-), c (v2, b-) |" in report


def test_regression_questions_are_all_answerable() -> None:
    questions = he.load_regression_questions()

    assert len(questions) == 34
    assert all(q.expected_chunks for q in questions)


def test_store_failure_exits_without_writing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str) -> list[SearchResult]:
        raise VectorStoreError("no store")

    monkeypatch.setattr(he, "retrieve_chunks", fail)
    monkeypatch.setattr(he, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no store"):
        he.main()
    assert not (tmp_path / "report.md").exists()
