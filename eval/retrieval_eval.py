"""Day 13: score retrieval on the golden dataset with hit@4, precision@4 and MRR.

    hit@k        share of questions where the right chunk is in the top k
    precision@k  relevant chunks in the top k / k, averaged over the questions
    MRR          average of 1 / (rank of the first right chunk); 0 if it is not in the top k

The right chunks are the clauses in expected_doc_id + expected_section. A question with two
expected clauses is a hit only if both are found, as in the Day 12 evaluations.
Unanswerable and tool-lookup questions have no right chunk, so they are not scored here.
Retrieval only: no abstention threshold and no model calls.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/retrieval_eval.py                     # development questions
    .venv312\\Scripts\\python eval/retrieval_eval.py --retriever hybrid  # another retriever
    .venv312\\Scripts\\python eval/retrieval_eval.py --split test        # final score only
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from golden_dataset import GoldenQuestion, load_dev_questions, load_test_questions

from app.ingestion import EmbeddingError, VectorStoreError
from app.rag import RAG_TOP_K
from app.reranking import RerankingError
from app.retrieval import SearchResult
from app.retriever_switch import RETRIEVERS
from app.settings import RetrieverName, get_retrieval_settings

SCORED_TYPES = ("Answerable", "Multi-step")
Clause = tuple[str, str]  # (doc_id, section)


@dataclass(frozen=True)
class Outcome:
    """A question with its retrieved chunks, best first."""

    question: GoldenQuestion
    chunks: Sequence[SearchResult]

    @property
    def expected(self) -> list[Clause]:
        """The clauses that answer the question."""
        doc_ids = self.question.expected_doc_id.split("; ")
        sections = self.question.expected_section.split("; ")
        return list(zip(doc_ids, sections, strict=True))

    @property
    def relevance(self) -> list[bool]:
        """For each of the top k chunks, whether it is a right chunk."""
        return [(c.doc_id, c.section) in self.expected for c in self.chunks[:RAG_TOP_K]]

    @property
    def hit(self) -> bool:
        """Every expected clause is in the top k."""
        found = {(c.doc_id, c.section) for c in self.chunks[:RAG_TOP_K]}
        return set(self.expected) <= found

    @property
    def precision(self) -> float:
        """Right chunks in the top k / k. k is fixed, even if fewer chunks were retrieved."""
        return sum(self.relevance) / RAG_TOP_K

    @property
    def reciprocal_rank(self) -> float:
        """1 / rank of the first right chunk, or 0 if there is none in the top k."""
        return 1 / (self.relevance.index(True) + 1) if any(self.relevance) else 0.0


@dataclass(frozen=True)
class Metrics:
    """The three metrics, averaged over `questions` questions."""

    questions: int
    hit: float
    precision: float
    best_precision: float  # precision if every right chunk had been retrieved
    mrr: float


def calculate_metrics(outcomes: Sequence[Outcome]) -> Metrics:
    """Average the per-question scores. Raises ValueError if there are none."""
    if not outcomes:
        raise ValueError("No questions to score")
    total = len(outcomes)
    return Metrics(
        questions=total,
        hit=sum(o.hit for o in outcomes) / total,
        precision=sum(o.precision for o in outcomes) / total,
        best_precision=sum(len(o.expected) for o in outcomes) / RAG_TOP_K / total,
        mrr=sum(o.reciprocal_rank for o in outcomes) / total,
    )


def evaluate(
    questions: Sequence[GoldenQuestion], retrieve: Callable[[str], Sequence[SearchResult]]
) -> list[Outcome]:
    """Retrieve chunks for every question that has a right chunk."""
    return [Outcome(q, retrieve(q.question)) for q in questions if q.type in SCORED_TYPES]


def metric_cells(metrics: Metrics) -> str:
    """The metrics as table cells."""
    return f"{metrics.questions} | {metrics.hit:.3f} | {metrics.precision:.3f} | {metrics.mrr:.3f}"


def result_row(outcome: Outcome) -> str:
    """One row of the per-question table; right chunks are in bold."""
    retrieved = ", ".join(
        f"**{chunk.chunk_id}**" if right else chunk.chunk_id
        for chunk, right in zip(outcome.chunks, outcome.relevance, strict=False)
    )
    question = outcome.question
    return (
        f"| {question.id} | {question.question} | {question.source} | {retrieved} | "
        f"{'Yes' if outcome.hit else 'No'} | {outcome.precision:.2f} | "
        f"{outcome.reciprocal_rank:.2f} |"
    )


def build_report(outcomes: Sequence[Outcome], split: str, retriever: str, skipped: int) -> str:
    """The Markdown report."""
    metrics = calculate_metrics(outcomes)
    types = [name for name in SCORED_TYPES if any(o.question.type == name for o in outcomes)]
    lines = [
        f"# Day 13 – Retrieval Results ({split} questions, {retriever} retriever)",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        "**Questions:** `eval/golden.csv`  ",
        f"**Scored:** {metrics.questions}; {skipped} skipped (no policy clause to retrieve)",
        "",
        f"| Questions | Count | hit@{RAG_TOP_K} | precision@{RAG_TOP_K} | MRR |",
        "|---|---|---|---|---|",
        f"| **All scored** | {metric_cells(metrics)} |",
        *(
            f"| {name} | "
            f"{metric_cells(calculate_metrics([o for o in outcomes if o.question.type == name]))} |"
            for name in types
        ),
        "",
        f"- **hit@{RAG_TOP_K}:** share of questions with every right chunk in the top {RAG_TOP_K}.",
        (
            f"- **precision@{RAG_TOP_K}:** right chunks in the top {RAG_TOP_K} / {RAG_TOP_K}. Most "
            f"questions have one right chunk, so the best possible score here is "
            f"{metrics.best_precision:.3f}."
        ),
        (
            f"- **MRR:** average of 1 / rank of the first right chunk; 0 if it is not in the top "
            f"{RAG_TOP_K}."
        ),
        "",
        "## Results",
        "",
        "Right chunks are in bold.",
        "",
        "| ID | Question | Expected | Retrieved, best first | Hit | Precision | 1 / rank |",
        "|---|---|---|---|---|---|---|",
        *(result_row(outcome) for outcome in outcomes),
    ]
    return "\n".join(lines) + "\n"


def report_path(split: str, retriever: str) -> Path:
    """One report per split and retriever, so runs do not overwrite each other."""
    return ROOT / "docs" / f"day13_retrieval_{split}_{retriever}.md"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command-line options."""
    parser = argparse.ArgumentParser(description="Score retrieval on the golden dataset.")
    parser.add_argument(
        "--split", choices=("dev", "test"), default="dev", help="test: final score only, not tuning"
    )
    parser.add_argument(
        "--retriever",
        choices=[name.value for name in RetrieverName],
        help="default: the RETRIEVER setting, as used by /ask",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    retriever = (
        RetrieverName(args.retriever) if args.retriever else get_retrieval_settings().retriever
    )
    questions = load_test_questions() if args.split == "test" else load_dev_questions()
    try:
        outcomes = evaluate(questions, RETRIEVERS[retriever])
    except (VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Retrieval evaluation failed, report not written: {error}")

    path = report_path(args.split, retriever.value)
    skipped = len(questions) - len(outcomes)
    path.write_text(
        build_report(outcomes, args.split, retriever.value, skipped), encoding="utf-8"
    )
    metrics = calculate_metrics(outcomes)
    print(f"{args.split} questions, {retriever.value} retriever")
    print(f"Scored {metrics.questions}, skipped {skipped}")
    print(f"hit@{RAG_TOP_K}:       {metrics.hit:.3f}")
    print(f"precision@{RAG_TOP_K}: {metrics.precision:.3f} (best possible {metrics.best_precision:.3f})")
    print(f"MRR:         {metrics.mrr:.3f}")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
