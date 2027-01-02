"""Judge whether ZenAssist's answers to the 30 golden questions are faithful to their citations.

    question -> RAG pipeline -> answer -> judge (prompts/judge_faithfulness_v2.txt) -> verdict

The primary judge is CAPABLE_MODEL. JUDGE_FALLBACK_MODEL (optional) is used only when the
primary has a temporary provider or rate-limit failure. A verdict that is malformed or
contradicts itself is retried once. Questions that still fail stay "not_judged": they are
never counted as faithful or unfaithful.

Progress is saved after every question to docs/faithfulness_results.json (answers, context,
verdicts) and .md (summary), so running the script again continues where it stopped: saved
answers and verdicts from this judge and prompt are kept. Before verdicts are replaced (another
primary judge or judge prompt, --rejudge or --regenerate), the old files are copied to
docs/faithfulness_backups/. The evidence for prompt v2 is in docs/judge_v2_comparison.md.

Requests are sent one at a time, in batches of 5 questions. The run stops when no request can
succeed: daily free quota or credits used up, API key rejected, or no connection. Exit code 1
if any question was not judged. Uses the test split: a final evaluation, so do not tune
ZenAssist on these results.

Run from the project root:
    .venv312\\Scripts\\python eval/faithfulness_eval.py               # start or continue
    .venv312\\Scripts\\python eval/faithfulness_eval.py --delay 6     # slower
    .venv312\\Scripts\\python eval/faithfulness_eval.py --rejudge     # judge all again
    .venv312\\Scripts\\python eval/faithfulness_eval.py --regenerate  # new answers too
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from golden_dataset import GoldenQuestion, load_dev_questions, load_test_questions
from pydantic import BaseModel, ConfigDict, Field, ValidationError, computed_field

from app.cost_logger import log_model_call
from app.rag import format_source
from app.rag_answer import generate_answer
from app.retrieval import SearchResult
from app.retriever_switch import retrieve_configured
from app.structured_output import (
    StructuredOutputError,
    check_response,
    describe_validation_error,
    parse_json_object,
)
from claude_client import ClaudeClientError, ModelResponse, ask_model, backoff_delay

logger = logging.getLogger(__name__)

PROMPT_PATH = ROOT / "prompts" / "judge_faithfulness_v2.txt"
FIRST_PROMPT = "judge_faithfulness_v1.txt"  # used for verdicts saved without a prompt name
JSON_PATH = ROOT / "docs" / "faithfulness_results.json"
REPORT_PATH = ROOT / "docs" / "faithfulness_results.md"
BACKUP_FOLDER = "faithfulness_backups"  # next to the results
JUDGE_MODEL_ENV = "CAPABLE_MODEL"
FALLBACK_MODEL_ENV = "JUDGE_FALLBACK_MODEL"
JUDGE_SYSTEM_PROMPT = "You are a strict faithfulness judge. Follow the user's rules exactly."
JUDGE_MAX_TOKENS = 4000  # reasoning judges spend part of this before replying
JUDGE_ATTEMPTS = 2  # replies per question and model: first try + one retry if unusable
API_ATTEMPTS = 3  # requests per reply, when the failure is temporary
API_BACKOFF_SECONDS = 5.0  # waits about 5 s, then 10 s
API_MAX_WAIT_SECONDS = 65.0  # covers a per-minute limit; for longer waits give up
DEFAULT_BATCH_SIZE = 5
DEFAULT_DELAY_SECONDS = 3.2  # about 19 requests a minute; free models allow 20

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
    primary_judge: str = ""  # primary judge of that run; differs from judged_by for a fallback
    judge_prompt: str = ""  # prompt file of the verdict; empty in results saved before v2
    error: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def status(self) -> str:
        """faithful, unfaithful or not_judged. A failure is always not_judged."""
        if self.verdict is None:
            return "not_judged"
        return "faithful" if self.verdict.faithful else "unfaithful"


@dataclass
class EvalRun:
    """The judge models, request pacing and counters of one run."""

    primary: str
    fallback: str | None = None
    delay: float = DEFAULT_DELAY_SECONDS
    api_failures: int = 0
    new_verdicts: int = 0
    primary_paused: bool = False  # use the fallback for the rest of this batch
    stop_reason: str | None = None  # set when no further request can succeed
    _next_start: float = field(default=0.0, repr=False)

    def wait(self) -> None:
        """Keep at least `delay` seconds between the starts of two requests."""
        now = time.monotonic()
        start = max(now, self._next_start)
        self._next_start = start + self.delay
        time.sleep(start - now)

    def models(self) -> list[str]:
        """The judge models to try, in order."""
        if self.fallback is None:
            return [self.primary]
        return [self.fallback] if self.primary_paused else [self.primary, self.fallback]

    def record_failure(self, question_id: str, model: str, error: ClaudeClientError) -> None:
        """Count and log one failed request. The message has no prompt, answer or key."""
        self.api_failures += 1
        logger.warning(
            "Request failed. question_id=%s model=%s status=%s reason=%s",
            question_id, model, error.status_code, error,
        )


class FallbackWatcher(logging.Handler):
    """Collects the question IDs for which structured_output returned its fallback answer."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.question_ids: set[str] = set()

    def emit(self, record: logging.LogRecord) -> None:
        self.question_ids.update(re.findall(r"question_id=(\S+)", record.getMessage()))


def format_context(chunks: Sequence[SearchResult]) -> str:
    """The retrieved sections as ZenAssist saw them, labelled as the judge prompt expects."""
    return "\n\n".join(format_source(chunk) for chunk in chunks)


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


def stop_reason_for(error: ClaudeClientError) -> str | None:
    """Why the whole run must stop, or None if other requests may still succeed.

    The daily quota covers all free models, so it also rules out the fallback.
    """
    if error.daily_quota:
        return "daily free-model quota used up"
    if error.offline:
        return "no connection to OpenRouter"
    return {401: "API key rejected", 402: "OpenRouter credits used up"}.get(error.status_code or 0)


def allows_fallback(error: ClaudeClientError) -> bool:
    """True for temporary failures, and for a model its provider cannot serve now (404)."""
    unavailable = error.status_code == 404 and "Provider returned error" in str(error)
    return error.retryable or unavailable


def retry_wait(error: ClaudeClientError, attempt: int) -> float | None:
    """Seconds to wait before trying again, or None to give up."""
    if not error.retryable or attempt >= API_ATTEMPTS:
        return None
    if error.retry_after is None:
        return backoff_delay(attempt, API_BACKOFF_SECONDS, API_MAX_WAIT_SECONDS)
    return error.retry_after if error.retry_after <= API_MAX_WAIT_SECONDS else None


def request_judgement(prompt: str, question_id: str, model: str, run: EvalRun) -> ModelResponse:
    """Send one judge request, retrying temporary failures. Raises the last ClaudeClientError."""
    attempt = 1
    while True:
        run.wait()
        started = time.perf_counter()
        try:
            response = ask_model(
                prompt,
                max_tokens=JUDGE_MAX_TOKENS,
                model=model,
                system_prompt=JUDGE_SYSTEM_PROMPT,
                max_attempts=1,  # retried here, so that every request is paced and counted
            )
        except ClaudeClientError as error:
            run.record_failure(question_id, model, error)
            wait = retry_wait(error, attempt)
            if wait is None:
                raise
            time.sleep(wait)
            attempt += 1
            continue
        log_model_call(
            request_id=f"judge-{question_id}",
            model=response.model,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            latency_ms=round((time.perf_counter() - started) * 1000),
        )
        return response


def judge_with_model(record: Record, prompt: str, model: str, run: EvalRun) -> Record:
    """Add this model's verdict, or the problem if its reply was unusable twice."""
    problem = ""
    for _ in range(JUDGE_ATTEMPTS):
        response = request_judgement(prompt, record.question_id, model, run)
        try:
            claims, verdict = parse_judgement(check_response(response), record.question_id)
        except (JudgeOutputError, StructuredOutputError) as error:
            problem = str(error)
            continue
        run.new_verdicts += 1
        return record.model_copy(
            update={
                "claim_check": claims,
                "verdict": verdict,
                "judged_by": model,
                "primary_judge": run.primary,
                "error": None,
            }
        )
    return record.model_copy(update={"error": f"judge: {model}: {problem}"})


def judge_record(record: Record, template: str, run: EvalRun) -> Record:
    """Add a verdict. Records already judged or without an answer are unchanged.

    The fallback judge is used only if the primary failed with a temporary API problem, not
    if its reply was unusable. It then also takes the rest of the batch, so that a primary
    that is down is not tried again for every question.
    """
    if not record.answer or record.verdict:
        return record
    prompt = build_judge_prompt(record, template)
    problem = ""
    for model in run.models():
        try:
            return judge_with_model(record, prompt, model, run)
        except ClaudeClientError as error:
            problem = f"{model}: {error}"
            run.stop_reason = stop_reason_for(error)
            if run.stop_reason or not allows_fallback(error):
                break
            run.primary_paused = run.fallback is not None
    return record.model_copy(update={"error": f"judge: {problem}"})


def answer_record(record: Record, run: EvalRun) -> Record:
    """Add the retrieved context and ZenAssist's answer, unless the record has an answer."""
    if record.answer:
        return record
    chunks = retrieve_configured(record.question)
    record = record.model_copy(update={"context": format_context(chunks), "error": None})
    watcher = FallbackWatcher()
    pipeline_logger = logging.getLogger("app.structured_output")
    pipeline_logger.addHandler(watcher)
    run.wait()
    try:
        answer = generate_answer(record.question, chunks, record.question_id)
    except StructuredOutputError as error:
        cause = error.__cause__
        if isinstance(cause, ClaudeClientError):  # already retried by the client
            run.record_failure(record.question_id, os.getenv("CLAUDE_MODEL", "?"), cause)
            run.stop_reason = stop_reason_for(cause)
        return record.model_copy(update={"error": f"answer: {error}"})
    finally:
        pipeline_logger.removeHandler(watcher)
    return record.model_copy(
        update={
            "answer": answer.answer,
            "citations": [f"{c.doc_id} {c.section}" for c in answer.citations],
            "abstained": answer.abstained,
            "used_fallback": record.question_id in watcher.question_ids,
        }
    )


def new_records(questions: Sequence[GoldenQuestion]) -> list[Record]:
    """One empty record per question."""
    return [Record(question_id=q.id, question=q.question, split=q.split) for q in questions]


def load_records(
    path: Path, questions: Sequence[GoldenQuestion], keep_judge: str | None = None
) -> tuple[list[Record], bool]:
    """Saved records, which must cover exactly these questions. Answers are always kept.

    Verdicts are kept if they were made with the current judge prompt and `keep_judge` was the
    primary judge of their run (so its fallback's verdicts are kept too), and removed otherwise.
    Also returns whether any were removed.
    """
    records = [Record.model_validate(item) for item in json.loads(path.read_text("utf-8"))]
    if [(r.question_id, r.question) for r in records] != [(q.id, q.question) for q in questions]:
        raise ValueError(f"{path} does not match the golden questions")
    cleared = {
        "claim_check": "", "verdict": None, "judged_by": "", "primary_judge": "",
        "judge_prompt": "", "error": None,
    }
    kept = [
        r
        if r.verdict is None
        or (r.primary_judge or r.judged_by, r.judge_prompt or FIRST_PROMPT)
        == (keep_judge, PROMPT_PATH.name)
        else r.model_copy(update=cleared)
        for r in records
    ]
    return kept, kept != records


class ProgressStore:
    """Saves the results after every question without losing earlier ones.

    If `replaces_results`, the files on disk hold answers or verdicts that `records` do not.
    They are left alone until there is a new verdict, and then backed up before the first write.
    """

    def __init__(self, replaces_results: bool) -> None:
        self._needs_backup = replaces_results

    def save(self, records: Sequence[Record], run: EvalRun) -> None:
        """Write both files. Each is replaced in one step, so a crash cannot leave half a file."""
        if self._needs_backup:
            if not run.new_verdicts:
                return
            self._back_up()
            self._needs_backup = False
        data = [record.model_dump() for record in records]
        self._replace(JSON_PATH, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        self._replace(REPORT_PATH, build_report(records, run))

    @staticmethod
    def _back_up() -> None:
        folder = JSON_PATH.parent / BACKUP_FOLDER / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder.mkdir(parents=True)
        for path in (JSON_PATH, REPORT_PATH):
            if path.exists():
                shutil.copy2(path, folder / path.name)
        print(f"Earlier results copied to {folder}")

    @staticmethod
    def _replace(path: Path, text: str) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)


def evaluate(
    records: list[Record], template: str, run: EvalRun, store: ProgressStore, batch_size: int
) -> list[Record]:
    """Answer and judge every unjudged record, one request at a time, saving after each."""
    records = list(records)
    pending = [index for index, record in enumerate(records) if record.verdict is None]
    print(f"{len(records) - len(pending)} already judged, {len(pending)} to do")
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        run.primary_paused = False  # give the primary judge another chance
        for index in batch:
            if run.stop_reason is None:
                records[index] = answer_record(records[index], run)
                store.save(records, run)
            if run.stop_reason is None:
                judged_record = judge_record(records[index], template, run)
                if judged_record.verdict:
                    judged_record = judged_record.model_copy(
                        update={"judge_prompt": PROMPT_PATH.name}
                    )
                records[index] = judged_record
                store.save(records, run)
        if run.stop_reason:
            break
        judged = sum(records[index].verdict is not None for index in batch)
        print(f"Batch {start // batch_size + 1}: {judged} of {len(batch)} judged")
    if run.stop_reason:
        records = [
            r if r.verdict or r.error
            else r.model_copy(update={"error": f"judge: not attempted, {run.stop_reason}"})
            for r in records
        ]
    store.save(records, run)
    return records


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
        result, claims, reason = record.status, "-", record.error or "-"
    else:
        result = "Faithful" if verdict.faithful else "**Unfaithful**"
        claims = "; ".join(verdict.unsupported_claims) or "none"
        reason = verdict.reason
    note = " (fallback)" if record.used_fallback else " (abstained)" if record.abstained else ""
    return (
        f"| {record.question_id} | {cell(record.question)} | {cell(record.answer) or '-'}{note} | "
        f"{result} | {cell(claims)} | {cell(reason)} |"
    )


def summary(records: Sequence[Record], run: EvalRun) -> list[tuple[str, str]]:
    """The evaluation summary. Counts cover all saved results unless marked 'this run'."""
    statuses = [record.status for record in records]
    judged = [record for record in records if record.verdict]
    by_fallback = [r for r in judged if r.judged_by != run.primary]
    used = "; ".join(
        f"{model}: {', '.join(r.question_id for r in by_fallback if r.judged_by == model)}"
        for model in sorted({r.judged_by for r in by_fallback})
    )
    return [
        ("Total answers", str(len(records))),
        ("Faithful", str(statuses.count("faithful"))),
        ("Unfaithful", str(statuses.count("unfaithful"))),
        ("Not judged", str(statuses.count("not_judged"))),
        ("Primary judge", run.primary),
        ("Fallback judge", run.fallback or "not set"),
        ("Verdicts by fallback", f"{len(by_fallback)}{f' ({used})' if used else ''}"),
        ("API failures (this run)", str(run.api_failures)),
        ("Successful evaluations", f"{len(judged)} ({run.new_verdicts} in this run)"),
    ]


def build_report(records: Sequence[Record], run: EvalRun) -> str:
    """The Markdown summary and per-question results."""
    unfaithful = [r.question_id for r in records if r.verdict and not r.verdict.faithful]
    unjudged = [r.question_id for r in records if r.verdict is None]
    lines = [
        "# Faithfulness Results (30 Golden Questions)",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Judge:** `{run.primary}` with `{PROMPT_PATH.name}`  ",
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
        "## Evaluation run",
        "",
        "| Item | Value |",
        "|---|---|",
        *(f"| {name} | {cell(value)} |" for name, value in summary(records, run)),
        "",
        "## Results",
        "",
        "| ID | Question | Answer | Verdict | Unsupported claims | Reason |",
        "|---|---|---|---|---|---|",
        *(result_row(record) for record in records),
    ]
    return "\n".join(lines) + "\n"


def positive_int(text: str) -> int:
    """Argument type for --batch-size."""
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def non_negative_seconds(text: str) -> float:
    """Argument type for --delay."""
    value = float(text)
    if not 0 <= value < float("inf"):
        raise argparse.ArgumentTypeError("must be 0 or more seconds")
    return value


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Judge the faithfulness of ZenAssist answers.")
    parser.add_argument("--batch-size", type=positive_int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument(
        "--delay",
        type=non_negative_seconds,
        default=DEFAULT_DELAY_SECONDS,
        help="seconds between requests (default: %(default)s)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume", action="store_true", help="continue saved results (the default)")
    mode.add_argument(
        "--rejudge", "--reuse-answers", action="store_true", help="judge all saved answers again"
    )
    mode.add_argument(
        "--regenerate", action="store_true", help="write new answers and judge them"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    primary = os.getenv(JUDGE_MODEL_ENV, "").strip()
    if not primary:
        sys.exit(f"Set {JUDGE_MODEL_ENV} in .env: it is the judge model.")
    fallback = os.getenv(FALLBACK_MODEL_ENV, "").strip()
    run = EvalRun(primary, fallback if fallback not in ("", primary) else None, args.delay)

    questions = [*load_dev_questions(), *load_test_questions()]
    records = new_records(questions)
    replaces = JSON_PATH.exists()
    if replaces and not args.regenerate:
        try:
            records, replaces = load_records(
                JSON_PATH, questions, None if args.rejudge else primary
            )
        except (OSError, ValueError) as error:
            sys.exit(f"Cannot read saved results, nothing changed: {error}")

    store = ProgressStore(replaces)
    template = PROMPT_PATH.read_text(encoding="utf-8")
    records = evaluate(records, template, run, store, args.batch_size)

    print("\nEvaluation summary")
    for name, value in summary(records, run):
        print(f"  {name}: {value}")
    if replaces and not run.new_verdicts:
        print("No new verdicts, so the earlier results files were not changed.")
    if run.stop_reason:
        print(f"Stopped: {run.stop_reason}. To continue later, run again with --resume.")
    if any(record.verdict is None for record in records):
        sys.exit(1)


if __name__ == "__main__":
    main()
