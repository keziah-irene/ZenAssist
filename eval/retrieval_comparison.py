"""Day 13: compare baseline and improved retrieval on the golden dataset.

    Baseline  Day 11: vector search (RETRIEVER=vector, the default behind /ask)
    Improved  Day 12: hybrid search + cross-encoder re-ranking (RETRIEVER=rerank)

The two versions were fixed before the test questions were run. Do not add variants here and
pick the best test score: that would be tuning on the test set. Metrics: eval/retrieval_eval.py.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/retrieval_comparison.py               # development questions
    .venv312\\Scripts\\python eval/retrieval_comparison.py --split test  # final comparison only
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from golden_dataset import load_dev_questions, load_test_questions
from retrieval_eval import Outcome, calculate_metrics, evaluate

from app.ingestion import EmbeddingError, VectorStoreError
from app.rag import RAG_TOP_K
from app.reranking import RerankingError
from app.retriever_switch import RETRIEVERS
from app.settings import RetrieverName

BASELINE = RetrieverName.VECTOR
IMPROVED = RetrieverName.RERANK


def comparison_table(baseline: Sequence[Outcome], improved: Sequence[Outcome]) -> list[str]:
    """The baseline-versus-improved metrics table."""
    base, new = calculate_metrics(baseline), calculate_metrics(improved)
    rows = [
        (f"hit@{RAG_TOP_K}", base.hit, new.hit),
        ("MRR", base.mrr, new.mrr),
        (f"precision@{RAG_TOP_K}", base.precision, new.precision),
    ]
    return [
        "| Metric | Baseline | Improved |",
        "|---|---:|---:|",
        *(f"| {name} | {before:.2f} | {after:.2f} |" for name, before, after in rows),
    ]


def summary(split: str, total: int, baseline: Sequence[Outcome], improved: Sequence[Outcome]) -> str:
    """Title line and metrics table."""
    title = f"Retrieval eval ({split} split, n={total}, {len(baseline)} scored)"
    return "\n".join([title, "", *comparison_table(baseline, improved)])


def rank_text(outcome: Outcome) -> str:
    """The rank of each expected clause, e.g. 'POL-HR-001 1.1: 2'."""
    ranks = {(c.doc_id, c.section): c.rank for c in reversed(outcome.chunks)}
    return ", ".join(
        f"{doc_id} {section}: {ranks.get((doc_id, section), 'missed')}"
        for doc_id, section in outcome.expected
    )


def question_row(before: Outcome, after: Outcome) -> str:
    """One question with both versions' ranks and scores."""
    cells = [before.question.id, before.question.question]
    for outcome in (before, after):
        cells += [
            rank_text(outcome),
            "Yes" if outcome.hit else "No",
            f"{outcome.reciprocal_rank:.2f}",
            f"{outcome.precision:.2f}",
        ]
    return "| " + " | ".join(cells) + " |"


def build_report(
    split: str, total: int, baseline: Sequence[Outcome], improved: Sequence[Outcome]
) -> str:
    """The Markdown comparison report."""
    best_precision = calculate_metrics(baseline).best_precision
    lines = [
        "# Day 13 – Baseline vs Improved Retrieval",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Baseline:** Day 11 vector search (`{BASELINE.value}`)  ",
        f"**Improved:** Day 12 hybrid search + re-ranking (`{IMPROVED.value}`)",
        "",
        summary(split, total, baseline, improved),
        "",
        (
            f"- **n:** {total} questions, {len(baseline)} scored. The other "
            f"{total - len(baseline)} have no policy clause to retrieve."
        ),
        f"- **hit@{RAG_TOP_K}:** share of questions with every right chunk in the top {RAG_TOP_K}.",
        f"- **MRR:** average of 1 / rank of the first right chunk; 0 if not in the top {RAG_TOP_K}.",
        (
            f"- **precision@{RAG_TOP_K}:** right chunks in the top {RAG_TOP_K} / {RAG_TOP_K}. "
            f"Best possible here: {best_precision:.2f}, because most questions have one right chunk."
        ),
        f"- One question changes hit@{RAG_TOP_K} by {1 / len(baseline):.2f}.",
        "",
        "## Results by question",
        "",
        (
            "| ID | Question | Baseline rank | Hit | 1 / rank | Precision "
            "| Improved rank | Hit | 1 / rank | Precision |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|",
        *(question_row(b, a) for b, a in zip(baseline, improved, strict=True)),
    ]
    return "\n".join(lines) + "\n"


def report_path(split: str) -> Path:
    """One report per split."""
    return ROOT / "docs" / f"day13_retrieval_comparison_{split}.md"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare baseline and improved retrieval.")
    parser.add_argument(
        "--split", choices=("dev", "test"), default="dev", help="test: final comparison only"
    )
    split: str = parser.parse_args(argv).split
    questions = load_test_questions() if split == "test" else load_dev_questions()
    try:
        baseline = evaluate(questions, RETRIEVERS[BASELINE])
        improved = evaluate(questions, RETRIEVERS[IMPROVED])
    except (VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Retrieval comparison failed, report not written: {error}")
    path = report_path(split)
    path.write_text(build_report(split, len(questions), baseline, improved), encoding="utf-8")
    print(summary(split, len(questions), baseline, improved))
    print(f"\nWrote {path}")


if __name__ == "__main__":
    main()
