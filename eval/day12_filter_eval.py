"""Day 12: measure the category filter with each retriever, with and without rewriting.

Scored exactly as in day12_baseline_eval.py on the 15 hard questions, plus the Day 11
questions as a regression and threshold check. Also lists the questions where the filter
picked a category that hides an expected chunk. No Claude calls.
Results: docs/day12_filter_results.md.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/day12_filter_eval.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from datetime import date
from functools import partial
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT / "experiments", ROOT / "eval", ROOT):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from day11_threshold_selection import load_questions as load_day11_questions
from day12_baseline_eval import HardQuestion, hit_rate, load_questions, rate
from day12_hybrid_eval import all_ranks, load_regression_questions
from day12_rerank_eval import Retriever, Run, regression_misses, run, table
from day12_rewrite_eval import rejected

from app.category_filter import METADATA_VALUES, PolicyCategory, detect_category
from app.hybrid_retrieval import retrieve_chunks_hybrid
from app.ingestion import DEFAULT_EMBEDDING_MODEL, EmbeddingError, VectorStoreError
from app.rag import retrieve_chunks
from app.rag_answer import MIN_RETRIEVAL_SCORE, is_relevant
from app.reranking import RerankingError, retrieve_chunks_reranked
from app.retrieval import SearchResult, get_embedder
from app.section_parser import category_from_doc_id

OUTPUT_PATH = ROOT / "docs" / "day12_filter_results.md"
BASE_RETRIEVERS: dict[str, Callable[..., Sequence[SearchResult]]] = {
    "Vector": retrieve_chunks,
    "Hybrid": retrieve_chunks_hybrid,
    "Re-rank": retrieve_chunks_reranked,
}


class CachedEmbedder:
    """The default embedder, embedding each query once although nine retrievers use it."""

    model_name = DEFAULT_EMBEDDING_MODEL
    cache: ClassVar[dict[str, Sequence[float]]] = {}

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        for text in texts:
            if text not in self.cache:
                self.cache[text] = get_embedder(self.model_name).embed([text])[0]
        return [self.cache[text] for text in texts]


RETRIEVERS: dict[str, Retriever] = {
    name + suffix: partial(function, embedder=CachedEmbedder(), **options)
    for name, function in BASE_RETRIEVERS.items()
    for suffix, options in (
        ("", {}),
        (" + filter", {"filter_category": True}),
        (" + rewrite + filter", {"rewrite": True, "filter_category": True}),
    )
}


def hidden_chunks(question: HardQuestion, category: PolicyCategory | None) -> list[str]:
    """Expected chunks the filter would make impossible to find."""
    if category is None:
        return []
    allowed = METADATA_VALUES[category]
    return [
        chunk_id
        for chunk_id in question.expected_chunks
        if category_from_doc_id(chunk_id.partition("#")[0]) not in allowed
    ]


def filter_rows(questions: Sequence[HardQuestion]) -> list[list[str]]:
    """Category and hidden chunks per question."""
    rows = []
    for q in questions:
        category = detect_category(q.question)
        hidden = ", ".join(hidden_chunks(q, category))
        rows.append([q.id, q.question, category or "no filter", hidden or "none"])
    return rows


def filter_summary(name: str, questions: Sequence[HardQuestion]) -> str:
    """How often the filter applied and how often it hid an expected chunk."""
    rows = filter_rows(questions)
    applied = sum(row[2] != "no filter" for row in rows)
    hiding = sum(row[3] != "none" for row in rows)
    return f"- {name}: filter applied to {applied} of {len(rows)}, hid an expected chunk in {hiding}"


def result_row(result: Run, unanswerable_kept: Sequence[bool]) -> list[str]:
    """One retriever's row of the summary table."""
    ranks = all_ranks(result.hard)
    found_day11 = sum(o.partial_hit for o in result.regression)
    return [
        result.name,
        hit_rate(result.hard),
        rate(len(ranks) - ranks.count(None), len(ranks)),
        rate(ranks.count(1), len(ranks)),
        rate(found_day11, len(result.regression)),
        *rejected(result, unanswerable_kept),
        ", ".join(o.item.id for o in result.hard if not o.hit) or "none",
    ]


def build_report(runs: Sequence[Run], kept: Sequence[Sequence[bool]]) -> str:
    """The Markdown report. `kept` has, per run, which unanswerable questions pass."""
    hard = [o.item for o in runs[0].hard]
    regression = [o.item for o in runs[0].regression]
    header = [
        "Retriever", "hit@4", "Expected chunks found", "Ranked first", "Day 11 source in top 4",
        "Answerable rejected", "Unanswerable rejected", "Hard questions missed",
    ]
    hidden_day11 = [row for row in filter_rows(regression) if row[3] != "none"]
    lines = [
        "# Day 12 – Category Filter Results",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        "**Filter:** `detect_category()` in `app/category_filter.py`, `filter_category=True`  ",
        "**Categories:** Finance (FIN), HR (HR), IT (IT and SEC)  ",
        "**Questions:** `eval/day12_hard_questions.json`; hits counted as in the baseline",
        "",
        "## Summary",
        "",
        *table(header, [result_row(r, k) for r, k in zip(runs, kept, strict=True)]),
        "",
        (
            f"Rejected = below the {MIN_RETRIEVAL_SCORE:.2f} abstention threshold. Lower is "
            "better for answerable questions, higher for unanswerable ones."
        ),
        "",
        "## Was the category right?",
        "",
        filter_summary("Hard questions", hard),
        filter_summary("Day 11 answerable questions", regression),
        "",
        *table(["ID", "Question", "Category", "Expected chunks hidden"], filter_rows(hard)),
        "",
        "Day 11 questions where the filter hid an expected chunk:",
        "",
        *([f"- {row[1]} ({row[2]}; hidden: {row[3]})" for row in hidden_day11] or ["- None"]),
        "",
        "## Day 11 questions missed",
        "",
        *regression_misses(runs),
        "",
        "## Limits",
        "",
        "- A wrong category hides the right policy completely, so new keywords need care.",
        (
            "- The keywords were written by the same author as the hard questions, so results "
            "on those questions are not independent evidence."
        ),
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    hard, regression = load_questions(), load_regression_questions()
    unanswerable = [q.question for q in load_day11_questions() if not q.expected]
    try:
        runs = [run(name, function, hard, regression) for name, function in RETRIEVERS.items()]
        kept = [[is_relevant(f(q)) for q in unanswerable] for f in RETRIEVERS.values()]
    except (VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Filter evaluation failed, report not written: {error}")
    OUTPUT_PATH.write_text(build_report(runs, kept), encoding="utf-8")
    for r in runs:
        print(f"{r.name}: {hit_rate(r.hard)}")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
