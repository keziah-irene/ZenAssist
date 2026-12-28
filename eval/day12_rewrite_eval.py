"""Day 12: measure query rewriting with each of the three retrievers.

Scored exactly as in day12_baseline_eval.py on the 15 hard questions, plus the Day 11
questions as a regression and threshold check. No Claude calls.
Results: docs/day12_rewrite_results.md.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/day12_rewrite_eval.py
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from datetime import date
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT / "experiments", ROOT / "eval", ROOT):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from day11_threshold_selection import load_questions as load_day11_questions
from day12_baseline_eval import hit_rate, load_questions
from day12_hybrid_eval import load_regression_questions, rank_text
from day12_rerank_eval import (
    Retriever,
    Run,
    regression_misses,
    run,
    summary_rows,
    table,
)

from app.hybrid_retrieval import retrieve_chunks_hybrid
from app.ingestion import EmbeddingError, VectorStoreError
from app.query_rewriting import rewrite_query
from app.rag import retrieve_chunks
from app.rag_answer import MIN_RETRIEVAL_SCORE, is_relevant
from app.reranking import RerankingError, retrieve_chunks_reranked

OUTPUT_PATH = ROOT / "docs" / "day12_rewrite_results.md"
RETRIEVERS: dict[str, Retriever] = {
    "Vector": retrieve_chunks,
    "Vector + rewrite": partial(retrieve_chunks, rewrite=True),
    "Hybrid": retrieve_chunks_hybrid,
    "Hybrid + rewrite": partial(retrieve_chunks_hybrid, rewrite=True),
    "Re-rank": retrieve_chunks_reranked,
    "Re-rank + rewrite": partial(retrieve_chunks_reranked, rewrite=True),
}


def rejected(result: Run, unanswerable_kept: Sequence[bool]) -> list[str]:
    """Answerable and unanswerable questions the abstention threshold would reject."""
    answerable = [is_relevant(o.chunks) for o in (*result.hard, *result.regression)]
    return [
        f"{kept.count(False)} of {len(kept)}" for kept in (answerable, list(unanswerable_kept))
    ]


def build_report(runs: Sequence[Run], kept: Sequence[Sequence[bool]]) -> str:
    """The Markdown report. `kept` has, per run, which unanswerable questions pass."""
    names = [r.name for r in runs]
    counts = [rejected(r, passes) for r, passes in zip(runs, kept, strict=True)]
    threshold = f"rejected by the {MIN_RETRIEVAL_SCORE:.2f} threshold"
    rows = [
        *summary_rows(runs),
        [f"Answerable questions {threshold} (lower is better)", *(c[0] for c in counts)],
        [f"Unanswerable questions {threshold} (higher is better)", *(c[1] for c in counts)],
    ]
    questions = [o.item for o in runs[0].hard]
    checks = [o.item for o in runs[0].regression]
    changed = [q for q in questions if rewrite_query(q.question) != q.question]
    changed_checks = sum(rewrite_query(q.question) != q.question for q in checks)
    lines = [
        "# Day 12 – Query Rewriting Results",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        "**Rewriting:** `rewrite_query()` in `app/query_rewriting.py`, `rewrite=True`  ",
        "**Questions:** `eval/day12_hard_questions.json`; hits counted as in the baseline  ",
        (
            f"**Questions changed by rewriting:** {len(changed)} of {len(questions)} hard, "
            f"{changed_checks} of {len(checks)} Day 11"
        ),
        "",
        "## Summary",
        "",
        *table(["Measure", *names], rows),
        "",
        "## Rewritten queries",
        "",
        *table(["ID", "Search query"], [[q.id, rewrite_query(q.question)] for q in changed]),
        "",
        "## Rank of each expected chunk",
        "",
        *table(
            ["ID", *names],
            [
                [group[0].item.id, *(rank_text(o) for o in group)]
                for group in zip(*(r.hard for r in runs), strict=True)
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
            "- The rules were written by the same author as the hard questions, so a gain on "
            "those questions is not independent evidence."
        ),
        "- Rewriting only helps with terms in the rule lists, which must be maintained.",
        "- Some rules are ambiguous: PR can also mean public relations or performance review.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    hard, regression = load_questions(), load_regression_questions()
    unanswerable = [q.question for q in load_day11_questions() if not q.expected]
    try:
        runs = [run(name, function, hard, regression) for name, function in RETRIEVERS.items()]
        kept = [[is_relevant(f(q)) for q in unanswerable] for f in RETRIEVERS.values()]
    except (VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Rewriting evaluation failed, report not written: {error}")
    OUTPUT_PATH.write_text(build_report(runs, kept), encoding="utf-8")
    for r in runs:
        print(f"{r.name}: {hit_rate(r.hard)}")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
