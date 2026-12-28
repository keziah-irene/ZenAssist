"""Tests for eval/retrieval_comparison.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import retrieval_comparison as rc
from golden_dataset import GoldenQuestion

from app.reranking import RerankingError
from app.retrieval import SearchResult
from app.settings import RetrieverName


def question(qid: str, sections: str, kind: str = "Answerable") -> GoldenQuestion:
    doc_ids = "; ".join("POL-HR-001" for _ in sections.split("; "))
    return GoldenQuestion.model_validate(
        {"id": qid, "question": f"{qid}?", "type": kind, "expected_answer": "A",
         "expected_doc_id": doc_ids, "expected_section": sections, "source": "S", "split": "test"}
    )


def chunks(*sections: str) -> list[SearchResult]:
    return [
        SearchResult(rank=rank, chunk_id=f"POL-HR-001#{section}", text="Text.",
                     doc_id="POL-HR-001", section=section, distance=0.4, score=0.6, metadata={})
        for rank, section in enumerate(sections, start=1)
    ]


QUESTIONS = [
    question("Q1", "1.1"),
    question("Q2", "1.1; 2.1", "Multi-step"),
    question("Q3", "none", "Unanswerable"),
]


@pytest.fixture
def fake_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Baseline finds clause 1.1 second and misses 2.1; improved finds both, 1.1 first."""
    monkeypatch.setattr(rc, "load_test_questions", lambda: QUESTIONS)
    monkeypatch.setattr(rc, "load_dev_questions", lambda: QUESTIONS[:1])
    monkeypatch.setitem(rc.RETRIEVERS, rc.BASELINE, lambda _: chunks("3.1", "1.1"))
    monkeypatch.setitem(rc.RETRIEVERS, rc.IMPROVED, lambda _: chunks("1.1", "2.1"))
    monkeypatch.setattr(rc, "report_path", lambda split: tmp_path / f"{split}.md")
    return tmp_path


def test_compares_day11_vector_search_with_day12_reranking() -> None:
    assert (rc.BASELINE, rc.IMPROVED) == (RetrieverName.VECTOR, RetrieverName.RERANK)


def test_test_split_report(fake_run: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc.main(["--split", "test"])
    text = (fake_run / "test.md").read_text(encoding="utf-8")
    table = (
        "Retrieval eval (test split, n=3, 2 scored)\n\n"
        "| Metric | Baseline | Improved |\n|---|---:|---:|\n"
        "| hit@4 | 0.50 | 1.00 |\n| MRR | 0.50 | 1.00 |\n| precision@4 | 0.25 | 0.38 |"
    )
    assert table in text
    assert table in capsys.readouterr().out
    assert (
        "| Q2 | Q2? | POL-HR-001 1.1: 2, POL-HR-001 2.1: missed | No | 0.50 | 0.25 "
        "| POL-HR-001 1.1: 1, POL-HR-001 2.1: 2 | Yes | 1.00 | 0.50 |"
    ) in text
    assert "| Q3 |" not in text


def test_dev_questions_are_the_default(fake_run: Path) -> None:
    rc.main([])
    assert [path.name for path in fake_run.iterdir()] == ["dev.md"]


def test_failure_stops_without_a_report(fake_run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: str) -> list[SearchResult]:
        raise RerankingError("no model")

    monkeypatch.setitem(rc.RETRIEVERS, rc.IMPROVED, fail)
    with pytest.raises(SystemExit, match="report not written: no model"):
        rc.main(["--split", "test"])
    assert list(fake_run.iterdir()) == []
