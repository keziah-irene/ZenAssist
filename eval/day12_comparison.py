"""Day 12: compare the five retrieval variants on the 15 hard questions (hit@4 and latency).

Hits are counted as in day12_baseline_eval.py. Latency is retrieval only (no Claude call),
with models already loaded. Every question is timed ROUNDS times per variant and the
variants take turns, so a slow moment on the computer does not count against only one.
Results: docs/day12_comparison.md. Exit code 1 if CHOSEN no longer has the best hit@4.

Run from the project root, with nothing else running (about a minute):
    .venv312\\Scripts\\python eval/day12_comparison.py
"""

from __future__ import annotations

import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT / "eval", ROOT):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from day12_baseline_eval import HardQuestion, Outcome, load_questions, rate
from day12_hybrid_eval import all_ranks, load_regression_questions, rank_text
from day12_rerank_eval import Retriever, table

from app.ingestion import EmbeddingError, VectorStoreError
from app.reranking import RerankingError
from app.retriever_switch import RETRIEVERS
from app.settings import RetrieverName

OUTPUT_PATH = ROOT / "docs" / "day12_comparison.md"
ROUNDS = 5
# The same functions that the RETRIEVER setting switches between.
VARIANTS: dict[str, Retriever] = {
    "Vector only": RETRIEVERS[RetrieverName.VECTOR],
    "Hybrid (BM25 + vector)": RETRIEVERS[RetrieverName.HYBRID],
    "Hybrid + re-rank": RETRIEVERS[RetrieverName.RERANK],
    "Query rewriting (+ vector)": RETRIEVERS[RetrieverName.REWRITE],
    "Metadata filtering (+ vector)": RETRIEVERS[RetrieverName.FILTER],
}
CHOSEN = "Vector only"
# Written after inspecting the rankings; the numbers in the report are measured each run.
DECISION = (
    "- No variant has a higher hit@4. Query rewriting and metadata filtering only equal it.",
    "- It finds the source for every answerable Day 11 question; hybrid and re-ranking do not.",
    (
        "- Rewriting and filtering add word lists that must be maintained, with no gain in "
        "hit@4 or in chunks ranked first. Their latency difference is not a reason to switch."
    ),
    (
        "- Rewriting fixes H14 but breaks H15, and its rules were written after the hard "
        "questions, so its score may be flattering."
    ),
    "- It is what `/ask` already uses, so no change is needed.",
)
BM25_REASON = (
    "The right chunk shares no words with the question, so BM25 gives it nothing, and RRF "
    "moves chunks that match on ordinary words above it."
)
H14_REASON = (
    "Three questions in one search. The onboarding clause is 5th, 0.007 below the 4th chunk; "
    "searched on its own, that part finds the clause first."
)
REASONS: dict[tuple[str, str], str] = {
    ("Vector only", "H14"): H14_REASON,
    ("Metadata filtering (+ vector)", "H14"): (
        "No obvious category word, so no filter is applied and the result is the same as "
        "vector only."
    ),
    ("Query rewriting (+ vector)", "H15"): (
        "'My own phone' becomes four device terms, and the sharing part shrinks to 'allowed "
        "share', so the sharing clause falls from 2nd to 8th."
    ),
    ("Hybrid (BM25 + vector)", "H1"): f"{BM25_REASON} It falls from 1st to 9th.",
    ("Hybrid (BM25 + vector)", "H3"): f"{BM25_REASON} It falls from 2nd to 13th.",
    ("Hybrid (BM25 + vector)", "H11"): (
        f"{BM25_REASON} The flight approval clause falls from 2nd to 5th."
    ),
    ("Hybrid (BM25 + vector)", "H14"): (
        "'Supplier' and 'vendor' do not match in BM25, so the onboarding clause falls from "
        "5th to 27th."
    ),
    ("Hybrid + re-rank", "H3"): (
        "The right chunk is 13th in hybrid search, outside the 10 the re-ranker sees."
    ),
    ("Hybrid + re-rank", "H14"): (
        "The onboarding clause is 27th in hybrid search, outside the 10 the re-ranker sees."
    ),
}


@dataclass(frozen=True)
class VariantResult:
    """Hits and timings of one variant."""

    name: str
    hard: list[Outcome]
    regression: list[Outcome]
    seconds: list[float]

    @property
    def hits(self) -> int:
        return sum(outcome.hit for outcome in self.hard)


def time_variants(
    variants: Mapping[str, Retriever], questions: Sequence[HardQuestion], rounds: int
) -> dict[str, list[float]]:
    """Seconds per retrieval. The variants take turns, starting with a different one each time."""
    names = list(variants)
    for name in names:
        variants[name](questions[0].question)  # load the models before timing
    seconds: dict[str, list[float]] = {name: [] for name in names}
    for round_number in range(rounds):
        for index, question in enumerate(questions):
            shift = (round_number + index) % len(names)
            for name in names[shift:] + names[:shift]:
                start = time.perf_counter()
                variants[name](question.question)
                seconds[name].append(time.perf_counter() - start)
    return seconds


def measure(variants: Mapping[str, Retriever], rounds: int = ROUNDS) -> list[VariantResult]:
    """Run every variant on the hard and Day 11 questions."""
    hard, regression = load_questions(), load_regression_questions()
    seconds = time_variants(variants, hard, rounds)
    return [
        VariantResult(
            name,
            [Outcome(q, retrieve(q.question)) for q in hard],
            [Outcome(q, retrieve(q.question)) for q in regression],
            seconds[name],
        )
        for name, retrieve in variants.items()
    ]


def label(name: str) -> str:
    """Variant name, bold if chosen."""
    return f"**{name}**" if name == CHOSEN else name


def comparison_row(result: VariantResult) -> list[str]:
    """The required columns: variant, hit@4, average latency."""
    total = len(result.hard)
    hit = f"{result.hits}/{total} ({result.hits / total:.0%})"
    return [label(result.name), hit, f"{mean(result.seconds):.3f} s"]


def detail_row(result: VariantResult) -> list[str]:
    """Measures that separate variants with the same hit@4."""
    ranks = all_ranks(result.hard)
    return [
        label(result.name),
        rate(ranks.count(1), len(ranks)),
        rate(sum(o.partial_hit for o in result.regression), len(result.regression)),
        f"{median(result.seconds):.3f} s",
    ]


def failure_rows(results: Sequence[VariantResult]) -> list[list[str]]:
    """Every missed question with its reason."""
    return [
        [
            label(r.name),
            o.item.id,
            rank_text(o),
            REASONS.get((r.name, o.item.id), "New failure: not analysed yet"),
        ]
        for r in results
        for o in r.hard
        if not o.hit
    ]


def build_report(results: Sequence[VariantResult]) -> str:
    """The Markdown report."""
    runs = len(results[0].seconds)
    lines = [
        "# Day 12 – Retrieval Variant Comparison",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Best variant:** {CHOSEN}  ",
        "**Questions:** the 15 hard questions in `eval/day12_hard_questions.json`",
        "",
        "## Comparison",
        "",
        *table(["Variant", "hit@4", "Average latency"], [comparison_row(r) for r in results]),
        "",
        "- **hit@4:** all expected chunks are in the top 4.",
        (
            f"- **Average latency:** retrieval only, without Claude, over {runs} timed searches "
            "per variant, with models already loaded."
        ),
        "- Query rewriting and metadata filtering are each added to vector search.",
        "",
        "## More detail",
        "",
        *table(
            ["Variant", "Expected chunks ranked first", "Day 11 source in top 4", "Median latency"],
            [detail_row(r) for r in results],
        ),
        "",
        f"## Decision: {CHOSEN}",
        "",
        *DECISION,
        "",
        "## Remaining failures",
        "",
        *table(["Variant", "ID", "Expected chunk (rank)", "Reason"], failure_rows(results)),
        "",
        "## Limits",
        "",
        (
            "- With 15 questions, one question changes hit@4 by about 7 points, so 14 and 13 "
            "are close."
        ),
        (
            "- The questions and their expected chunks were written by AI and checked by "
            "Keziah Irene, 2027-01-01."
        ),
        "- Latency was measured on one computer with 57 chunks; it will differ elsewhere.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    try:
        results = measure(VARIANTS)
    except (VectorStoreError, EmbeddingError, RerankingError) as error:
        sys.exit(f"Comparison failed, report not written: {error}")
    OUTPUT_PATH.write_text(build_report(results), encoding="utf-8")
    for r in results:
        print(" | ".join(comparison_row(r)))
    print(f"Wrote {OUTPUT_PATH}")
    hits = {r.name: r.hits for r in results}
    if hits[CHOSEN] < max(hits.values()):
        sys.exit(f"'{CHOSEN}' no longer has the best hit@4; review the decision.")


if __name__ == "__main__":
    main()
