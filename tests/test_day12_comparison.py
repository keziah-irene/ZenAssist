"""Tests for eval/day12_comparison.py (offline, synthetic results)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "eval"))

import day12_comparison as dc
from day12_baseline_eval import HardQuestion, Outcome, load_questions

from app.ingestion import VectorStoreError
from app.retrieval import SearchResult


def question(qid: str) -> HardQuestion:
    return HardQuestion(id=qid, type="synonym", question=f"{qid}?", expected_chunks=["a"])


def result(name: str, found: str, seconds: list[float]) -> dc.VariantResult:
    """A variant that returned one chunk for H1 and H14."""
    chunk = SearchResult(rank=1, chunk_id=found, text="Text.", doc_id="D", section="1.1",
                         distance=0.4, score=0.6, metadata={})
    outcomes = [Outcome(question(qid), [chunk]) for qid in ("H1", "H14")]
    return dc.VariantResult(name, outcomes, outcomes, seconds)


def test_report_has_table_decision_and_failures() -> None:
    report = dc.build_report([
        result("Vector only", "x", [0.1, 0.2, 0.6]),
        result("Hybrid + re-rank", "a", [0.2]),
    ])

    assert "| Variant | hit@4 | Average latency |" in report
    assert "| **Vector only** | 0/2 (0%) | 0.300 s |" in report
    assert "| Hybrid + re-rank | 2/2 (100%) | 0.200 s |" in report
    assert "| 0.200 s |" in report
    assert "## Decision: Vector only" in report
    assert f"| **Vector only** | H14 | a (missed) | {dc.H14_REASON} |" in report
    assert "| **Vector only** | H1 | a (missed) | New failure: not analysed yet |" in report


def test_every_variant_is_timed_equally_and_takes_turns_going_first() -> None:
    calls: list[str] = []

    def variant(name: str) -> dc.Retriever:
        def retrieve(_: str) -> list[SearchResult]:
            calls.append(name)
            return []

        return retrieve

    seconds = dc.time_variants(
        {"a": variant("a"), "b": variant("b")}, [question("H1"), question("H2")], rounds=2
    )

    assert {name: len(times) for name, times in seconds.items()} == {"a": 4, "b": 4}
    assert calls[:2] == ["a", "b"]  # untimed warm-up
    assert calls[2:] == ["a", "b", "b", "a", "b", "a", "a", "b"]


def test_chosen_variant_and_reasons_refer_to_real_names() -> None:
    ids = {q.id for q in load_questions()}

    assert dc.CHOSEN in dc.VARIANTS
    assert {name for name, _ in dc.REASONS} <= set(dc.VARIANTS)
    assert {qid for _, qid in dc.REASONS} <= ids


@pytest.mark.parametrize(("chosen_finds", "fails"), [("a", False), ("x", True)])
def test_main_fails_if_the_choice_is_no_longer_best(
    chosen_finds: str, fails: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    results = [result(dc.CHOSEN, chosen_finds, [0.1]), result("Hybrid + re-rank", "a", [0.1])]
    monkeypatch.setattr(dc, "measure", lambda _: results)
    monkeypatch.setattr(dc, "OUTPUT_PATH", tmp_path / "report.md")

    if fails:
        with pytest.raises(SystemExit, match="no longer has the best"):
            dc.main()
    else:
        dc.main()
    assert (tmp_path / "report.md").exists()


def test_store_failure_exits_without_writing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(_: object) -> list[dc.VariantResult]:
        raise VectorStoreError("no store")

    monkeypatch.setattr(dc, "measure", fail)
    monkeypatch.setattr(dc, "OUTPUT_PATH", tmp_path / "report.md")

    with pytest.raises(SystemExit, match="no store"):
        dc.main()
    assert not (tmp_path / "report.md").exists()
