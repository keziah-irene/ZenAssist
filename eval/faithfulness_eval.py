"""Judge whether ZenAssist's answers to the 30 golden questions are faithful to their citations.

    question -> RAG pipeline -> answer -> judge (prompts/judge_faithfulness_v1.txt) -> verdict

The judge is CAPABLE_MODEL, so it is stronger than the model that writes the answers
(CLAUDE_MODEL). A verdict that is malformed or contradicts itself is retried once. Questions
that still fail are reported as "not judged" and never counted as faithful. Judge calls are
paced below OpenRouter's limit for new accounts, and stop if the credits run out.

Writes docs/faithfulness_results.json (answers, context, verdicts) and .md (summary).
Exit code 1 if any question was not judged. Uses the test split: a final evaluation, so do
not tune ZenAssist on these results.

Run from the project root (about 60 paid model calls):
    .venv312\\Scripts\\python eval/faithfulness_eval.py
    .venv312\\Scripts\\python eval/faithfulness_eval.py --resume         # judge only what is left
    .venv312\\Scripts\\python eval/faithfulness_eval.py --reuse-answers  # judge all again
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from golden_dataset import GoldenQuestion, load_dev_questions, load_test_questions
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.cost_logger import log_model_call
from app.rag_answer import generate_answer
from app.retrieval import SearchResult
from app.retriever_switch import retrieve_configured
from app.structured_output import (
    StructuredOutputError,
    check_response,
    describe_validation_error,
    parse_json_object,
)
from claude_client import ClaudeClientError, ask_model

PROMPT_PATH = ROOT / "prompts" / "judge_faithfulness_v1.txt"
JSON_PATH = ROOT / "docs" / "faithfulness_results.json"
REPORT_PATH = ROOT / "docs" / "faithfulness_results.md"
JUDGE_MODEL_ENV = "CAPABLE_MODEL"
JUDGE_SYSTEM_PROMPT = "You are a strict faithfulness judge. Follow the user's rules exactly."
JUDGE_MAX_TOKENS = 1500
JUDGE_ATTEMPTS = 2  # first try + one retry
ANSWER_WORKERS = 4
JUDGE_WORKERS = 2  # few, because OpenRouter reserves credit for every call in progress
JUDGE_INTERVAL_SECONDS = 3.2  # about 19 calls a minute; new accounts are limited to 20
OUT_OF_CREDITS = "HTTP 402"

PLACEHOLDER_RE = re.compile(r"\{(question_id|question|context|citations|answer)\}")
TAG_RE = re.compile(
    r"<(?=\s*/?\s*(?:question_id|question|context|citations|answer|claim_check|verdict)\b)",
    re.IGNORECASE,
)
OUTPUT_RE = re.compile(
    r"\s*<claim_check>(?P<claims>.*?)</claim_check>\s*<verdict>(?P<verdict>.*?)</verdict>\s*",
    re.DOTALL,
)
CLAIM_STATUS_RE = re.compile(r"\|\s*(SUPPORTED|UNSUPPORTED)\s*\|")


class JudgeOutputError(Exception):
    """The judge's reply was malformed or contradicted itself."""


class Verdict(BaseModel):
    """The judge's JSON verdict."""

    model_config = ConfigDict(extra="forbid", strict=True)

    question_id: str
    faithful: bool
    unsupported_claims: list[str]
    reason: str = Field(min_length=1)


class Record(BaseModel):
    """One question: ZenAssist's answer, the evidence sent to the judge, and the verdict."""

    question_id: str
    question: str
    split: str
    answer: str = ""
    citations: list[str] = []
    abstained: bool = False
    used_fallback: bool = False  # abstained only because the model output was unusable
    context: str = ""
    claim_check: str = ""
    verdict: Verdict | None = None
    judged_by: str = ""  # judge model that gave the verdict
    error: str | None = None


class JudgeGate:
    """Spaces out judge calls across threads, and blocks them once the credits run out."""

    def __init__(self) -> None:
        self.out_of_credits = threading.Event()
        self._lock = threading.Lock()
        self._next_start = 0.0

    def wait(self) -> None:
        """Wait for this call's turn."""
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next_start)
            self._next_start = start + JUDGE_INTERVAL_SECONDS
        time.sleep(start - now)


class FallbackWatcher(logging.Handler):
    """Collects the question IDs for which structured_output returned its fallback answer."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.question_ids: set[str] = set()

    def emit(self, record: logging.LogRecord) -> None:
        self.question_ids.update(re.findall(r"question_id=(\S+)", record.getMessage()))


def format_context(chunks: Sequence[SearchResult]) -> str:
    """The retrieved sections, each labelled 'doc_id section - ' as the judge prompt expects."""
    return "\n\n".join(f"{c.doc_id} {c.section} - {c.text}" for c in chunks)


def build_judge_prompt(record: Record, template: str) -> str:
    """Fill the template in one pass, escaping tags so data cannot leave its own block."""
    values = {
        "question_id": record.question_id,
        "question": record.question,
        "context": record.context,
        "citations": "\n".join(record.citations) or "none",
        "answer": record.answer,
    }
    return PLACEHOLDER_RE.sub(lambda m: TAG_RE.sub("&lt;", values[m[1]]), template)


def parse_judgement(raw: str, question_id: str) -> tuple[str, Verdict]:
    """Return the claim check and verdict, rejecting anything malformed or inconsistent."""
    match = OUTPUT_RE.fullmatch(raw)
    if match is None:
        raise JudgeOutputError("reply is not one claim_check block and one verdict block")
    try:
        verdict = Verdict.model_validate(parse_json_object(match["verdict"]))
    except ValidationError as error:
        raise JudgeOutputError(describe_validation_error(error)) from error
    except StructuredOutputError as error:
        raise JudgeOutputError(str(error)) from error
    claims = match["claims"].strip()
    statuses = CLAIM_STATUS_RE.findall(claims)
    if verdict.question_id != question_id:
        raise JudgeOutputError("verdict has the wrong question_id")
    if verdict.faithful == bool(verdict.unsupported_claims):
        raise JudgeOutputError("faithful contradicts unsupported_claims")
    if verdict.faithful == ("UNSUPPORTED" in statuses):
        raise JudgeOutputError("verdict contradicts the claim check")
    if not statuses and "no policy claims" not in claims.casefold():
        raise JudgeOutputError("claim check lists no claims")
    return claims, verdict


def answer_question(record: Record, chunks: Sequence[SearchResult]) -> Record:
    """Add ZenAssist's answer, or the error if the model call failed."""
    try:
        answer = generate_answer(record.question, chunks, record.question_id)
    except StructuredOutputError as error:
        return record.model_copy(update={"error": f"answer: {error}"})
    return record.model_copy(
        update={
            "answer": answer.answer,
            "citations": [f"{c.doc_id} {c.section}" for c in answer.citations],
            "abstained": answer.abstained,
        }
    )


def judge_record(record: Record, template: str, model: str, gate: JudgeGate) -> Record:
    """Add the judge's verdict. Records already judged or without an answer are unchanged."""
    if not record.answer or record.verdict:
        return record
    prompt = build_judge_prompt(record, template)
    problem = ""
    for _ in range(JUDGE_ATTEMPTS):
        gate.wait()
        if gate.out_of_credits.is_set():
            problem = "skipped, OpenRouter credits ran out"
            break
        started = time.perf_counter()
        try:
            response = ask_model(
                prompt,
                max_tokens=JUDGE_MAX_TOKENS,
                model=model,
                system_prompt=JUDGE_SYSTEM_PROMPT,
            )
        except ClaudeClientError as error:  # already retried by the client
            problem = str(error)
            if OUT_OF_CREDITS in problem:
                gate.out_of_credits.set()
            break
        log_model_call(
            request_id=f"judge-{record.question_id}",
            model=response.model,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            latency_ms=round((time.perf_counter() - started) * 1000),
        )
        try:
            claims, verdict = parse_judgement(check_response(response), record.question_id)
        except (JudgeOutputError, StructuredOutputError) as error:
            problem = str(error)
            continue
        return record.model_copy(
            update={
                "claim_check": claims, "verdict": verdict, "judged_by": model, "error": None
            }
        )
    return record.model_copy(update={"error": f"judge: {problem}"})


def generate_records(questions: Sequence[GoldenQuestion]) -> list[Record]:
    """Answer every question with the configured RAG pipeline."""
    # Retrieval is local and shares one embedder, so only the model calls run in parallel.
    retrieved = [retrieve_configured(q.question) for q in questions]
    records = [
        Record(
            question_id=q.id, question=q.question, split=q.split, context=format_context(chunks)
        )
        for q, chunks in zip(questions, retrieved, strict=True)
    ]
    watcher = FallbackWatcher()
    logger = logging.getLogger("app.structured_output")
    logger.addHandler(watcher)
    try:
        with ThreadPoolExecutor(ANSWER_WORKERS) as pool:
            answered = list(pool.map(answer_question, records, retrieved))
    finally:
        logger.removeHandler(watcher)
    return [
        r.model_copy(update={"used_fallback": r.question_id in watcher.question_ids})
        for r in answered
    ]


def load_records(
    path: Path, questions: Sequence[GoldenQuestion], keep_judged_by: str | None = None
) -> list[Record]:
    """Saved answers, which must cover exactly these questions.

    Old verdicts are removed, except those given by the model `keep_judged_by`.
    """
    records = [Record.model_validate(item) for item in json.loads(path.read_text("utf-8"))]
    if [(r.question_id, r.question) for r in records] != [(q.id, q.question) for q in questions]:
        raise ValueError(f"{path} does not match the golden questions")
    missing = [r.question_id for r in records if not r.answer]
    if missing:
        raise ValueError(f"No saved answer for {', '.join(missing)}; run without options")
    cleared = {"claim_check": "", "verdict": None, "judged_by": "", "error": None}
    return [
        r if r.verdict and r.judged_by == keep_judged_by else r.model_copy(update=cleared)
        for r in records
    ]


def count(records: Sequence[Record], keep: Callable[[Record], bool] = lambda _: True) -> str:
    """'faithful | unfaithful | not judged | total' cells for the records to keep."""
    kept = [r for r in records if keep(r)]
    verdicts = [r.verdict.faithful for r in kept if r.verdict]
    return (
        f"{verdicts.count(True)} | {verdicts.count(False)} | "
        f"{len(kept) - len(verdicts)} | {len(kept)}"
    )


def cell(text: str) -> str:
    """Text made safe for one Markdown table cell."""
    return " ".join(text.split()).replace("|", "\\|")


def result_row(record: Record) -> str:
    """One row of the results table."""
    verdict = record.verdict
    if verdict is None:
        result, claims, reason = "NOT JUDGED", "-", record.error or "-"
    else:
        result = "Faithful" if verdict.faithful else "**Unfaithful**"
        claims = "; ".join(verdict.unsupported_claims) or "none"
        reason = verdict.reason
    note = " (fallback)" if record.used_fallback else " (abstained)" if record.abstained else ""
    return (
        f"| {record.question_id} | {cell(record.question)} | {cell(record.answer) or '-'}{note} | "
        f"{result} | {cell(claims)} | {cell(reason)} |"
    )


def build_report(records: Sequence[Record], model: str) -> str:
    """The Markdown summary and per-question results."""
    unfaithful = [r.question_id for r in records if r.verdict and not r.verdict.faithful]
    unjudged = [r.question_id for r in records if r.verdict is None]
    lines = [
        "# Faithfulness Results (30 Golden Questions)",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Judge:** `{model}` with `{PROMPT_PATH.name}`  ",
        f"**Unfaithful:** {', '.join(unfaithful) or 'none'}  ",
        f"**Not judged:** {', '.join(unjudged) or 'none'}",
        "",
        "## Summary",
        "",
        "| Answers | Faithful | Unfaithful | Not judged | Total |",
        "|---|---|---|---|---|",
        f"| All | {count(records)} |",
        f"| Answered | {count(records, lambda r: bool(r.answer) and not r.abstained)} |",
        f"| Abstained | {count(records, lambda r: r.abstained)} |",
        f"| Development split | {count(records, lambda r: r.split == 'dev')} |",
        f"| Test split | {count(records, lambda r: r.split == 'test')} |",
        "",
        (
            "Faithful means every claim is supported by the cited policy text. It does not mean "
            "the answer is correct or complete: an abstention makes no claims, so it counts as "
            "faithful even if the policies hold the answer. The Answered row is the better "
            "measure. These are an LLM's verdicts and need a human spot check."
        ),
        "",
        "## Results",
        "",
        "| ID | Question | Answer | Verdict | Unsupported claims | Reason |",
        "|---|---|---|---|---|---|",
        *(result_row(record) for record in records),
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Judge the faithfulness of ZenAssist answers.")
    saved = parser.add_mutually_exclusive_group()
    saved.add_argument(
        "--resume", action="store_true", help="judge only the saved answers without a verdict"
    )
    saved.add_argument("--reuse-answers", action="store_true", help="judge all saved answers again")
    args = parser.parse_args(argv)
    model = os.getenv(JUDGE_MODEL_ENV, "").strip()
    if not model:
        sys.exit(f"Set {JUDGE_MODEL_ENV} in .env: it is the judge model.")

    template = PROMPT_PATH.read_text(encoding="utf-8")
    questions = [*load_dev_questions(), *load_test_questions()]
    if args.resume or args.reuse_answers:
        try:
            records = load_records(JSON_PATH, questions, model if args.resume else None)
        except (OSError, ValueError) as error:
            sys.exit(f"Cannot reuse answers: {error}")
    else:
        records = generate_records(questions)

    gate = JudgeGate()
    with ThreadPoolExecutor(JUDGE_WORKERS) as pool:
        judged = list(pool.map(lambda r: judge_record(r, template, model, gate), records))

    if not any(record.verdict for record in judged):  # e.g. offline: keep any earlier results
        sys.exit(f"No answer was judged; nothing written. {judged[0].error}")

    data = [record.model_dump() for record in judged]
    JSON_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(build_report(judged, model), encoding="utf-8")
    print("faithful | unfaithful | not judged | total")
    print(count(judged))
    if gate.out_of_credits.is_set():
        print("OpenRouter credits ran out. Add credits, then run again with --resume.")
    if any(record.verdict is None for record in judged):
        sys.exit(1)


if __name__ == "__main__":
    main()
