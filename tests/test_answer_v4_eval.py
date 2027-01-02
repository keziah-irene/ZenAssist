"""Tests for eval/answer_v4_eval.py. No model calls."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import answer_v4_eval as ev
from fix_comparison import Case, Result, load_cases, load_results

GOOD_Q7 = "Manager approval is required. The policy does not specify international flights."
BAD_Q7 = "Manager approval is required before you book a domestic flight."
V3 = {"owner": 8, "scope": 6, "other": 18}


def result(case: Case, answer: str) -> Result:
    return Result(
        id=case.id, setup="v4", key="", answer=answer, citations=case.sources,
        abstained=False, unusable=False,
    )


def test_every_other_question_is_asked_once() -> None:
    q7, others = ev.split_cases(load_cases())
    assert q7.id == "Q7"
    assert len({case.id for case in others}) == len(others) == 33


def test_saved_v3_scores_match_the_fix_comparison_report() -> None:
    _, others = ev.split_cases(load_cases())
    assert ev.saved_v3_scores(others, list(load_results().values())) == V3


@pytest.mark.parametrize(
    ("q7_passed", "v4", "expected"),
    [
        (19, V3, True),
        (18, V3, False),
        (20, {**V3, "other": 17}, False),
        (20, {**V3, "scope": 7}, True),
    ],
)
def test_v4_is_adopted_only_if_nothing_gets_worse(
    q7_passed: int, v4: dict[str, int], expected: bool
) -> None:
    assert ev.adopt(q7_passed, V3, v4) is expected


def test_report_counts_passes_failures_and_second_calls() -> None:
    q7, _ = ev.split_cases(load_cases())
    attempts = [
        ev.Attempt(q7.model_copy(update={"id": "Q7-v3-1"}), "v3", result(q7, BAD_Q7), [500, 90]),
        ev.Attempt(q7.model_copy(update={"id": "Q7-v4-1"}), "v4", result(q7, GOOD_Q7), [110]),
    ]
    report = ev.build_report(attempts, {"owner": 0, "scope": 0, "other": 0}, "m", date(2027, 1, 1))
    assert "| Q7, repeated | 0 of 1 | 1 of 1 |" in report
    assert "needed a second call: 1 of 2. Most output tokens in one call: 500." in report
    assert "**Result: keep v3.**" in report
