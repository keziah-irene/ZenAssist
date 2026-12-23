"""Day 8 structured-output run: 20 policy questions through get_structured_answer().

Each question is sent with its policy context to app/structured_output.py, which
validates the reply against the Answer model, retries once, and falls back to a
safe abstained Answer if the retry also fails.

How each result is classified (from what get_structured_answer actually did):
    - Valid first try        : no retry warning and no fallback error was logged
    - Valid after retry      : one retry warning, no fallback error
    - Failed (fallback used) : the fallback error was logged
    - API error              : the model call itself failed (not retried, not counted
                               as one of the three categories)
structured_output logs one WARNING when it retries and one ERROR when it returns the
fallback, each tagged with the question_id. This script captures those log records;
it does not change structured_output.py.

Context is read from data/policies at run time (read-only), so it matches the
policy text exactly. Expected citations are used only for the report; they are
never sent to the model.

Reads:  data/policies/*.md
Writes: docs/day8_results.md

Run from the project root:
    .venv\\Scripts\\python experiments/day8_structured_test.py
"""

from __future__ import annotations

import logging
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import structured_output as so
from app.models import Answer
from claude_client import DEFAULT_MAX_TOKENS, ClaudeClientError, load_config

POLICY_DIR = ROOT / "data" / "policies"
RESULTS_PATH = ROOT / "docs" / "day8_results.md"

VALID_FIRST_TRY = "Valid first try"
VALID_AFTER_RETRY = "Valid after retry"
FAILED_FALLBACK = "Failed (fallback used)"
API_ERROR = "API error"
CATEGORIES = (VALID_FIRST_TRY, VALID_AFTER_RETRY, FAILED_FALLBACK)

SECTION_LINE = re.compile(r"^(\d+\.\d+)\s+(.*)$")


@dataclass(frozen=True)
class PolicyQuestion:
    """One test question, the policy sections sent as context, and the expected citation."""

    qid: str
    question: str
    kind: str  # Answerable, Multi-step or Unanswerable
    context_sections: tuple[tuple[str, str], ...]  # (doc_id, section) pairs sent as context
    expected_citation: tuple[str, str] | None  # None for unanswerable questions


# Q1-Q13 come from Appendix B of the capstone guide (Q14 is a tool lookup, not used here).
# Q15-Q21 are extra answerable questions covering the policies Appendix B does not use.
# Unanswerable questions get a related section that does NOT contain the answer.
QUESTIONS: tuple[PolicyQuestion, ...] = (
    PolicyQuestion("Q1", "How many annual leave days do I get each year?", "Answerable",
                 (("POL-HR-001", "1.1"),), ("POL-HR-001", "1.1")),
    PolicyQuestion("Q2", "Can I carry forward unused leave?", "Answerable",
                 (("POL-HR-001", "1.2"),), ("POL-HR-001", "1.2")),
    PolicyQuestion("Q3", "Do I need a medical certificate for 2 days of sick leave?", "Answerable",
                 (("POL-HR-001", "2.1"),), ("POL-HR-001", "2.1")),
    PolicyQuestion("Q4", "How long is paternity leave?", "Answerable",
                 (("POL-HR-001", "3.1"),), ("POL-HR-001", "3.1")),
    PolicyQuestion("Q5", "How many days a week can I work from home?", "Answerable",
                 (("POL-HR-002", "2.1"),), ("POL-HR-002", "2.1")),
    PolicyQuestion("Q6", "What is the minimum password length?", "Answerable",
                 (("POL-IT-002", "1.1"),), ("POL-IT-002", "1.1")),
    PolicyQuestion("Q7", "Do I need approval before booking a flight?", "Answerable",
                 (("POL-FIN-001", "2.1"),), ("POL-FIN-001", "2.1")),
    PolicyQuestion("Q8", "What is the hotel cap in Pune?", "Multi-step",
                 (("POL-FIN-001", "3.2"),), ("POL-FIN-001", "3.2")),
    PolicyQuestion("Q9", "Can I work from Dubai for a month?", "Multi-step",
                 (("POL-HR-002", "3.1"),), ("POL-HR-002", "3.1")),
    PolicyQuestion("Q10", "Can I claim a cab to the airport?", "Multi-step",
                 (("POL-FIN-001", "4.1"),), ("POL-FIN-001", "4.1")),
    PolicyQuestion("Q11", "What is the ESOP vesting schedule?", "Unanswerable",
                 (("POL-HR-001", "1.1"),), None),
    PolicyQuestion("Q12", "Can I expense my gym membership?", "Unanswerable",
                 (("POL-FIN-001", "4.1"),), None),
    PolicyQuestion("Q13", "Is there a sabbatical policy?", "Unanswerable",
                 (("POL-HR-001", "3.1"),), None),
    PolicyQuestion("Q15", "Who approves a purchase of Rs 30,000?", "Answerable",
                 (("POL-FIN-002", "3.1"),), ("POL-FIN-002", "3.1")),
    PolicyQuestion("Q16", "Do I have to declare a gift worth Rs 3,000 from a vendor?", "Answerable",
                 (("POL-HR-003", "3.1"),), ("POL-HR-003", "3.1")),
    PolicyQuestion("Q17", "How long is the probation period?", "Answerable",
                 (("POL-HR-004", "3.1"),), ("POL-HR-004", "3.1")),
    PolicyQuestion("Q18", "When are performance reviews held?", "Answerable",
                 (("POL-HR-005", "1.1"),), ("POL-HR-005", "1.1")),
    PolicyQuestion("Q19", "How many failed sign-in attempts lock my account?", "Answerable",
                 (("POL-IT-002", "1.4"),), ("POL-IT-002", "1.4")),
    PolicyQuestion("Q20", "How is data without a label classified?", "Answerable",
                 (("POL-IT-003", "1.2"),), ("POL-IT-003", "1.2")),
    PolicyQuestion("Q21", "How quickly must I report a phishing email?", "Multi-step",
                 (("POL-SEC-001", "1.1"), ("POL-SEC-001", "2.1")), ("POL-SEC-001", "2.1")),
)


@dataclass
class RunResult:
    """What happened for one question."""

    test: PolicyQuestion
    category: str
    answer: Answer | None = None
    failure_types: list[str] = field(default_factory=list)  # e.g. StructuredOutputError
    error: str | None = None  # API error message, if any

    @property
    def fallback_used(self) -> bool:
        return self.category == FAILED_FALLBACK

    @property
    def expected_cited(self) -> str:
        """'yes' / 'no' for answerable questions; 'n/a' when there is no expected citation."""
        if self.test.expected_citation is None or self.answer is None:
            return "n/a"
        doc_id, section = self.test.expected_citation
        cited = {(c.doc_id, c.section) for c in self.answer.citations}
        return "yes" if (doc_id, section) in cited else "no"


# ---------- context from the policy files (read-only) ----------


def read_section(doc_id: str, section: str, policy_dir: Path = POLICY_DIR) -> str:
    """Return the text of one numbered section (e.g. '1.1') from data/policies/<doc_id>.md.

    A section starts with its number and continues over wrapped lines until the
    next numbered line, heading or blank line.
    """
    path = policy_dir / f"{doc_id}.md"
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    for index, line in enumerate(lines):
        match = SECTION_LINE.match(line.strip())
        if match and match.group(1) == section:
            parts = [match.group(2).strip()]
            for following in lines[index + 1 :]:
                stripped = following.strip()
                if not stripped or stripped.startswith("#") or SECTION_LINE.match(stripped):
                    break
                parts.append(stripped)
            return " ".join(parts)
    raise ValueError(f"Section {section} not found in {path.name}")


def build_context(sections: tuple[tuple[str, str], ...], policy_dir: Path = POLICY_DIR) -> str:
    """Format sections as 'POL-HR-001 1.1 - text' lines, the format used on Day 7."""
    return "\n".join(
        f"{doc_id} {section} - {read_section(doc_id, section, policy_dir)}"
        for doc_id, section in sections
    )


# ---------- running and classifying ----------


class _RecordCollector(logging.Handler):
    """Keep the structured_output log records so the outcome can be classified."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def classify(records: list[logging.LogRecord]) -> str:
    """Classify one call from its structured_output log records."""
    if any(r.levelno >= logging.ERROR for r in records):
        return FAILED_FALLBACK
    if any(r.levelno == logging.WARNING for r in records):
        return VALID_AFTER_RETRY
    return VALID_FIRST_TRY


def failure_types(records: list[logging.LogRecord]) -> list[str]:
    """Failure class names logged by structured_output (e.g. TruncatedResponseError).

    The log call passes (attempt, [tokens,] question_id, failure, reason); failure is
    the second-to-last argument. Raw model output is never in these records.
    """
    return [str(r.args[-2]) for r in records if isinstance(r.args, tuple) and len(r.args) >= 2]


def run_question(test: PolicyQuestion, max_tokens: int = DEFAULT_MAX_TOKENS) -> RunResult:
    """Send one question through get_structured_answer and classify the outcome."""
    collector = _RecordCollector()
    so.logger.addHandler(collector)
    try:
        answer = so.get_structured_answer(
            test.question, build_context(test.context_sections),
            question_id=test.qid, max_tokens=max_tokens,
        )
    except so.StructuredOutputError as exc:
        return RunResult(test, API_ERROR, error=str(exc))
    finally:
        so.logger.removeHandler(collector)
    return RunResult(test, classify(collector.records), answer, failure_types(collector.records))


def run_all(questions: tuple[PolicyQuestion, ...] = QUESTIONS) -> list[RunResult]:
    results = []
    for test in questions:
        result = run_question(test)
        results.append(result)
        print(f"{test.qid:<4} {result.category:<24} fallback={'yes' if result.fallback_used else 'no'}")
    return results


# ---------- report ----------


def _cell(text: str) -> str:
    """Make text safe for one Markdown table cell."""
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def format_citations(answer: Answer | None) -> str:
    if answer is None or not answer.citations:
        return "[]"
    return ", ".join(f"{c.doc_id} {c.section}" for c in answer.citations)


def summarize(results: list[RunResult]) -> Counter[str]:
    return Counter(result.category for result in results)


def render_markdown(results: list[RunResult], model: str, run_date: str) -> str:
    total = len(results)
    counts = summarize(results)
    schema_valid = counts[VALID_FIRST_TRY] + counts[VALID_AFTER_RETRY]

    lines = [
        "# Day 8 – Structured Output Results",
        "",
        f"**Run date:** {run_date}  ",
        f"**Model:** `{model}` (CLAUDE_MODEL, via OpenRouter)  ",
        (f"**Settings:** temperature 0, max_tokens {DEFAULT_MAX_TOKENS} "
        f"(doubled on a retry after truncation), at most {so.MAX_ATTEMPTS} attempts  "),
        ("**Script:** `experiments/day8_structured_test.py` → `app/structured_output.py` "
        "(`get_structured_answer`)  "),
        ("**Validation:** every reply parsed with `json.loads` and validated with "
        "`Answer.model_validate`; the fallback is a validated abstained `Answer`."),
        "",
        ("Questions Q1–Q13 are from Appendix B of the capstone guide (Q14 is a tool lookup and "
        "is not part of this test). Q15–Q21 are extra answerable questions. Context is read "
        "word for word from `data/policies`. Unanswerable questions get a related section that "
        "does not contain the answer."),
        "",
        "## Summary",
        "",
        "| Category | Count | Share |",
        "|---|---|---|",
    ]
    for category in CATEGORIES:
        lines.append(f"| {category} | {counts[category]} | {_percent(counts[category], total)} |")
    if counts[API_ERROR]:
        lines.append(f"| {API_ERROR} (not classified) | {counts[API_ERROR]} | "
                     f"{_percent(counts[API_ERROR], total)} |")
    lines += [
        f"| **Total** | **{total}** | |",
        "",
        (f"- **Schema-valid first try:** {counts[VALID_FIRST_TRY]}/{total} "
        f"({_percent(counts[VALID_FIRST_TRY], total)})"),
        f"- **Schema-valid after retry:** {schema_valid}/{total} ({_percent(schema_valid, total)})",
        f"- **Fallback used:** {counts[FAILED_FALLBACK]}",
        "",
        "## Results",
        "",
        ("| ID | Type | Question | Result | Fallback used | Failure logged | Abstained | "
        "Confidence | Citations | Expected citation | Expected cited | Answer |"),
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        expected = " ".join(r.test.expected_citation) if r.test.expected_citation else "none"
        answer = r.answer
        lines.append(
            "| " + " | ".join(_cell(value) for value in (
                r.test.qid,
                r.test.kind,
                r.test.question,
                r.category,
                "yes" if r.fallback_used else "no",
                ", ".join(r.failure_types) or "none",
                "n/a" if answer is None else str(answer.abstained).lower(),
                "n/a" if answer is None else answer.confidence,
                format_citations(answer),
                expected,
                r.expected_cited,
                answer.answer if answer is not None else f"API error: {r.error}",
            )) + " |"
        )
    lines += [
        "",
        ("**Columns:** *Result* comes from what `get_structured_answer` logged (retry warning / "
        "fallback error). *Failure logged* is the failure type of each failed attempt; raw model "
        "output is never logged or shown. *Expected cited* checks whether the citations include "
        "the expected policy section; it is a quality note, not part of the schema result."),
        "",
    ]
    return "\n".join(lines)


def _percent(count: int, total: int) -> str:
    return f"{count / total:.0%}" if total else "n/a"


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        model = load_config().model
    except ClaudeClientError as exc:
        sys.exit(f"Configuration error: {exc}")
    results = run_all()
    RESULTS_PATH.write_text(
        render_markdown(results, model, date.today().isoformat()), encoding="utf-8"
    )
    counts = summarize(results)
    print("\n" + ", ".join(f"{c}: {counts[c]}" for c in (*CATEGORIES, API_ERROR)))
    print(f"Saved {RESULTS_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
