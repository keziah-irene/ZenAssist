"""Tests for eval/faithfulness_before_after.py (offline)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from faithfulness_before_after import build_report
from faithfulness_eval import Record, Verdict


def record(question_id: str, answer: str, judged: bool = True, abstained: bool = False) -> Record:
    verdict = Verdict(question_id=question_id, faithful=True, unsupported_claims=[], reason="ok")
    return Record(
        question_id=question_id, question="Q?", split="dev", answer=answer,
        abstained=abstained, verdict=verdict if judged else None,
    )


def test_report_counts_and_shows_the_failed_question() -> None:
    before = [record("Q1", "18 days."), record("Q14", "Not found", abstained=True)]
    after = [record("Q1", "18 days.", judged=False), record("Q14", "Finance Operations")]
    report = build_report(before, after)
    assert "| Faithful | 2 | 1 |" in report
    assert "| Answered | 1 | 2 |" in report
    assert "| Q14 | Q? | Not found | faithful | Finance Operations | faithful |" in report
    assert "- **Q1:** faithful -> not_judged" in report
    assert "**Incomplete:** Q1 not judged yet." in report


def test_different_questions_are_rejected() -> None:
    with pytest.raises(ValueError, match="same questions"):
        build_report([record("Q1", "a")], [record("Q2", "a")])
