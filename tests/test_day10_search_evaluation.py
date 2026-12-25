"""Tests for experiments/day10_search_evaluation.py. Search runs on a temporary store."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.ingestion import ingest_policies
from app.retrieval import SearchResult

SCRIPT = PROJECT_ROOT / "experiments" / "day10_search_evaluation.py"


@pytest.fixture
def ev() -> ModuleType:
    spec = importlib.util.spec_from_file_location("day10_search_evaluation", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["day10_search_evaluation"] = module
    spec.loader.exec_module(module)
    return module


class WordEmbedder:
    """Offline embedder: counts of a few policy words, plus a constant dimension."""

    model_name = "word-model"
    WORDS = ("annual", "carry", "home", "password", "laptop", "stolen", "medical", "paternity",
             "flight", "booking", "information security")

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        return [[float(t.lower().count(w)) for w in self.WORDS] + [0.1] for t in texts]


def result(rank: int, chunk_id: str) -> SearchResult:
    doc_id, section = chunk_id.split("#")
    return SearchResult(rank=rank, chunk_id=chunk_id, text="Text | with pipe", doc_id=doc_id,
                        section=section, distance=0.1 * rank, score=1 - 0.1 * rank, metadata={})


# ---------- Reading and selecting questions ----------


def test_reads_day6_questions_without_answers(ev: ModuleType) -> None:
    questions = ev.read_question_table(ev.DAY6_QUESTIONS)

    assert [q.qid for q in questions] == ["Q1", "Q2", "Q3", "Q4", "Q5"]
    assert questions[0].question == "How many days of annual leave do I get at ZenCorp?"
    assert questions[0].source == "POL-HR-001 Leave Policy, §1 Annual Leave, 1.1"
    assert not hasattr(questions[0], "answer")


def test_selects_8_questions_topping_up_from_day7(ev: ModuleType) -> None:
    questions = ev.select_questions(
        ev.read_question_table(ev.DAY6_QUESTIONS), ev.read_question_table(ev.DAY7_QUESTIONS)
    )

    assert [q.label for q in questions] == [
        "Day 6 Q1", "Day 6 Q2", "Day 6 Q3", "Day 6 Q4", "Day 6 Q5",
        "Day 7 Q3", "Day 7 Q4", "Day 7 Q7",
    ]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("POL-HR-001 Leave Policy, §1 Annual Leave, 1.1", ["POL-HR-001#1.1"]),
        ("POL-HR-001 1.2", ["POL-HR-001#1.2"]),
        (
            (
                "POL-IT-001 Acceptable Use Policy, §4 Lost Devices, 4.1; "
                "POL-SEC-001 Incident Reporting Policy, §2 How to Report, 2.1"
            ),
            ["POL-IT-001#4.1", "POL-SEC-001#2.1"],
        ),
        ("No policy here", []),
    ],
)
def test_expected_chunk_ids(ev: ModuleType, source: str, expected: list[str]) -> None:
    assert ev.expected_chunk_ids(source) == expected


def test_missing_table_raises(ev: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "q.md"
    path.write_text("# No table\n", encoding="utf-8")

    with pytest.raises(ValueError, match="No table with Question and Source"):
        ev.read_question_table(path)


# ---------- Report ----------


def test_expected_rank(ev: ModuleType) -> None:
    question = ev.EvalQuestion("Q1", "q?", "POL-HR-001 1.1", "day6_policy_questions.md")

    assert ev.expected_rank(question, [result(1, "POL-X-001#1.1"), result(2, "POL-HR-001#1.1")]) == "2"
    assert ev.expected_rank(question, [result(1, "POL-X-001#1.1")]) == "not in top 1"
    assert ev.expected_rank(question, []) == "no results"


def test_report_has_empty_review_columns_and_escaped_text(ev: ModuleType) -> None:
    question = ev.EvalQuestion("Q1", "Leave?", "POL-HR-001 1.1", "day6_policy_questions.md")
    results = [result(1, "POL-HR-001#1.1"), result(2, "POL-HR-001#1.2"), result(3, "POL-HR-001#2.1")]

    report = ev.build_report([ev.QuestionResult(question, results)], "some-model", 3)

    assert "Correct**, **Partially correct**, **Incorrect" in report
    assert "| 1 | Day 6 Q1 | Leave? | POL-HR-001#1.1 | POL-HR-001#1.1 (0.900)" in report
    assert "| 1 |  |" in report  # summary: expected rank 1, review empty
    assert "| 1 | POL-HR-001#1.1 | POL-HR-001 | 1.1 | 0.900 | 0.100 | Text \\| with pipe |  |" in report
    assert "`some-model`" in report


# ---------- End to end ----------


def test_main_writes_review_for_8_questions(
    ev: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = tmp_path / "db"
    ingest_policies(store_dir=store, embedder=WordEmbedder())
    monkeypatch.setattr("app.retrieval.get_embedder", lambda name: WordEmbedder())
    output = tmp_path / "review.md"

    assert ev.main(output_path=output, store_dir=store) == 0

    report = output.read_text(encoding="utf-8")
    assert report.count("\n### ") == 8
    assert "`word-model`" in report
    assert report.count("|  |") == 8 + 8 * 3  # every Review cell is empty


def test_main_without_store_fails_and_writes_nothing(
    ev: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "review.md"

    assert ev.main(output_path=output, store_dir=tmp_path / "missing") == 1

    assert not output.exists()
    assert "No vector database found" in capsys.readouterr().err
