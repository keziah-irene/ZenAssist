"""Day 11: run 15 questions through POST /ask and check the answers, not just the status.

Uses the real vector store and model, through the FastAPI app in this process. Retrieval is
only observed, so citations are compared with the chunks each request really used.
Questions and expected facts: eval/day11_rag_questions.json. Results:
docs/day11_rag_results.md. Exit code 1 if any check fails.

Run from the project root:
    .venv312\\Scripts\\python eval/day11_rag_eval.py
"""

from __future__ import annotations

import json
import logging
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from app import rag_answer
from app.main import app
from app.models import Answer
from app.retrieval import SearchResult
from app.section_parser import parse_policy_sections

QUESTIONS_PATH = ROOT / "eval" / "day11_rag_questions.json"
OUTPUT_PATH = ROOT / "docs" / "day11_rag_results.md"
NOT_FOUND = "I could not find this in the current policies."
UNAVAILABLE = 503
MAX_TRIES = 12  # per question, for network outages only
RETRY_WAIT_SECONDS = 5.0

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
INLINE_CITATION_RE = re.compile(r"\[(POL-[A-Z]+-\d{3} \d+\.\d+)\]")


class EvalQuestion(BaseModel):
    """A question, the clause that answers it (None = unanswerable) and expected facts."""

    id: str
    question: str
    source: str | None
    facts: list[str]  # case-insensitive regular expressions the answer must match


@dataclass(frozen=True)
class Outcome:
    """What one /ask request returned and the evidence behind it."""

    question: EvalQuestion
    status: int
    body: dict[str, Any]
    chunks: list[SearchResult]
    used_fallback: bool  # the model output was unusable twice, so abstaining proves nothing


@dataclass
class Review:
    """An Outcome with its failed checks."""

    outcome: Outcome
    failures: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


class FallbackWatcher(logging.Handler):
    """Notes when structured_output gives up and returns its fallback (logged as ERROR)."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.seen = False

    def emit(self, record: logging.LogRecord) -> None:
        self.seen = True


def load_questions(path: Path = QUESTIONS_PATH) -> list[EvalQuestion]:
    """Read the question file."""
    return [EvalQuestion.model_validate(item) for item in json.loads(path.read_text("utf-8"))]


def load_policy_text() -> dict[str, str]:
    """Clause text by 'doc_id section', read from data/policies (not the vector store)."""
    return {f"{s.doc_id} {s.section}": s.text for s in parse_policy_sections()}


def ask(client: TestClient, question: EvalQuestion) -> Outcome:
    """Send one question to /ask, waiting and retrying while the provider is unreachable."""
    retrieved: list[SearchResult] = []
    real_retrieve = rag_answer.retrieve_configured

    def observe(*args: Any) -> list[SearchResult]:
        retrieved[:] = real_retrieve(*args)
        return list(retrieved)

    watcher = FallbackWatcher()
    logger = logging.getLogger("app.structured_output")
    logger.addHandler(watcher)
    try:
        with patch.object(rag_answer, "retrieve_configured", observe):
            for attempt in range(1, MAX_TRIES + 1):
                response = client.post("/ask", json={"text": question.question})
                if response.status_code != UNAVAILABLE or attempt == MAX_TRIES:
                    break
                time.sleep(RETRY_WAIT_SECONDS)
    finally:
        logger.removeHandler(watcher)
    return Outcome(question, response.status_code, response.json(), retrieved, watcher.seen)


def check_abstained(answer: Answer) -> list[str]:
    """Problems with the answer to an unanswerable question."""
    problems = []
    if not answer.abstained:
        problems.append("did not abstain")
    if answer.answer != NOT_FOUND:
        problems.append("answer is not the exact not-found text")
    if answer.citations:
        problems.append("has citations")
    if answer.confidence != "low":
        problems.append("confidence is not low")
    return problems


def check_citations(
    cited: list[str], chunks: list[SearchResult], policy: dict[str, str]
) -> list[str]:
    """Problems with cited clauses: each must be retrieved, exist and match the policy file."""
    retrieved = {f"{c.doc_id} {c.section}": c.text for c in chunks}
    problems = []
    for source in cited:
        if source not in retrieved:
            problems.append(f"{source} was not retrieved")
        if source not in policy:
            problems.append(f"{source} does not exist in the policies")
        elif source in retrieved and retrieved[source] not in policy[source]:
            problems.append(f"{source} chunk text differs from the policy")
    return problems


def check_answered(
    question: EvalQuestion, answer: Answer, chunks: list[SearchResult], policy: dict[str, str]
) -> list[str]:
    """Problems with the answer to an answerable question."""
    if answer.abstained:
        found = question.source in {f"{c.doc_id} {c.section}" for c in chunks}
        return [f"abstained (source clause {'was' if found else 'was NOT'} retrieved)"]

    cited = [f"{c.doc_id} {c.section}" for c in answer.citations]
    text = INLINE_CITATION_RE.sub("", answer.answer).strip()
    problems = [
        f"missing expected fact: {fact}"
        for fact in question.facts
        if not re.search(fact, text, re.IGNORECASE)
    ]
    if question.source not in cited:
        problems.append(f"does not cite {question.source}")
    if INLINE_CITATION_RE.findall(answer.answer) != cited:
        problems.append("citations in the text differ from the citations field")
    problems += check_citations(cited, chunks, policy)
    evidence = " ".join([question.question, *(policy.get(source, "") for source in cited)])
    unsupported = set(NUMBER_RE.findall(text)) - set(NUMBER_RE.findall(evidence))
    if unsupported:
        problems.append(f"numbers not in the cited text: {', '.join(sorted(unsupported))}")
    return problems


def review(outcome: Outcome, policy: dict[str, str]) -> Review:
    """Check one outcome in full."""
    if outcome.status != 200:
        return Review(outcome, [f"HTTP {outcome.status}"])
    try:
        answer = Answer.model_validate(outcome.body)
    except ValidationError:
        return Review(outcome, ["response is not a valid Answer"])
    if outcome.question.source is None:
        problems = check_abstained(answer)
    else:
        problems = check_answered(outcome.question, answer, outcome.chunks, policy)
    if outcome.used_fallback:
        problems.append("model output was unusable twice (fallback answer)")
    return Review(outcome, problems, [f"{c.doc_id} {c.section}" for c in answer.citations])


def best_score(outcome: Outcome) -> float:
    """Highest retrieval score for the question."""
    return max((chunk.score for chunk in outcome.chunks), default=0.0)


def abstained_by(outcome: Outcome) -> str:
    """Which abstention rule applied, or '-' if the question was answered."""
    if not outcome.body.get("abstained"):
        return "-"
    return "Threshold" if best_score(outcome) < rag_answer.MIN_RETRIEVAL_SCORE else "Claude"


def summary_row(item: Review) -> str:
    """One row of the results table."""
    q = item.outcome.question
    result = "PASS" if item.passed else "FAIL: " + "; ".join(item.failures).replace("|", "\\|")
    return (
        f"| {q.id} | {q.question} | {q.source or 'Abstain'} | "
        f"{', '.join(item.citations) or 'none'} | {best_score(item.outcome):.3f} | "
        f"{abstained_by(item.outcome)} | {result} |"
    )


def review_lines(item: Review, policy: dict[str, str]) -> list[str]:
    """The answer next to the policy text of each citation, for reading side by side."""
    q = item.outcome.question
    chunks = ", ".join(f"{c.chunk_id} ({c.score:.3f})" for c in item.outcome.chunks)
    return [
        "",
        f"### {q.id} – {q.question}",
        "",
        f"- **Answer:** {item.outcome.body.get('answer', '-')}",
        *(f"- **Policy {source}:** {policy.get(source, 'NOT FOUND')}" for source in item.citations),
        f"- **Retrieved:** {chunks}",
    ]


def build_report(reviews: list[Review], policy: dict[str, str]) -> str:
    """The Markdown results report."""
    good = [r for r in reviews if r.outcome.question.source is not None]
    bad = [r for r in reviews if r.outcome.question.source is None]
    lines = [
        "# Day 11 – RAG Pipeline Results (15 Questions)",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        "**Questions:** `eval/day11_rag_questions.json`, sent to `POST /ask`  ",
        f"**Answerable passed:** {sum(r.passed for r in good)} of {len(good)}  ",
        f"**Unanswerable passed:** {sum(r.passed for r in bad)} of {len(bad)}  ",
        (
            f"**Retrieval threshold used:** {rag_answer.MIN_RETRIEVAL_SCORE:.2f} (evidence: "
            "`docs/day11_threshold_selection.md`)"
        ),
        "",
        (
            "An answer passes only if it states the expected facts, cites the expected clause, "
            "every cited clause was retrieved for that request and matches the policy file, and "
            "every number in it appears in the cited text or the question. An abstention passes "
            "only with the exact text, no citations and low confidence."
        ),
        "",
        "| ID | Question | Expected | Cited | Best score | Abstained by | Result |",
        "|---|---|---|---|---|---|---|",
        *(summary_row(item) for item in reviews),
        "",
        "## Answers and cited policy text",
        "",
        "Policy text is read from `data/policies/`, not from the vector store.",
    ]
    for item in reviews:
        lines += review_lines(item, policy)
    return "\n".join(lines) + "\n"


def main() -> None:
    policy = load_policy_text()
    client = TestClient(app)
    outcomes = []
    for question in load_questions():
        outcome = ask(client, question)
        if outcome.status == UNAVAILABLE:
            sys.exit(f"{question.id}: /ask stayed unavailable; results not written")
        outcomes.append(outcome)
    reviews = [review(outcome, policy) for outcome in outcomes]
    OUTPUT_PATH.write_text(build_report(reviews, policy), encoding="utf-8")
    for item in reviews:
        print(item.outcome.question.id, "PASS" if item.passed else f"FAIL {item.failures}")
    if not all(item.passed for item in reviews):
        sys.exit(1)


if __name__ == "__main__":
    main()
