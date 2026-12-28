"""Day 12: compare vector-only, hybrid, and hybrid + re-ranking retrieval.

Scored exactly as in day12_baseline_eval.py on the 15 hard questions, plus the answerable
Day 11 questions as a regression check. No Claude calls; the re-ranking model runs locally.
Results: docs/day12_rerank_results.md.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/day12_rerank_eval.py
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT / "eval", ROOT):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from day12_baseline_eval import HardQuestion, Outcome, hit_rate, load_questions
from day12_hybrid_eval import load_regression_questions, rank_text, summary_cells

from app.hybrid_retrieval import retrieve_chunks_hybrid
from app.ingestion import DEFAULT_EMBEDDING_MODEL, EmbeddingError, VectorStoreError
from app.rag import RAG_TOP_K, retrieve_chunks
from app.reranking import (
    RERANK_CANDIDATES,
    RERANK_MODEL,
    RerankedResult,
    RerankingError,
    retrieve_chunks_reranked,
)
from app.retrieval import SearchResult

OUTPUT_PATH = ROOT / "docs" / "day12_rerank_results.md"
Retriever = Callable[[str], Sequence[SearchResult]]


@dataclass(frozen=True)
class Run:
    """One retriever's results."""

    name: str
    hard: list[Outcome]
    regression: list[Outcome]
    average_ms: float


def run(
    name: str,
    retriever: Retriever,
    hard: Sequence[HardQuestion],
    regression: Sequence[HardQuestion],
) -> Run:
    """Run every question; the time is the average per hard question, models loaded."""
    retriever(hard[0].question)  # load the models before timing
    start = time.perf_counter()
    outcomes = [Outcome(q, retriever(q.question)) for q in hard]
    average_ms = (time.perf_counter() - start) / len(hard) * 1000
    checks = [Outcome(q, retriever(q.question)) for q in regression]
    return Run(name, outcomes, checks, average_ms)


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """Markdown table lines."""
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def summary_rows(runs: Sequence[Run]) -> list[list[str]]:
    """The summary table: one row per measure, one column per retriever."""
    types = dict.fromkeys(o.item.type for o in runs[0].hard)
    labels = [
        f"**hit@{RAG_TOP_K} (all expected chunks)**",
        *(f"hit@{RAG_TOP_K}, {name}" for name in types),
        f"At least one expected chunk in the top {RAG_TOP_K}",
        "Expected chunks found",
        "Expected chunks ranked first",
        f"Day 11 answerable questions, source in the top {RAG_TOP_K}",
    ]
    columns = [summary_cells(r.hard, r.regression) for r in runs]
    rows = [list(row) for row in zip(labels, *columns, strict=True)]
    return [*rows, ["Average time per question", *(f"{r.average_ms:.0f} ms" for r in runs)]]


def describe(chunk: RerankedResult) -> str:
    """One re-ranked chunk with its hybrid rank and re-ranker score."""
    return f"{chunk.chunk_id} (h{chunk.hybrid_rank}, {chunk.rerank_score:.2f})"


def regression_misses(runs: Sequence[Run]) -> list[str]:
    """One line per Day 11 question whose source was not retrieved."""
    lines = [
        f"- {r.name}: {o.item.question} (expected {' or '.join(o.item.expected_chunks)})"
        for r in runs
        for o in r.regression
        if not o.partial_hit
    ]
    return lines or ["- None"]


def build_report(runs: Sequence[Run]) -> str:
    """The Markdown report. The last run is the re-ranked one."""
    names = [r.name for r in runs]
    by_question = list(zip(*(r.hard for r in runs), strict=True))
    lines = [
        "# Day 12 – Re-ranking Results",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**hit@{RAG_TOP_K}:** " + "; ".join(f"{r.name} {hit_rate(r.hard)}" for r in runs) + "  ",
        (
            f"**Pipeline:** hybrid search, top {RERANK_CANDIDATES}, re-ranker, top {RAG_TOP_K} "
            "(`retrieve_chunks_reranked()` in `app/reranking.py`)  "
        ),
        f"**Re-ranking model:** `{RERANK_MODEL}` (local)  ",
        f"**Embedding model:** `{DEFAULT_EMBEDDING_MODEL}`  ",
        "**Questions:** `eval/day12_hard_questions.json`",
        "",
        (
            f"**Hit:** all expected chunks are in the top {RAG_TOP_K}, as in "
            "`docs/day12_baseline_results.md`. The abstention threshold is not applied."
        ),
        "",
        "## Summary",
        "",
        *table(["Measure", *names], summary_rows(runs)),
        "",
        "## Rank of each expected chunk",
        "",
        *table(
            ["ID", "Question", *names],
            [
                [group[0].item.id, group[0].item.question, *(rank_text(o) for o in group)]
                for group in by_question
            ],
        ),
        "",
        "## Chunks returned after re-ranking",
        "",
        "Best first. h = rank in hybrid search, then the re-ranker score (higher is better).",
        "",
        *table(
            ["ID", "Returned"],
            [
                [o.item.id, ", ".join(describe(c) for c in o.chunks if isinstance(c, RerankedResult))]
                for o in runs[-1].hard
            ],
        ),
        "",
        "## Day 11 questions missed",
        "",
        *regression_misses(runs),
        "",
        "## Limits",
        "",
        (
            f"- The re-ranker only sees the hybrid top {RERANK_CANDIDATES}; a chunk outside it "
            "cannot be recovered."
        ),
        (
            f"- With {len(by_question)} hard questions, one question changes hit@{RAG_TOP_K} by "
            f"{1 / len(by_question):.1%}, so small differences are weak evidence."
        ),
        "- Times are from one run on one computer.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    hard, regression = load_questions(), load_regression_questions()
    retrievers: dict[str, Retriever] = {
        "Vector only": retrieve_chunks,
        "Hybrid": retrieve_chunks_hybrid,
        "Hybrid + re-rank": retrieve_chunks_reranked,
    }
    try:
        runs = [run(name, function, hard, regression) for name, function in retrievers.items()]
    except (VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Re-ranking evaluation failed, report not written: {error}")
    OUTPUT_PATH.write_text(build_report(runs), encoding="utf-8")
    for r in runs:
        print(f"{r.name}: hit@{RAG_TOP_K} {hit_rate(r.hard)}")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
