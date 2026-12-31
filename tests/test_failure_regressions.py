"""Regression tests for the failures in docs/failure_analysis.md: Q14 and Q7.

- Offline, on every run: the real policies are ingested into a temporary store, and the prompt
  must contain what each question needs. Undoing either fix fails these tests.
- Recorded answers: docs/faithfulness_results.json must still pass, so a new evaluation run
  that brings a failure back is caught. The old failing answers must be rejected.
- Live, only with RUN_LIVE_TESTS=1 (paid calls): the current model must still answer correctly.
"""

import json
import os
import re
import sys
import zlib
from collections.abc import Sequence
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import fix_comparison as fc

from app.ingestion import ingest_policies
from app.rag import build_prompt
from app.rag_answer import answer_with_rag
from app.retriever_switch import retrieve_configured

CASES = {case.id: case for case in fc.load_cases()}
OWNER_IDS = [case.id for case in CASES.values() if case.group == "owner"]
OLD_ANSWERS = {
    "Q14": "I could not find this in the current policies.",
    "Q7": (
        "Yes. Manager approval is required before you book a domestic flight, and domestic "
        "flights are economy class. [POL-FIN-001 2.1]"
    ),
}


class WordEmbedder:
    """Offline embedder: hashed word counts."""

    model_name = "word-model"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        vectors = []
        for text in texts:
            vector = [0.01] * 512
            for word in re.findall(r"[a-z]{4,}", text.lower()):
                vector[zlib.crc32(word.encode()) % 512] += 1.0
            vectors.append(vector)
        return vectors


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("policies") / "db"
    ingest_policies(store_dir=folder, embedder=WordEmbedder())
    return folder


def prompt_for(case_id: str, store: Path) -> str:
    question = CASES[case_id].question
    return build_prompt(question, retrieve_configured(question, store, WordEmbedder()))


def check_answer(case_id: str, answer: str) -> None:
    """Fail if the answer repeats the failure found in the evaluation."""
    if case_id == "Q14":
        assert "Finance Operations" in answer, "Q14 must name the policy owner"
    else:
        assert "anager approval" in answer or "manager's approval" in answer
        assert fc.OPEN_POINT_RE.search(answer), "Q7 must say what the policy leaves open"


@pytest.mark.parametrize("case_id", OWNER_IDS)
def test_prompt_contains_the_policy_owner(case_id: str, store: Path) -> None:
    assert f"Owner: {CASES[case_id].owner}." in prompt_for(case_id, store)


def test_prompt_has_the_flight_rule_and_the_do_not_narrow_rule(store: Path) -> None:
    prompt = " ".join(prompt_for("Q7", store).split())
    assert "Manager approval is required before booking." in prompt
    assert "Do not add a limit, condition or exception that the policy does not state." in prompt
    assert "say that the policy does not specify this" in prompt


@pytest.mark.parametrize("case_id", OLD_ANSWERS)
def test_old_failing_answers_are_rejected(case_id: str) -> None:
    with pytest.raises(AssertionError):
        check_answer(case_id, OLD_ANSWERS[case_id])


def recorded_answer(case_id: str) -> str:
    records = json.loads((ROOT / "docs" / "faithfulness_results.json").read_text("utf-8"))
    answer: str = next(r["answer"] for r in records if r["question_id"] == case_id)
    return answer


@pytest.mark.parametrize("case_id", OLD_ANSWERS)
def test_recorded_answers_do_not_repeat_the_failure(case_id: str) -> None:
    check_answer(case_id, recorded_answer(case_id))


@pytest.mark.xfail(reason="POL-FIN-001 2.1 is ambiguous; needs a clearer policy", strict=False)
def test_q7_does_not_limit_approval_to_domestic_flights() -> None:
    """Known open issue, kept visible: the fix only made the answer say what is unclear."""
    assert not fc.narrows_approval(recorded_answer("Q7"))


@pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="paid calls; set RUN_LIVE_TESTS=1")
@pytest.mark.parametrize("case_id", OLD_ANSWERS)
def test_live_answers_do_not_repeat_the_failure(case_id: str) -> None:
    check_answer(case_id, answer_with_rag(CASES[case_id].question, question_id=case_id).answer)
