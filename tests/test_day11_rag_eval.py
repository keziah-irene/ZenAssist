"""Tests for eval/day11_rag_eval.py: the checks must catch wrong answers (offline)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import day11_rag_eval as ev

from app.retrieval import SearchResult
from app.structured_output import NOT_FOUND_ANSWER

LEAVE, SICK = "POL-HR-001 1.1", "POL-HR-001 2.1"
POLICY = {LEAVE: "Employees receive 18 working days of leave.", SICK: "Sick leave is 10 days."}
ANSWERABLE = ev.EvalQuestion(
    id="A", question="How many leave days?", source=LEAVE, facts=[r"\b18\b"]
)
UNANSWERABLE = ev.EvalQuestion(id="U", question="What is the ESOP plan?", source=None, facts=[])


def outcome(
    question: ev.EvalQuestion,
    answer: str,
    sources: list[str],
    status: int = 200,
    abstained: bool = False,
    retrieved: str = LEAVE,
    fallback: bool = False,
) -> ev.Outcome:
    """An /ask outcome with one retrieved chunk."""
    doc_id, section = retrieved.split()
    chunk = SearchResult(
        rank=1,
        chunk_id=f"{doc_id}#{section}",
        text=POLICY[retrieved],
        doc_id=doc_id,
        section=section,
        distance=0.4,
        score=0.6,
        metadata={},
    )
    body = {
        "answer": answer,
        "citations": [dict(zip(("doc_id", "section"), s.split(), strict=True)) for s in sources],
        "confidence": "low" if abstained else "high",
        "abstained": abstained,
    }
    return ev.Outcome(question, status, body, [chunk], fallback)


def test_question_file_has_10_answerable_and_5_unanswerable() -> None:
    questions = ev.load_questions()
    policy = ev.load_policy_text()

    assert len({q.question for q in questions}) == 15
    assert sum(q.source is None for q in questions) == 5
    assert all(q.source in policy and q.facts for q in questions if q.source)


def test_not_found_text_matches_the_app() -> None:
    assert ev.NOT_FOUND == NOT_FOUND_ANSWER


def test_correct_answer_and_abstention_pass() -> None:
    good = outcome(ANSWERABLE, f"You get 18 days. [{LEAVE}]", [LEAVE])
    abstain = outcome(UNANSWERABLE, ev.NOT_FOUND, [], abstained=True)

    assert ev.review(good, POLICY).passed
    assert ev.review(abstain, POLICY).passed


@pytest.mark.parametrize(
    ("result", "problem"),
    [
        (outcome(ANSWERABLE, f"You get 20 days. [{LEAVE}]", [LEAVE]), "missing expected fact"),
        (outcome(ANSWERABLE, f"18 days, plus 7. [{LEAVE}]", [LEAVE]), "cited text: 7"),
        (outcome(ANSWERABLE, f"18 days. [{SICK}]", [SICK]), f"does not cite {LEAVE}"),
        (outcome(ANSWERABLE, f"18 days. [{SICK}]", [SICK]), f"{SICK} was not retrieved"),
        (
            outcome(ANSWERABLE, "18 days. [POL-HR-009 1.1]", ["POL-HR-009 1.1"]),
            "does not exist in the policies",
        ),
        (outcome(ANSWERABLE, "18 days.", [LEAVE]), "differ from the citations field"),
        (outcome(ANSWERABLE, ev.NOT_FOUND, [], abstained=True), "clause was retrieved"),
        (
            outcome(ANSWERABLE, ev.NOT_FOUND, [], abstained=True, retrieved=SICK),
            "clause was NOT retrieved",
        ),
        (outcome(UNANSWERABLE, f"Four years. [{LEAVE}]", [LEAVE]), "did not abstain"),
        (outcome(UNANSWERABLE, "Not found.", [], abstained=True), "not the exact not-found text"),
        (
            outcome(UNANSWERABLE, ev.NOT_FOUND, [], abstained=True, fallback=True),
            "unusable twice",
        ),
        (outcome(ANSWERABLE, "x", [], status=502), "HTTP 502"),
        (outcome(ANSWERABLE, "18 days.", []), "not a valid Answer"),
    ],
)
def test_wrong_results_fail(result: ev.Outcome, problem: str) -> None:
    reviewed = ev.review(result, POLICY)

    assert not reviewed.passed
    assert problem in "; ".join(reviewed.failures)
    assert "FAIL" in ev.build_report([reviewed], POLICY)
