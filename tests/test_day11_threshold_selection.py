"""Tests for experiments/day11_threshold_selection.py (offline, synthetic scores)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "experiments"))  # the script imports its neighbours

import day11_threshold_selection as ts

from app.ingestion import VectorStoreError
from app.models import Answer, Citation
from app.retrieval import SearchResult
from app.structured_output import StructuredOutputError, fallback_answer


def scored(qid: str, score: float, answerable: bool) -> ts.Scored:
    """A question whose best chunk has the given score."""
    chunk = SearchResult(
        rank=1, chunk_id="POL-HR-001#1.1", text="Text.", doc_id="POL-HR-001", section="1.1",
        distance=1 - score, score=score, metadata={},
    )
    expected = ("POL-HR-001#1.1",) if answerable else ()
    return ts.Scored(ts.Labelled(qid, f"Question {qid}?", expected), [chunk])


SCORED = [scored("A1", 0.31, True), scored("A2", 0.7, True),
          scored("U1", 0.1, False), scored("U2", 0.5, False)]


def test_threshold_is_highest_step_that_keeps_every_answerable_question() -> None:
    assert ts.choose_threshold(SCORED) == 0.30
    assert ts.rejected(SCORED, 0.30, answerable=False) == 1
    assert ts.rejected(SCORED, 0.35, answerable=True) == 1


def test_no_safe_threshold_gives_zero() -> None:
    assert ts.choose_threshold([scored("A1", 0.01, True)]) == 0.0


def test_questions_have_unique_text_and_both_labels() -> None:
    questions = ts.load_questions()

    assert len({q.question for q in questions}) == len(questions)
    assert {bool(q.expected) for q in questions} == {True, False}


def test_report_shows_selection_scores_and_live_mismatches() -> None:
    cited = Answer(
        answer="Made up.", citations=[Citation(doc_id="POL-HR-001", section="1.1")], confidence="high"
    )

    report = ts.build_report(SCORED, [cited, cited, fallback_answer(), cited])

    assert "| 0.30 (selected) | 0 of 2 | 1 of 2 |" in report
    assert "| Answerable | 2 | 2 | 0 |" in report
    assert "| Unanswerable | 2 | 1 | 1 |" in report
    assert "- U2: Question U2? (score 0.500, source retrieved: n/a) -> Made up." in report
    assert "Full pipeline" not in ts.build_report(SCORED)


def test_missing_store_exits_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str) -> list[SearchResult]:
        raise VectorStoreError("no store")

    monkeypatch.setattr(ts, "retrieve_chunks", fail)
    monkeypatch.setattr(ts, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no store"):
        ts.main([])
    assert not (tmp_path / "report.md").exists()


def test_failed_live_call_exits_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str, chunks: list[SearchResult], question_id: str) -> Answer:
        raise StructuredOutputError("Model call failed")

    monkeypatch.setattr(ts, "retrieve_chunks", lambda question: SCORED[0].chunks)
    monkeypatch.setattr(ts, "generate_answer", fail)
    monkeypatch.setattr(ts, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="report not written"):
        ts.main(["--live"])
    assert not (tmp_path / "report.md").exists()
