"""Tests for eval/day12_baseline_eval.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import day12_baseline_eval as be

from app.ingestion import VectorStoreError
from app.retrieval import SearchResult


def outcome(expected: list[str], retrieved: list[str]) -> be.Outcome:
    """An outcome whose chunks were retrieved in the given order."""
    chunks = [
        SearchResult(rank=rank, chunk_id=cid, text="Text.", doc_id="D", section="1.1",
                     distance=0.4, score=0.6, metadata={})
        for rank, cid in enumerate(retrieved, start=1)
    ]
    item = be.HardQuestion(id="H1", type="synonym", question="Why?", expected_chunks=expected)
    return be.Outcome(item, chunks)


FULL = outcome(["a", "b"], ["x", "b", "a", "y"])
PARTIAL = outcome(["a", "b"], ["a", "x", "y", "z"])
MISSED = outcome(["a"], ["w", "x", "y", "z"])


def test_hit_needs_every_expected_chunk() -> None:
    assert FULL.ranks == {"a": 3, "b": 2}
    assert [o.hit for o in (FULL, PARTIAL, MISSED)] == [True, False, False]
    assert [o.partial_hit for o in (FULL, PARTIAL, MISSED)] == [True, True, False]
    assert outcome(["a"], []).hit is False


def test_report_shows_rates_and_misses() -> None:
    report = be.build_report([FULL, PARTIAL, MISSED])

    assert "**hit@4:** 1 of 3 (33.3%)" in report
    assert "in the top 4 | 2 of 3 (66.7%) |" in report
    assert "| Expected chunks found | 3 of 5 (60.0%) |" in report
    assert "a (1), b (missed)" in report


def test_store_failure_exits_without_writing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str) -> list[SearchResult]:
        raise VectorStoreError("no store")

    monkeypatch.setattr(be, "retrieve_chunks", fail)
    monkeypatch.setattr(be, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no store"):
        be.main()
    assert not (tmp_path / "report.md").exists()
