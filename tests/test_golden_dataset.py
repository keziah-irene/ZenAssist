"""Checks that eval/golden.csv is complete and agrees with the policy documents."""

import csv
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import golden_dataset as gd

from app.rag import RAG_TOP_K
from app.retrieval import clean_question
from app.section_parser import parse_policy_sections
from app.settings import PROJECT_ROOT
from app.structured_output import NOT_FOUND_ANSWER

GOLDEN_PATH = PROJECT_ROOT / "eval" / "golden.csv"
COLUMNS = [
    "id",
    "question",
    "type",
    "expected_answer",
    "expected_doc_id",
    "expected_section",
    "source",
    "split",
]
# Scripts allowed to read the test questions. Add only a final evaluation, never tuning code.
TEST_SPLIT_USERS = {
    "faithfulness_eval.py",
    "golden_dataset.py",
    "retrieval_comparison.py",
    "retrieval_eval.py",
}
CODE_DIRS = ("app", "eval", "experiments", "mcp_server", "prompts")
# Tuning questions that are stored outside CODE_DIRS.
THRESHOLD_QUESTIONS = PROJECT_ROOT / "docs" / "day11_threshold_questions.md"
POLICY_TYPES = {"Answerable", "Multi-step"}
NUMBER_RE = re.compile(r"\d[\d,.:]*\d|\d")


def policy_sources(row: dict[str, str]) -> list[str]:
    """Clauses such as 'POL-HR-001 1.1', separated by '; ' (none for other question types)."""
    return row["source"].split("; ") if row["type"] in POLICY_TYPES else []


@pytest.fixture(scope="module")
def rows() -> list[dict[str, str]]:
    with GOLDEN_PATH.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        assert reader.fieldnames == COLUMNS
        return list(reader)


@pytest.fixture(scope="module")
def clause_texts() -> dict[str, str]:
    return {f"{s.doc_id} {s.section}": s.text for s in parse_policy_sections()}


def test_has_30_unique_questions_in_the_required_mix(rows: list[dict[str, str]]) -> None:
    """The 20 answerable questions are 19 policy questions plus the Q14 tool lookup."""
    assert [row["id"] for row in rows] == [f"Q{number}" for number in range(1, 31)]
    assert len({row["question"].casefold() for row in rows}) == 30
    assert Counter(row["type"] for row in rows) == {
        "Answerable": 19,
        "Tool lookup": 1,
        "Multi-step": 5,
        "Unanswerable": 5,
    }


def test_every_field_is_filled_in(rows: list[dict[str, str]]) -> None:
    for row in rows:
        for column in COLUMNS:
            assert row[column] and row[column] == row[column].strip(), (row["id"], column)


def test_doc_ids_and_sections_pair_up_with_the_source(rows: list[dict[str, str]]) -> None:
    """The nth doc_id goes with the nth section, also when a doc_id is repeated."""
    for row in rows:
        doc_ids = row["expected_doc_id"].split("; ")
        sections = row["expected_section"].split("; ")
        if row["type"] in POLICY_TYPES:
            pairs = [f"{d} {s}" for d, s in zip(doc_ids, sections, strict=True)]
            assert pairs == policy_sources(row), row["id"]
        else:
            assert sections == ["none"], row["id"]
            expected = "POL-FIN-001" if row["type"] == "Tool lookup" else "none"
            assert doc_ids == [expected], row["id"]


def test_split_is_20_dev_and_10_unseen_test_questions(rows: list[dict[str, str]]) -> None:
    """Appendix B questions (Q1-Q14) were used on earlier days, so none is a test question."""
    assert Counter(row["split"] for row in rows) == {"dev": 20, "test": 10}
    assert {row["split"] for row in rows[:14]} == {"dev"}
    assert {row["type"] for row in rows if row["split"] == "test"} == POLICY_TYPES | {
        "Unanswerable"
    }


def test_questions_are_accepted_by_retrieval(rows: list[dict[str, str]]) -> None:
    for row in rows:
        assert clean_question(row["question"]) == row["question"], row["id"]


def test_policy_sources_exist_and_fit_in_top_k(
    rows: list[dict[str, str]], clause_texts: dict[str, str]
) -> None:
    for row in rows:
        sources = policy_sources(row)
        assert set(sources) <= clause_texts.keys(), row["id"]
        assert len(set(sources)) == len(sources) <= RAG_TOP_K, row["id"]


def test_policy_questions_cover_every_policy(
    rows: list[dict[str, str]], clause_texts: dict[str, str]
) -> None:
    covered = {source.split()[0] for row in rows for source in policy_sources(row)}
    assert covered == {clause.split()[0] for clause in clause_texts}


def test_numbers_in_expected_answers_come_from_the_cited_clauses(
    rows: list[dict[str, str]], clause_texts: dict[str, str]
) -> None:
    for row in rows:
        cited = " ".join(clause_texts[source] for source in policy_sources(row))
        missing = set(NUMBER_RE.findall(row["expected_answer"])) - set(NUMBER_RE.findall(cited))
        assert not missing, f"{row['id']}: {missing}"


def test_unanswerable_rows_expect_the_exact_not_found_answer(
    rows: list[dict[str, str]],
) -> None:
    for row in rows:
        unanswerable = row["type"] == "Unanswerable"
        assert (row["expected_answer"] == NOT_FOUND_ANSWER) == unanswerable, row["id"]
        assert (row["source"] == "none") == unanswerable, row["id"]


def test_tool_lookup_names_the_tool_and_the_real_policy_owner(
    rows: list[dict[str, str]],
) -> None:
    (row,) = [row for row in rows if row["type"] == "Tool lookup"]
    owner = next(s.owner for s in parse_policy_sections() if s.doc_id == "POL-FIN-001")
    assert row["source"] == "get_policy_owner"
    assert row["expected_answer"].startswith(f"{owner} (")


# ---------- development / test split ----------


def tuning_files() -> list[Path]:
    """Text files that hold app code, prompts, scripts or tuning questions."""
    files = [
        path
        for folder in CODE_DIRS
        for path in (PROJECT_ROOT / folder).rglob("*")
        if path.suffix in {".py", ".txt", ".json", ".md", ".csv"} and path != GOLDEN_PATH
    ]
    return [*files, THRESHOLD_QUESTIONS]


def leaked_questions(text: str, questions: list[str]) -> list[str]:
    """The questions that appear in the text, ignoring case and line breaks."""
    flat = " ".join(text.split()).casefold()
    return [question for question in questions if question.casefold() in flat]


def test_loaders_return_separate_splits(rows: list[dict[str, str]]) -> None:
    dev, test = gd.load_dev_questions(), gd.load_test_questions()
    assert (len(dev), len(test)) == (20, 10)
    assert {q.split for q in dev} == {"dev"}
    assert {q.split for q in test} == {"test"}
    assert {q.id for q in dev} | {q.id for q in test} == {row["id"] for row in rows}


@pytest.mark.parametrize("split", ["", "train"])
def test_loader_rejects_an_unknown_split(tmp_path: Path, split: str) -> None:
    path = tmp_path / "golden.csv"
    path.write_text(
        ",".join(COLUMNS) + f"\nQ1,Why?,Answerable,Because,POL-HR-001,1.1,POL-HR-001 1.1,{split}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="split"):
        gd.load_dev_questions(path)


def test_only_listed_scripts_use_the_test_questions() -> None:
    users = {
        path.name
        for path in tuning_files()
        if "load_test_questions" in path.read_text(encoding="utf-8")
    }
    assert users <= TEST_SPLIT_USERS


def test_leak_check_finds_a_copied_question() -> None:
    assert leaked_questions("Q: how often\n must I?", ["How often must I?"]) == ["How often must I?"]
    assert leaked_questions("Something else", ["How often must I?"]) == []


def test_test_questions_are_not_copied_into_tuning_files() -> None:
    questions = [q.question for q in gd.load_test_questions()]
    leaks = {
        path.name: found
        for path in tuning_files()
        if (found := leaked_questions(path.read_text(encoding="utf-8"), questions))
    }
    assert not leaks
