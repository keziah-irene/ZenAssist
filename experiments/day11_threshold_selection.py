"""Day 11: choose the retrieval threshold below which the RAG pipeline abstains.

Scores labelled questions (Day 8 plus docs/day11_threshold_questions.md) against the real
vector store and writes docs/day11_threshold_selection.md. Rule: the highest 0.05 step that
rejects no answerable question, because a wrong rejection cannot be corrected later, while
Claude can still abstain on an unanswerable question that passes.

Run from the project root (after `python -m app.ingestion`):
    .venv312\\Scripts\\python experiments/day11_threshold_selection.py [--live]

--live also sends every question through the full pipeline (one or two model calls each).
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from day8_structured_test import QUESTIONS
from day10_search_evaluation import expected_chunk_ids, read_question_table

from app.ingestion import DEFAULT_EMBEDDING_MODEL, EmbeddingError, VectorStoreError
from app.models import Answer
from app.rag import RAG_TOP_K, retrieve_chunks
from app.rag_answer import MIN_RETRIEVAL_SCORE, generate_answer
from app.retrieval import SearchResult
from app.structured_output import StructuredOutputError

QUESTIONS_PATH = ROOT / "docs" / "day11_threshold_questions.md"
OUTPUT_PATH = ROOT / "docs" / "day11_threshold_selection.md"
CANDIDATES = tuple(step * 5 / 100 for step in range(1, 20))  # 0.05 ... 0.95
LIVE_WORKERS = 4


@dataclass(frozen=True)
class Labelled:
    """A question and the chunk IDs that answer it (empty = unanswerable)."""

    qid: str
    question: str
    expected: tuple[str, ...]


@dataclass(frozen=True)
class Scored:
    """A question with its retrieved chunks."""

    item: Labelled
    chunks: list[SearchResult]

    @property
    def score(self) -> float:
        """Best retrieval score."""
        return max((chunk.score for chunk in self.chunks), default=0.0)

    @property
    def source_found(self) -> str:
        """Whether an expected chunk was retrieved; 'n/a' if unanswerable."""
        if not self.item.expected:
            return "n/a"
        return "yes" if {c.chunk_id for c in self.chunks} & set(self.item.expected) else "no"


def load_questions(path: Path = QUESTIONS_PATH) -> list[Labelled]:
    """The Day 8 questions followed by the Day 11 ones."""
    day8 = [
        Labelled(
            f"Day 8 {q.qid}",
            q.question,
            ("#".join(q.expected_citation),) if q.expected_citation else (),
        )
        for q in QUESTIONS
    ]
    day11 = [
        Labelled(f"Day 11 {q.qid}", q.question, tuple(expected_chunk_ids(q.source)))
        for q in read_question_table(path)
    ]
    return day8 + day11


def rejected(scored: list[Scored], threshold: float, answerable: bool) -> int:
    """How many answerable (or unanswerable) questions score below `threshold`."""
    return sum(s.score < threshold for s in scored if bool(s.item.expected) == answerable)


def choose_threshold(scored: list[Scored]) -> float:
    """Highest candidate that rejects no answerable question (0.0 if there is none)."""
    return max((c for c in CANDIDATES if rejected(scored, c, answerable=True) == 0), default=0.0)


def ask_live(scored: Scored) -> Answer:
    """Full-pipeline Answer for one question."""
    return generate_answer(scored.item.question, scored.chunks, scored.item.qid)


def live_lines(scored: list[Scored], answers: list[Answer]) -> list[str]:
    """Report section comparing abstentions with the labels."""
    pairs = list(zip(scored, answers, strict=True))
    lines = [
        "## Full pipeline check (threshold, then Claude)",
        "",
        "| Questions | Total | Answered | Abstained |",
        "|---|---|---|---|",
    ]
    for name, answerable in (("Answerable", True), ("Unanswerable", False)):
        group = [a for s, a in pairs if bool(s.item.expected) == answerable]
        abstained = sum(a.abstained for a in group)
        lines.append(f"| {name} | {len(group)} | {len(group) - abstained} | {abstained} |")
    wrong = [
        f"- {s.item.qid}: {s.item.question} (score {s.score:.3f}, source retrieved: "
        f"{s.source_found}) -> {'abstained' if a.abstained else a.answer}"
        for s, a in pairs
        if a.abstained == bool(s.item.expected)
    ]
    return [*lines, "", "Results that differ from the label:", "", *(wrong or ["- None"]), ""]


def build_report(scored: list[Scored], answers: list[Answer] | None = None) -> str:
    """The Markdown evidence report."""
    good = [s for s in scored if s.item.expected]
    bad = [s for s in scored if not s.item.expected]
    chosen = choose_threshold(scored)
    lowest = min(good, key=lambda s: s.score)
    highest = max(bad, key=lambda s: s.score)
    lines = [
        "# Day 11 – Retrieval Threshold Selection",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Threshold selected by the rule:** {chosen:.2f}  ",
        (
            f"**Threshold used by the app:** {MIN_RETRIEVAL_SCORE:.2f} "
            "(`MIN_RETRIEVAL_SCORE` in `app/rag_answer.py`)  "
        ),
        f"**Embedding model:** `{DEFAULT_EMBEDDING_MODEL}`  ",
        f"**Score:** best of the top {RAG_TOP_K} chunks, 1 - cosine distance  ",
        f"**Questions:** {len(good)} answerable, {len(bad)} unanswerable (synthetic)",
        "",
        (
            "**Rule:** the highest 0.05 step that rejects no answerable question. A wrong "
            "rejection cannot be corrected later; an unanswerable question that passes can "
            "still be caught by Claude."
        ),
        "",
        "## Evidence",
        "",
        f"- Lowest answerable score: {lowest.score:.3f} ({lowest.item.question})",
        f"- Highest unanswerable score: {highest.score:.3f} ({highest.item.question})",
        "",
        "| Threshold | Answerable wrongly rejected | Unanswerable rejected |",
        "|---|---|---|",
        *(
            f"| {c:.2f}{' (selected)' if c == chosen else ''} | {rejected(scored, c, True)} of "
            f"{len(good)} | {rejected(scored, c, False)} of {len(bad)} |"
            for c in CANDIDATES
        ),
        "",
        *(live_lines(scored, answers) if answers is not None else []),
        "## Limits",
        "",
        "- All questions were used to choose the threshold, so this is not an independent test.",
        (
            f"- The lowest answerable question is only {lowest.score - chosen:.3f} above the "
            "threshold; a new question could fall below it."
        ),
        "- Choose the threshold again if the policies, chunking or embedding model change.",
        "",
        "## All scores",
        "",
        "| Best score | Label | ID | Question | Source in top 4 |",
        "|---|---|---|---|---|",
        *(
            f"| {s.score:.3f} | {'Answerable' if s.item.expected else 'Unanswerable'} | "
            f"{s.item.qid} | {s.item.question} | {s.source_found} |"
            for s in sorted(scored, key=lambda s: s.score)
        ),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Choose the retrieval threshold.")
    parser.add_argument("--live", action="store_true", help="also run the full pipeline")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        scored = [Scored(item, retrieve_chunks(item.question)) for item in load_questions()]
    except (VectorStoreError, EmbeddingError) as error:
        sys.exit(f"Threshold selection failed: {error}")
    answers = None
    if args.live:
        try:
            ask_live(max(scored, key=lambda s: s.score))  # fail fast if the model is unreachable
            with ThreadPoolExecutor(LIVE_WORKERS) as pool:
                answers = list(pool.map(ask_live, scored))
        except StructuredOutputError as error:
            sys.exit(f"Live check failed, report not written: {error}")
    OUTPUT_PATH.write_text(build_report(scored, answers), encoding="utf-8")
    chosen = choose_threshold(scored)
    print(f"Selected {chosen:.2f}; app uses {MIN_RETRIEVAL_SCORE:.2f}. Wrote {OUTPUT_PATH}")
    if chosen != MIN_RETRIEVAL_SCORE:
        sys.exit("MIN_RETRIEVAL_SCORE differs from the selected threshold; review it.")


if __name__ == "__main__":
    main()
