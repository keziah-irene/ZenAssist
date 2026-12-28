"""Day 12: compare the hybrid retriever (vector + BM25, RRF) with the vector-only baseline.

Both retrievers run on the 15 hard questions, scored exactly as in day12_baseline_eval.py,
and on the answerable Day 11 questions as a regression check. No model calls.
Results: docs/day12_hybrid_results.md.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/day12_hybrid_eval.py
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT / "experiments", ROOT / "eval", ROOT):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from day11_threshold_selection import load_questions as load_day11_questions
from day12_baseline_eval import HardQuestion, Outcome, hit_rate, load_questions, rate

from app.hybrid_retrieval import RRF_K, HybridResult, retrieve_chunks_hybrid
from app.ingestion import DEFAULT_EMBEDDING_MODEL, EmbeddingError, VectorStoreError
from app.rag import RAG_TOP_K, retrieve_chunks

OUTPUT_PATH = ROOT / "docs" / "day12_hybrid_results.md"


def load_regression_questions() -> list[HardQuestion]:
    """The answerable Day 11 threshold questions."""
    return [
        HardQuestion(
            id=q.qid, type="day11", question=q.question, expected_chunks=list(q.expected)
        )
        for q in load_day11_questions()
        if q.expected
    ]


def all_ranks(outcomes: Sequence[Outcome]) -> list[int | None]:
    """Rank of every expected chunk (None = missed)."""
    return [rank for outcome in outcomes for rank in outcome.ranks.values()]


def summary_cells(outcomes: Sequence[Outcome], regression: Sequence[Outcome]) -> list[str]:
    """One retriever's column of the summary table."""
    ranks = all_ranks(outcomes)
    types = dict.fromkeys(o.item.type for o in outcomes)
    return [
        hit_rate(outcomes),
        *(hit_rate([o for o in outcomes if o.item.type == name]) for name in types),
        rate(sum(o.partial_hit for o in outcomes), len(outcomes)),
        rate(len(ranks) - ranks.count(None), len(ranks)),
        rate(ranks.count(1), len(ranks)),
        rate(sum(o.partial_hit for o in regression), len(regression)),
    ]


def rank_text(outcome: Outcome) -> str:
    """'POL-HR-001#2.1 (1)' for each expected chunk."""
    return ", ".join(f"{cid} ({rank or 'missed'})" for cid, rank in outcome.ranks.items())


def change(before: Outcome, after: Outcome) -> str:
    """How the hit changed between the two retrievers."""
    if before.hit == after.hit:
        return "Hit in both" if after.hit else "Miss in both"
    return "New hit" if after.hit else "New miss"


def describe(chunk: HybridResult) -> str:
    """One retrieved chunk with its rank in each ranking."""
    return f"{chunk.chunk_id} (v{chunk.vector_rank}, b{chunk.bm25_rank or '-'})"


def build_report(
    vector: Sequence[Outcome],
    hybrid: Sequence[Outcome],
    vector_regression: Sequence[Outcome],
    hybrid_regression: Sequence[Outcome],
) -> str:
    """The Markdown report."""
    types = dict.fromkeys(o.item.type for o in vector)
    labels = [
        f"**hit@{RAG_TOP_K} (all expected chunks)**",
        *(f"hit@{RAG_TOP_K}, {name}" for name in types),
        f"At least one expected chunk in the top {RAG_TOP_K}",
        "Expected chunks found",
        "Expected chunks ranked first",
        f"Day 11 answerable questions, source in the top {RAG_TOP_K}",
    ]
    cells = zip(
        labels,
        summary_cells(vector, vector_regression),
        summary_cells(hybrid, hybrid_regression),
        strict=True,
    )
    pairs = list(zip(vector, hybrid, strict=True))
    retrieved = {
        o.item.id: ", ".join(describe(c) for c in o.chunks if isinstance(c, HybridResult))
        for o in hybrid
    }
    lines = [
        "# Day 12 – Hybrid Retrieval Results (vector + BM25, RRF)",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        (
            f"**hit@{RAG_TOP_K}:** {hit_rate(hybrid)}; vector-only baseline "
            f"{hit_rate(vector)}  "
        ),
        "**Retriever:** `retrieve_chunks_hybrid()` in `app/hybrid_retrieval.py`  ",
        f"**Fusion:** score(chunk) = sum over rankings of 1 / ({RRF_K} + rank)  ",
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
        "| Measure | Vector only | Hybrid |",
        "|---|---|---|",
        *(f"| {label} | {before} | {after} |" for label, before, after in cells),
        "",
        "## Rank of each expected chunk",
        "",
        "| ID | Question | Vector only | Hybrid | Change |",
        "|---|---|---|---|---|",
        *(
            f"| {v.item.id} | {v.item.question} | {rank_text(v)} | {rank_text(h)} | "
            f"{change(v, h)} |"
            for v, h in pairs
        ),
        "",
        "## Chunks retrieved by the hybrid retriever",
        "",
        (
            "Best first. v = rank in vector search, b = rank in BM25, b- = shares no word "
            "with the question."
        ),
        "",
        "| ID | Retrieved |",
        "|---|---|",
        *(f"| {qid} | {chunks} |" for qid, chunks in retrieved.items()),
        "",
        "## Limits",
        "",
        (
            "- The hard questions deliberately avoid the policies' wording, which is the "
            "weakest case for keyword search. Exact terms such as policy IDs are not tested."
        ),
        (
            f"- With {len(vector)} questions, one question changes hit@{RAG_TOP_K} by "
            f"{1 / len(vector):.1%}."
        ),
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    hard, regression = load_questions(), load_regression_questions()
    try:
        vector, vector_regression = (
            [Outcome(q, retrieve_chunks(q.question)) for q in group]
            for group in (hard, regression)
        )
        hybrid, hybrid_regression = (
            [Outcome(q, retrieve_chunks_hybrid(q.question)) for q in group]
            for group in (hard, regression)
        )
    except (VectorStoreError, EmbeddingError) as error:
        sys.exit(f"Hybrid evaluation failed, report not written: {error}")
    report = build_report(vector, hybrid, vector_regression, hybrid_regression)
    OUTPUT_PATH.write_text(report, encoding="utf-8")
    print(f"hit@{RAG_TOP_K}: vector {hit_rate(vector)}, hybrid {hit_rate(hybrid)}")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
