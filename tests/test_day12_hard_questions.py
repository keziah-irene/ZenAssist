"""Checks that the Day 12 hard questions are complete and point at real policy chunks."""

import json
from collections import Counter
from typing import Any

import pytest

from app.rag import RAG_TOP_K
from app.retrieval import clean_question
from app.section_parser import chunk_sections, parse_policy_sections
from app.settings import PROJECT_ROOT

QUESTIONS_PATH = PROJECT_ROOT / "eval" / "day12_hard_questions.json"


@pytest.fixture(scope="module")
def questions() -> list[dict[str, Any]]:
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


def test_has_15_unique_questions_of_each_type(questions: list[dict[str, Any]]) -> None:
    assert len({q["id"] for q in questions}) == 15
    assert len({q["question"] for q in questions}) == 15
    assert Counter(q["type"] for q in questions) == {
        "synonym": 5,
        "abbreviation": 5,
        "multi_part": 5,
    }


def test_questions_are_accepted_by_retrieval(questions: list[dict[str, Any]]) -> None:
    for q in questions:
        assert clean_question(q["question"]) == q["question"]


def test_expected_chunks_exist_and_fit_in_top_k(questions: list[dict[str, Any]]) -> None:
    known_ids = {chunk.chunk_id for chunk in chunk_sections(parse_policy_sections())}
    for q in questions:
        expected = q["expected_chunks"]
        assert set(expected) <= known_ids, q["id"]
        assert len(set(expected)) == len(expected) <= RAG_TOP_K, q["id"]
        assert (len(expected) > 1) == (q["type"] == "multi_part"), q["id"]
