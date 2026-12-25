"""Day 10 search review: run 8 policy questions through semantic search for manual review.

Questions: all of docs/day6_policy_questions.md (5), topped up to 8 from
docs/day7_test_questions.md with questions whose expected source clause is not
already covered, in file order. Only the ID, Question and Source columns are read.

For each question the top 3 chunks from app.retrieval.search() are written to
docs/day10_search_review.md with doc_id, section, score and distance. The Review
columns are left empty for manual completion (Correct / Partially correct /
Incorrect). The only automatic column, "Expected source rank", just reports where
the clause named in the question file appears in the top 3.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python experiments/day10_search_evaluation.py
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ingestion import DEFAULT_VECTOR_DB_DIR, EmbeddingError, VectorStoreError
from app.retrieval import (
    DEFAULT_TOP_K,
    InvalidQueryError,
    SearchResult,
    open_existing_collection,
    search,
)

DAY6_QUESTIONS = ROOT / "docs" / "day6_policy_questions.md"
DAY7_QUESTIONS = ROOT / "docs" / "day7_test_questions.md"
OUTPUT_PATH = ROOT / "docs" / "day10_search_review.md"
QUESTION_COUNT = 8
REVIEW_OPTIONS = ("Correct", "Partially correct", "Incorrect")
SUMMARY_HEADER = (
    "| # | Source | Question | Expected source | Top 3 (score) | Expected source rank | Review |"
)

DOC_ID_RE = re.compile(r"POL-[A-Z]+-\d{3}")
CLAUSE_RE = re.compile(r"(?<![\d.])\d+\.\d+(?![\d.])")


@dataclass(frozen=True)
class EvalQuestion:
    """A question to search, with where it came from and its expected source text."""

    qid: str
    question: str
    source: str
    origin: str  # file name it was read from

    @property
    def label(self) -> str:
        """Short label such as 'Day 6 Q1'."""
        day = re.search(r"day(\d+)", self.origin)
        return f"Day {day.group(1)} {self.qid}" if day else f"{self.origin} {self.qid}"


@dataclass(frozen=True)
class QuestionResult:
    """Search results for one question."""

    question: EvalQuestion
    results: list[SearchResult]


def split_row(line: str) -> list[str]:
    """Cells of a Markdown table row, stripped."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def read_question_table(path: Path) -> list[EvalQuestion]:
    """Read ID, Question and Source from the first table with Question and Source columns.

    Raises ValueError if no such table is found.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            continue
        header = split_row(line)
        if "Question" not in header or "Source" not in header:
            continue
        question_col, source_col = header.index("Question"), header.index("Source")
        questions: list[EvalQuestion] = []
        for row_line in lines[index + 2 :]:  # skip the |---| separator row
            if not row_line.lstrip().startswith("|"):
                break
            cells = split_row(row_line)
            if len(cells) == len(header) and cells[question_col]:
                questions.append(
                    EvalQuestion(cells[0], cells[question_col], cells[source_col], path.name)
                )
        return questions
    raise ValueError(f"No table with Question and Source columns in {path}")


def expected_chunk_ids(source: str) -> list[str]:
    """Chunk IDs named in a Source cell, e.g. 'POL-HR-001 ..., 1.1' -> ['POL-HR-001#1.1'].

    Several sources may be separated by ';'. Section headings like '§1' are ignored.
    """
    ids: list[str] = []
    for part in source.split(";"):
        doc = DOC_ID_RE.search(part)
        if not doc:
            continue
        after_doc = part[doc.end() :]
        ids.extend(f"{doc.group()}#{clause}" for clause in CLAUSE_RE.findall(after_doc))
    return ids


def select_questions(
    primary: list[EvalQuestion], extra: list[EvalQuestion], count: int = QUESTION_COUNT
) -> list[EvalQuestion]:
    """All primary questions, then extra ones whose expected sources are not yet covered."""
    selected = list(primary[:count])
    covered = {cid for q in selected for cid in expected_chunk_ids(q.source)}
    for question in extra:
        if len(selected) >= count:
            break
        ids = set(expected_chunk_ids(question.source))
        if ids and not ids & covered:
            selected.append(question)
            covered |= ids
    return selected


def expected_rank(question: EvalQuestion, results: list[SearchResult]) -> str:
    """Rank (1-3) of the best result matching an expected chunk, or 'not in top 3'."""
    expected = set(expected_chunk_ids(question.source))
    for result in results:
        if result.chunk_id in expected:
            return str(result.rank)
    return f"not in top {len(results)}" if results else "no results"


def run_searches(
    questions: list[EvalQuestion],
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    top_k: int = DEFAULT_TOP_K,
) -> list[QuestionResult]:
    """Search every question (raises on the first failure, so no partial report is written)."""
    return [
        QuestionResult(q, search(q.question, top_k=top_k, store_dir=store_dir)) for q in questions
    ]


def cell(text: str) -> str:
    """Make text safe for a Markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ")


def build_report(question_results: list[QuestionResult], model_name: str, top_k: int) -> str:
    """The Markdown review document."""
    lines = [
        "# Day 10 – Semantic Search Review",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Embedding model:** `{model_name}`  ",
        f"**Vector store:** `data/chroma` (collection `policy_chunks`), top {top_k} per question  ",
        "**Script:** `experiments/day10_search_evaluation.py`",
        "",
        (
            "**Questions:** all questions in `docs/day6_policy_questions.md` "
            f"({sum(r.question.origin == DAY6_QUESTIONS.name for r in question_results)}), "
            f"topped up to {len(question_results)} from `docs/day7_test_questions.md` with "
            "questions whose expected source clause is not already covered (file order)."
        ),
        "",
        (
            "**Scores:** `distance` is cosine distance (0 = same meaning, lower is closer); "
            "`score` = 1 − distance (higher is closer). Results are ordered by score."
        ),
        "",
        (
            "**Expected source rank** is filled in automatically: where the clause named in "
            "the question file appears in the results. It is not a relevance judgement."
        ),
        "",
        "## How to review",
        "",
        "Fill in each empty **Review** cell with one of: "
        + ", ".join(f"**{option}**" for option in REVIEW_OPTIONS)
        + ".",
        "",
        "- Per chunk: is this chunk relevant to the question?",
        "- Per question (summary): do the top 3 chunks contain what is needed to answer it?",
        "",
        "## Summary",
        "",
        SUMMARY_HEADER,
        "|---|--------|----------|-----------------|---------------|---------------|--------|",
    ]
    for number, item in enumerate(question_results, start=1):
        top = "<br>".join(f"{r.chunk_id} ({r.score:.3f})" for r in item.results) or "—"
        expected = ", ".join(expected_chunk_ids(item.question.source)) or "—"
        lines.append(
            f"| {number} | {item.question.label} | {cell(item.question.question)} | "
            f"{expected} | {top} | {expected_rank(item.question, item.results)} |  |"
        )

    lines += ["", "## Retrieved chunks", ""]
    for number, item in enumerate(question_results, start=1):
        lines += [
            f"### {number}. {cell(item.question.question)}",
            "",
            f"*{item.question.label} · expected source: {cell(item.question.source)}*",
            "",
            "| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |",
            "|------|----------|--------|---------|-------|----------|------------|--------|",
        ]
        for result in item.results:
            lines.append(
                f"| {result.rank} | {result.chunk_id} | {result.doc_id} | {result.section} | "
                f"{result.score:.3f} | {result.distance:.3f} | {cell(result.text)} |  |"
            )
        if not item.results:
            lines.append("| — | — | — | — | — | — | No chunks returned |  |")
        lines.append("")
    return "\n".join(lines)


def print_results(question_results: list[QuestionResult]) -> None:
    """Show each question and its chunks on the console."""
    for number, item in enumerate(question_results, start=1):
        print(f"\n{number}. [{item.question.label}] {item.question.question}")
        for result in item.results:
            print(
                f"   {result.rank}. {result.chunk_id:<18} score={result.score:.3f}  "
                f"distance={result.distance:.3f}  {result.text[:70]}"
            )


def main(output_path: Path = OUTPUT_PATH, store_dir: Path = DEFAULT_VECTOR_DB_DIR) -> int:
    try:
        questions = select_questions(
            read_question_table(DAY6_QUESTIONS), read_question_table(DAY7_QUESTIONS)
        )
        if len(questions) < QUESTION_COUNT:
            print(f"Warning: only {len(questions)} questions found", file=sys.stderr)
        model_name = str(
            (open_existing_collection(store_dir).metadata or {}).get("embedding_model", "unknown")
        )
        question_results = run_searches(questions, store_dir)
    except (OSError, ValueError, VectorStoreError, EmbeddingError, InvalidQueryError) as error:
        print(f"Search review failed: {error}", file=sys.stderr)
        return 1

    print_results(question_results)
    output_path.write_text(
        build_report(question_results, model_name, DEFAULT_TOP_K) + "\n", encoding="utf-8"
    )
    print(f"\nWrote {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
