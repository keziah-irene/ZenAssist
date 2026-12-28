"""Tests for eval/day12_filter_eval.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import day12_filter_eval as fe
from day12_baseline_eval import HardQuestion
from day12_rerank_eval import run

from app.ingestion import VectorStoreError
from app.retrieval import SearchResult


def question(text: str, *expected: str) -> HardQuestion:
    return HardQuestion(id="H1", type="synonym", question=text, expected_chunks=list(expected))


def test_filter_rows_show_hidden_chunks() -> None:
    rows = fe.filter_rows([
        question("hotel limit", "POL-FIN-001#3.2"),
        question("hotel limit", "POL-HR-001#1.1"),
        question("phishing", "POL-SEC-001#1.1"),
        question("what now", "POL-HR-001#1.1"),
    ])

    assert [row[2:] for row in rows] == [
        ["Finance", "none"], ["Finance", "POL-HR-001#1.1"], ["IT", "none"], ["no filter", "none"],
    ]


def test_report_shows_results_and_wrong_filters() -> None:
    item = question("hotel limit", "POL-HR-001#1.1")
    runs = [run("Vector", lambda _: [], [item], [item])]

    report = fe.build_report(runs, [[False]])

    assert "| Vector | 0 of 1 (0.0%) |" in report
    assert "- Hard questions: filter applied to 1 of 1, hid an expected chunk in 1" in report
    assert "- hotel limit (Finance; hidden: POL-HR-001#1.1)" in report


def test_store_failure_exits_without_writing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(question: str) -> list[SearchResult]:
        raise VectorStoreError("no store")

    monkeypatch.setattr(fe, "RETRIEVERS", {"Vector": fail})
    monkeypatch.setattr(fe, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no store"):
        fe.main()
    assert not (tmp_path / "report.md").exists()
