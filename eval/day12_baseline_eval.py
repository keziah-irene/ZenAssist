"""Day 12: measure the vector-only retriever on the 15 hard questions (hit@4).

Retrieval only: no reranking, no abstention threshold and no model calls. A question is a
hit if ALL its expected chunks are in the top 4, because a multi-part question cannot be
answered fully from only some of them. The looser count (any expected chunk) is reported too.
Questions: eval/day12_hard_questions.json. Results: docs/day12_baseline_results.md.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python eval/day12_baseline_eval.py
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pydantic import BaseModel, Field

from app.ingestion import DEFAULT_EMBEDDING_MODEL, EmbeddingError, VectorStoreError
from app.rag import RAG_TOP_K, retrieve_chunks
from app.retrieval import SearchResult

QUESTIONS_PATH = ROOT / "eval" / "day12_hard_questions.json"
OUTPUT_PATH = ROOT / "docs" / "day12_baseline_results.md"


class HardQuestion(BaseModel):
    """One question and the chunks that answer it."""

    id: str
    type: str
    question: str
    expected_chunks: list[str] = Field(min_length=1)


@dataclass(frozen=True)
class Outcome:
    """A question with its retrieved chunks, most relevant first."""

    item: HardQuestion
    chunks: Sequence[SearchResult]

    @property
    def ranks(self) -> dict[str, int | None]:
        """Rank of each expected chunk, or None if it was not retrieved."""
        found = {chunk.chunk_id: chunk.rank for chunk in self.chunks}
        return {chunk_id: found.get(chunk_id) for chunk_id in self.item.expected_chunks}

    @property
    def hit(self) -> bool:
        """Every expected chunk was retrieved."""
        return all(rank is not None for rank in self.ranks.values())

    @property
    def partial_hit(self) -> bool:
        """At least one expected chunk was retrieved."""
        return any(rank is not None for rank in self.ranks.values())


def load_questions(path: Path = QUESTIONS_PATH) -> list[HardQuestion]:
    """Read the labelled questions."""
    return [HardQuestion(**row) for row in json.loads(path.read_text(encoding="utf-8"))]


def rate(hits: int, total: int) -> str:
    """'14 of 15 (93.3%)'."""
    return f"{hits} of {total} ({hits / total:.1%})"


def hit_rate(outcomes: Sequence[Outcome]) -> str:
    """hit@4 over `outcomes`."""
    return rate(sum(o.hit for o in outcomes), len(outcomes))


def result_row(outcome: Outcome) -> str:
    """One row of the results table."""
    ranks = ", ".join(f"{cid} ({rank or 'missed'})" for cid, rank in outcome.ranks.items())
    retrieved = ", ".join(f"{c.chunk_id} ({c.score:.3f})" for c in outcome.chunks)
    item = outcome.item
    result = "Hit" if outcome.hit else "Miss"
    return f"| {item.id} | {item.question} | {ranks} | {retrieved} | {result} |"


def build_report(outcomes: Sequence[Outcome]) -> str:
    """The Markdown report."""
    ranks = [rank for outcome in outcomes for rank in outcome.ranks.values()]
    types = list(dict.fromkeys(o.item.type for o in outcomes))
    lines = [
        "# Day 12 – Baseline Retrieval Results (vector only)",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**hit@{RAG_TOP_K}:** {hit_rate(outcomes)}  ",
        f"**Retriever:** `retrieve_chunks()` in `app/rag.py`, top {RAG_TOP_K}, cosine similarity  ",
        f"**Embedding model:** `{DEFAULT_EMBEDDING_MODEL}`  ",
        "**Questions:** `eval/day12_hard_questions.json`",
        "",
        (
            f"**Hit:** all expected chunks are in the top {RAG_TOP_K}. The abstention threshold "
            "is not applied."
        ),
        "",
        "## Summary",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| **hit@{RAG_TOP_K} (all expected chunks)** | **{hit_rate(outcomes)}** |",
        *(
            f"| hit@{RAG_TOP_K}, {name} | {hit_rate([o for o in outcomes if o.item.type == name])} |"
            for name in types
        ),
        (
            f"| Looser: at least one expected chunk in the top {RAG_TOP_K} | "
            f"{rate(sum(o.partial_hit for o in outcomes), len(outcomes))} |"
        ),
        f"| Expected chunks found | {rate(sum(r is not None for r in ranks), len(ranks))} |",
        f"| Expected chunks ranked 1 to {RAG_TOP_K} | "
        + ", ".join(f"rank {n}: {ranks.count(n)}" for n in range(1, RAG_TOP_K + 1))
        + " |",
        "",
        "## Results",
        "",
        "| ID | Question | Expected chunk (rank) | Retrieved, best first (score) | Result |",
        "|---|---|---|---|---|",
        *(result_row(o) for o in outcomes),
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    try:
        outcomes = [Outcome(q, retrieve_chunks(q.question)) for q in load_questions()]
    except (VectorStoreError, EmbeddingError) as error:
        sys.exit(f"Baseline evaluation failed, report not written: {error}")
    OUTPUT_PATH.write_text(build_report(outcomes), encoding="utf-8")
    print(f"hit@{RAG_TOP_K}: {hit_rate(outcomes)}. Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
