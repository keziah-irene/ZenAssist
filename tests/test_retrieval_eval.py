"""Tests for eval/retrieval_eval.py (offline, synthetic results)."""

import sys
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import retrieval_eval as re_eval
from golden_dataset import GoldenQuestion

from app.ingestion import VectorStoreError
from app.retrieval import SearchResult
from app.settings import RetrieverName


def question(
    sections: str = "1.1", kind: str = "Answerable", split: str = "dev"
) -> GoldenQuestion:
    """A question answered by the given POL-HR-001 sections."""
    doc_ids = "; ".join("POL-HR-001" for _ in sections.split("; "))
    return GoldenQuestion.model_validate(
        {"id": "Q1", "question": "Why?", "type": kind, "expected_answer": "Because",
         "expected_doc_id": doc_ids, "expected_section": sections, "source": "S", "split": split}
    )


def chunks(*clauses: str) -> list[SearchResult]:
    """Retrieved POL-HR-001 chunks in order; 'IT:1.1' is that section of another policy."""
    results = []
    for rank, clause in enumerate(clauses, start=1):
        doc_id = "POL-IT-002" if clause.startswith("IT:") else "POL-HR-001"
        section = clause.removeprefix("IT:")
        results.append(
            SearchResult(rank=rank, chunk_id=f"{doc_id}#{section}", text="Text.", doc_id=doc_id,
                         section=section, distance=0.4, score=0.6, metadata={})
        )
    return results


@pytest.mark.parametrize(
    ("expected", "retrieved", "hit", "precision", "reciprocal_rank"),
    [
        ("1.1", ["1.1", "2.1", "3.1", "4.1"], True, 0.25, 1.0),
        ("1.1", ["2.1", "3.1", "4.1", "1.1"], True, 0.25, 0.25),
        ("1.1", ["2.1", "3.1", "4.1", "5.1"], False, 0.0, 0.0),
        ("1.1", ["IT:1.1", "2.1", "1.1", "3.1"], True, 0.25, 1 / 3),  # same section, wrong policy
        ("1.1", ["2.1", "3.1", "4.1", "5.1", "1.1"], False, 0.0, 0.0),  # 5th is outside the top 4
        ("1.1", ["1.1"], True, 0.25, 1.0),  # still divided by k
        ("1.1", [], False, 0.0, 0.0),
        ("1.1; 2.1", ["3.1", "2.1", "1.1", "4.1"], True, 0.5, 0.5),
        ("1.1; 2.1", ["3.1", "2.1", "4.1", "5.1"], False, 0.25, 0.5),  # only one of two found
    ],
)
def test_scores_for_one_question(
    expected: str, retrieved: list[str], hit: bool, precision: float, reciprocal_rank: float
) -> None:
    outcome = re_eval.Outcome(question(expected), chunks(*retrieved))
    assert outcome.hit is hit
    assert outcome.precision == pytest.approx(precision)
    assert outcome.reciprocal_rank == pytest.approx(reciprocal_rank)


def test_metrics_are_averages_over_questions() -> None:
    outcomes = [
        re_eval.Outcome(question(), chunks("1.1", "2.1", "3.1", "4.1")),
        re_eval.Outcome(question(), chunks("2.1", "1.1", "3.1", "4.1")),
        re_eval.Outcome(question(), chunks("2.1", "3.1", "4.1", "5.1")),
        re_eval.Outcome(question("1.1; 2.1"), chunks("1.1", "2.1", "3.1", "4.1")),
    ]
    metrics = re_eval.calculate_metrics(outcomes)
    assert metrics.questions == 4
    assert metrics.hit == pytest.approx(3 / 4)
    assert metrics.precision == pytest.approx((0.25 + 0.25 + 0 + 0.5) / 4)
    assert metrics.best_precision == pytest.approx((0.25 * 3 + 0.5) / 4)
    assert metrics.mrr == pytest.approx((1 + 0.5 + 0 + 1) / 4)


def test_no_questions_is_an_error() -> None:
    with pytest.raises(ValueError, match="No questions"):
        re_eval.calculate_metrics([])


def test_questions_without_a_right_chunk_are_not_searched() -> None:
    asked: list[str] = []

    def retrieve(text: str) -> list[SearchResult]:
        asked.append(text)
        return chunks("1.1")

    questions = [
        question(),
        question(kind="Multi-step"),
        question("none", kind="Unanswerable"),
        question("none", kind="Tool lookup"),
    ]
    assert len(re_eval.evaluate(questions, retrieve)) == len(asked) == 2


@pytest.fixture
def fake_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Run main() with synthetic questions and results; reports go to tmp_path."""
    monkeypatch.setattr(re_eval, "load_dev_questions", lambda: [question()])
    monkeypatch.setattr(re_eval, "load_test_questions", lambda: [question(split="test")] * 2)
    for name in RetrieverName:
        monkeypatch.setitem(re_eval.RETRIEVERS, name, lambda _: chunks("2.1", "1.1"))
    monkeypatch.setattr(re_eval, "report_path", lambda s, r: tmp_path / f"{s}_{r}.md")
    return tmp_path


@pytest.mark.parametrize(
    ("argv", "report", "scored"),
    [
        ([], "dev_vector.md", 1),
        (["--retriever", "hybrid"], "dev_hybrid.md", 1),
        (["--split", "test"], "test_vector.md", 2),
    ],
)
def test_main_uses_dev_questions_unless_test_is_requested(
    fake_run: Path, capsys: pytest.CaptureFixture[str], argv: list[str], report: str, scored: int
) -> None:
    re_eval.main(argv)
    assert [path.name for path in fake_run.iterdir()] == [report]
    text = (fake_run / report).read_text(encoding="utf-8")
    assert f"| **All scored** | {scored} | 1.000 | 0.250 | 0.500 |" in text
    assert "POL-HR-001#2.1, **POL-HR-001#1.1**" in text
    assert "MRR:         0.500" in capsys.readouterr().out


def test_retrieval_failure_stops_without_a_report(
    fake_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_: Any) -> list[SearchResult]:
        raise VectorStoreError("no store")

    monkeypatch.setitem(re_eval.RETRIEVERS, RetrieverName.VECTOR, fail)
    with pytest.raises(SystemExit, match="report not written: no store"):
        re_eval.main([])
    assert list(fake_run.iterdir()) == []
