"""Load the golden dataset (eval/golden.csv), split into development and test questions.

Rule: tune prompts, thresholds and retrievers with load_dev_questions() only. The test
questions are for the final score; changing the app because of a test result makes that
score meaningless. tests/test_golden_dataset.py fails if any script not listed there calls
load_test_questions(), or if a test question is copied into code, prompts or a tuning set.

Show the split:
    .venv312\\Scripts\\python eval/golden_dataset.py
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

GOLDEN_PATH = Path(__file__).resolve().parent / "golden.csv"

Split = Literal["dev", "test"]


class GoldenQuestion(BaseModel):
    """One row of golden.csv. Several doc_ids, sections or sources are separated by '; '."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    type: Literal["Answerable", "Tool lookup", "Multi-step", "Unanswerable"]
    expected_answer: str = Field(min_length=1)
    expected_doc_id: str = Field(min_length=1)
    expected_section: str = Field(min_length=1)
    source: str = Field(min_length=1)
    split: Split


def _load_split(split: Split, path: Path) -> list[GoldenQuestion]:
    """Validate every row, then keep one split. Raises ValueError if a row is invalid."""
    with path.open(encoding="utf-8", newline="") as file:
        questions = [GoldenQuestion.model_validate(row) for row in csv.DictReader(file)]
    return [question for question in questions if question.split == split]


def load_dev_questions(path: Path = GOLDEN_PATH) -> list[GoldenQuestion]:
    """The 20 development questions: use these for all tuning."""
    return _load_split("dev", path)


def load_test_questions(path: Path = GOLDEN_PATH) -> list[GoldenQuestion]:
    """The 10 test questions: for the final evaluation only, never for tuning."""
    return _load_split("test", path)


def main() -> None:
    for name, questions in (("dev", load_dev_questions()), ("test", load_test_questions())):
        print(f"{name}: {len(questions)} questions ({', '.join(q.id for q in questions)})")


if __name__ == "__main__":
    main()
