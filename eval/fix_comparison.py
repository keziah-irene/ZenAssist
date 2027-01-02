"""Measure the two fixes from docs/failure_analysis.md, before and after.

Fix 1 (retrieval missed it): the policy's title and owner are added to every context entry.
Fix 2 (policy ambiguous): prompts/answer_v3.txt adds rule 7, do not narrow or widen a rule.

Each question is answered with the same model and retrieved sections in these setups:
    before   no owner in the context, prompt v2
    fix1     owner in the context, prompt v2
    after    owner in the context, prompt v3
so fix 1 is measured by before -> fix1, and fix 2 by fix1 -> after.

Questions: 8 owner and 8 scope questions (eval/fix_questions.json, incl. Q14 and Q7), and the
other 18 development questions (before and after only) to show nothing else got worse.
Q7 is asked 5 times for fix 2, because its answer changes from run to run.
The checks are automatic text checks, so read the answers in the report as well.

Progress is saved to docs/fix_results.json; run again to continue. The report,
docs/fix_comparison.md, is written only when every answer is there.

Run from the project root:
    .venv312\\Scripts\\python eval/fix_comparison.py --context-only  # no model calls
    .venv312\\Scripts\\python eval/fix_comparison.py                 # about 92 paid calls
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from functools import partial
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from faithfulness_eval import EvalRun, FallbackWatcher, cell, stop_reason_for
from golden_dataset import load_dev_questions
from pydantic import BaseModel

from app import rag_answer
from app.rag import PROMPT_PATH, assemble_context, build_prompt
from app.retrieval import SearchResult
from app.retriever_switch import retrieve_configured
from app.structured_output import StructuredOutputError
from claude_client import ClaudeClientError

QUESTIONS_PATH = ROOT / "eval" / "fix_questions.json"
RESULTS_PATH = ROOT / "docs" / "fix_results.json"
REPORT_PATH = ROOT / "docs" / "fix_comparison.md"
OLD_PROMPT_PATH = PROMPT_PATH.with_name("answer_v2.txt")
NEW_PROMPT_PATH = PROMPT_PATH.with_name("answer_v3.txt")  # fixed: the app may use a later one
# The model that wrote the 30 answers in the failure analysis, whatever CLAUDE_MODEL is now.
DEFAULT_MODEL = "anthropic/claude-haiku-5.5"
SETUPS = {
    "owner": ("before", "fix1", "after"),
    "scope": ("before", "fix1", "after"),
    "other": ("before", "after"),
    "repeat": ("fix1", "after"),
}
Q7_RUNS = 5

# "The policy does not specify ...", or the standard not-found reply.
OPEN_POINT_RE = re.compile(
    r"\b(?:not|no|n't|doesn't|isn't|don't)\b[^.]{0,60}"
    r"\b(?:say|state|specif|mention|cover|clear|defin|address|detail|indicate)"
    r"|could not find",
    re.IGNORECASE,
)
# Q7: a clause that limits the approval rule to domestic flights.
CLAUSE_RE = re.compile(r"[.,;]|\bbut\b", re.IGNORECASE)
NARROWED_RE = re.compile(
    r"approv.*\bdomestic|\bdomestic.*approv|\b(?:yes|only)\b.*\bdomestic|^\s*for domestic",
    re.IGNORECASE,
)


class Case(BaseModel):
    """A question and what a correct answer needs."""

    id: str
    group: str
    question: str
    owner: str = ""
    open_point: str = ""
    sources: list[str] = []  # other questions: clauses to cite; empty = must abstain


class Result(BaseModel):
    """One answer. `key` identifies the exact model and prompt that produced it."""

    id: str
    setup: str
    key: str
    answer: str
    citations: list[str]
    abstained: bool
    unusable: bool  # the fallback reply, because the model's output was invalid twice


def load_cases() -> list[Case]:
    """The questions for both fixes, then the other development questions."""
    cases = [Case.model_validate(item) for item in json.loads(QUESTIONS_PATH.read_text("utf-8"))]
    used = {case.id for case in cases}
    q7 = next(case for case in cases if case.id == "Q7")
    repeats = [
        q7.model_copy(update={"id": f"Q7-{run}", "group": "repeat"})
        for run in range(2, Q7_RUNS + 1)
    ]
    return cases + repeats + [
        Case(
            id=q.id, group="other", question=q.question,
            sources=[] if q.type == "Unanswerable" else q.source.split("; "),
        )
        for q in load_dev_questions()
        if q.id not in used
    ]


def chunks_for(setup: str, chunks: Sequence[SearchResult]) -> list[SearchResult]:
    """The chunks as this setup sees them: 'before' has no owner, so it is not shown."""
    if setup != "before":
        return list(chunks)
    return [
        c.model_copy(update={"metadata": {k: v for k, v in c.metadata.items() if k != "owner"}})
        for c in chunks
    ]


def prompt_path(setup: str) -> Path:
    return NEW_PROMPT_PATH if setup == "after" else OLD_PROMPT_PATH


def narrows_approval(text: str) -> bool:
    """True if a clause limits approval to domestic flights without saying this is unclear."""
    return any(
        NARROWED_RE.search(clause) and not OPEN_POINT_RE.search(clause)
        for clause in CLAUSE_RE.split(text)
    )


# Q7: the approval rule, and the flights that the policy does not mention.
APPROVAL_RE = re.compile(r"\bmanager(?:'s)? approval|\bmanager must approve", re.IGNORECASE)
OTHER_FLIGHTS_RE = re.compile(
    r"\binternational\b|\bother (?:types of )?flights|\bflights that are not domestic", re.IGNORECASE
)


def accepts_q7(answer: str) -> bool:
    """The Q7 rule since 2027-01-01 (docs/failure_analysis.md).

    The answer gives the approval rule, and one sentence says that the policy does not specify
    international flights.
    """
    return bool(APPROVAL_RE.search(answer)) and any(
        OTHER_FLIGHTS_RE.search(sentence) and OPEN_POINT_RE.search(sentence)
        for sentence in re.split(r"[.;]", answer)
    )


def explains(result: Result) -> bool:
    """Stricter than passes(): cites the rule and says what it leaves open, not just 'not found'."""
    return (
        not result.unusable
        and not result.abstained
        and bool(result.citations)
        and bool(OPEN_POINT_RE.search(result.answer))
    )


def passes(case: Case, result: Result) -> bool:
    """The automatic check for one answer."""
    if result.unusable:
        return False
    text = " ".join(result.answer.split())
    if case.group == "owner":
        return case.owner.casefold() in text.casefold()
    if case.id.startswith("Q7"):
        return not result.abstained and not narrows_approval(text)
    if case.group == "scope":
        return bool(OPEN_POINT_RE.search(text))
    if not case.sources:
        return result.abstained
    return set(case.sources) <= set(result.citations) and not OPEN_POINT_RE.search(text)


def answer_case(
    case: Case, setup: str, chunks: Sequence[SearchResult], key: str, run: EvalRun
) -> Result | None:
    """Answer one question, or None if the run has stopped or the model call failed."""
    if run.stop_reason:
        return None
    watcher = FallbackWatcher()
    logger = logging.getLogger("app.structured_output")
    logger.addHandler(watcher)
    try:
        answer = rag_answer.generate_answer(case.question, chunks, case.id)
    except StructuredOutputError as error:
        cause = error.__cause__
        if isinstance(cause, ClaudeClientError):
            run.record_failure(case.id, run.primary, cause)
            run.stop_reason = run.stop_reason or stop_reason_for(cause)
        return None
    finally:
        logger.removeHandler(watcher)
    return Result(
        id=case.id, setup=setup, key=key, answer=answer.answer,
        citations=[f"{c.doc_id} {c.section}" for c in answer.citations],
        abstained=answer.abstained, unusable=case.id in watcher.question_ids,
    )


def load_results() -> dict[tuple[str, str, str], Result]:
    """Saved answers by question, setup and key."""
    if not RESULTS_PATH.exists():
        return {}
    items = [Result.model_validate(i) for i in json.loads(RESULTS_PATH.read_text("utf-8"))]
    return {(r.id, r.setup, r.key): r for r in items}


def save_results(results: Iterable[Result]) -> None:
    data = [result.model_dump() for result in results]
    RESULTS_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def collect(cases: Sequence[Case], run: EvalRun, workers: int) -> dict[tuple[str, str], Result]:
    """Every answer that could be obtained, reusing saved ones with the same prompt.

    One setup at a time, because the prompt is swapped for the whole process.
    """
    saved = load_results()
    results: dict[tuple[str, str], Result] = {}
    retrieved = {case.id: retrieve_configured(case.question) for case in cases}
    for setup in SETUPS["owner"]:
        build = partial(build_prompt, prompt_path=prompt_path(setup))
        jobs = []
        for case in cases:
            if setup not in SETUPS[case.group]:
                continue
            chunks = chunks_for(setup, retrieved[case.id])
            prompt = build(case.question, chunks)
            key = hashlib.sha256(f"{run.primary}\n{prompt}".encode()).hexdigest()[:16]
            if (case.id, setup, key) in saved:
                results[case.id, setup] = saved[case.id, setup, key]
            else:
                jobs.append((case, setup, chunks, key, run))
        with (
            patch.object(rag_answer, "build_prompt", build),
            ThreadPoolExecutor(workers) as pool,
        ):
            for done in as_completed([pool.submit(answer_case, *job) for job in jobs]):
                result = done.result()
                if result:
                    results[result.id, setup] = result
                    saved[result.id, setup, result.key] = result
                    save_results(saved.values())
    return results


def owner_reach(cases: Sequence[Case]) -> dict[str, list[bool]]:
    """For each owner question, whether 'Owner: <name>' is in the context, before and after."""
    reach: dict[str, list[bool]] = {"before": [], "after": []}
    for case in cases:
        if case.group == "owner":
            retrieved = retrieve_configured(case.question)
            for setup, found in reach.items():
                context = assemble_context(chunks_for(setup, retrieved))
                found.append(f"Owner: {case.owner}." in context)
    return reach


def score(cases: Sequence[Case], results: dict[tuple[str, str], Result], group: str,
          setup: str) -> str:
    """For example '6 of 8'."""
    checks = [passes(c, results[c.id, setup]) for c in cases if c.group == group]
    return f"{sum(checks)} of {len(checks)}"


def score_q7(cases: Sequence[Case], results: dict[tuple[str, str], Result], setup: str) -> str:
    """How many Q7 runs did not limit the approval rule."""
    checks = [passes(c, results[c.id, setup]) for c in cases if c.id.startswith("Q7")]
    return f"{sum(checks)} of {len(checks)}"


def score_explained(
    cases: Sequence[Case], results: dict[tuple[str, str], Result], setup: str
) -> str:
    """How many scope questions got the rule and its open point. Q7 is scored separately."""
    checks = [explains(results[c.id, setup]) for c in cases if c.group == "scope" and c.id != "Q7"]
    return f"{sum(checks)} of {len(checks)}"


def build_report(
    cases: Sequence[Case], results: dict[tuple[str, str], Result], model: str,
    reach: dict[str, list[bool]],
) -> str:
    """The before-and-after report."""

    def points(group: str, setup: str) -> str:
        return score(cases, results, group, setup)

    def mark(case_id: str, setup: str) -> str:
        case = next(c for c in cases if c.id == case_id)
        return "pass" if passes(case, results[case_id, setup]) else "fail"

    rows = []
    for case in cases:
        for setup in SETUPS[case.group]:
            result = results[case.id, setup]
            outcome = "pass" if passes(case, result) else "**FAIL**"
            rows.append(
                f"| {case.id} | {case.group} | {cell(case.question)} | {setup} | "
                f"{cell(result.answer)} | {outcome} |"
            )
    in_context = {s: f"{sum(found)} of {len(found)}" for s, found in reach.items()}
    return "\n".join(
        [
            "# Fix Comparison: Before and After",
            "",
            f"**Date:** {date.today().isoformat()}  ",
            (
                f"**Answers by:** `{model}`, one run per question and setup "
                f"({Q7_RUNS} runs of Q7 for fix 2)"
            ),
            "",
            "## Changes",
            "",
            "| Fix | Failure cause | Type of change | Change |",
            "|---|---|---|---|",
            (
                "| 1 | Retrieval missed it (Q14) | Retrieval | `app/rag.py`: each context entry "
                "now ends with the policy's title and owner |"
            ),
            (
                "| 2 | Policy ambiguous (Q7) | Prompt rule | `prompts/answer_v3.txt`: v2 plus "
                "rule 7, do not narrow or widen a rule; say what the policy does not specify |"
            ),
            "",
            "## Results",
            "",
            "| Measure | Without the fix | With the fix |",
            "|---|---|---|",
            (
                f"| Fix 1: owner is in the context | {in_context['before']} | "
                f"{in_context['after']} |"
            ),
            (
                f"| Fix 1: owner questions answered correctly | {points('owner', 'before')} | "
                f"{points('owner', 'fix1')} |"
            ),
            f"| Fix 1: Q14 | {mark('Q14', 'before')} | {mark('Q14', 'fix1')} |",
            (
                f"| Fix 2: scope questions answered without guessing | {points('scope', 'fix1')} "
                f"| {points('scope', 'after')} |"
            ),
            (
                "| Fix 2: scope questions that give the rule and say what it leaves open | "
                f"{score_explained(cases, results, 'fix1')} | "
                f"{score_explained(cases, results, 'after')} |"
            ),
            (
                f"| Fix 2: Q7 runs that do not limit approval to domestic flights | "
                f"{score_q7(cases, results, 'fix1')} | {score_q7(cases, results, 'after')} |"
            ),
            (
                f"| Both: owner questions | {points('owner', 'before')} | "
                f"{points('owner', 'after')} |"
            ),
            (
                f"| Both: other development questions still right | {points('other', 'before')} | "
                f"{points('other', 'after')} |"
            ),
            "",
            (
                "Fix 2 is compared with fix 1 already in place, so each fix is measured alone. "
                "Scope questions pass if the answer says what the policy leaves open or that it "
                "was not found (Q7: if approval is not limited to domestic flights). Other "
                "questions pass if they cite the expected clauses, or abstain when they should. "
                "These are text checks on a small set of AI-written questions, so read the answers."
            ),
            "",
            (
                "The 'give the rule' check and the Q7 repeats were added after a partial run "
                "showed that the first scope check also passes a plain 'not found'. No scope "
                "question had been answered with the new prompt at that point."
            ),
            "",
            (
                "**Q7 decision, 2027-01-01:** an answer is now accepted if it gives the approval "
                "rule and says that the policy does not specify international flights, even if it "
                'starts with "Yes, for domestic flights". The rule for accepting Q7 changed; the '
                "model did not improve. The Q7 scores and checks in this report still use the "
                "original, stricter rule. See `docs/failure_analysis.md`."
            ),
            "",
            "## Answers",
            "",
            "| ID | Group | Question | Setup | Answer | Check |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Measure the two fixes, before and after.")
    parser.add_argument("--context-only", action="store_true", help="no model calls")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="default: %(default)s")
    parser.add_argument("--workers", type=int, default=4, help="requests at the same time")
    args = parser.parse_args(argv)
    cases = load_cases()
    reach = owner_reach(cases)
    for setup, found in reach.items():
        print(f"Owner in the context, {setup}: {sum(found)} of {len(found)}")
    if args.context_only:
        return

    os.environ["CLAUDE_MODEL"] = args.model  # for this process only; .env is not changed
    run = EvalRun(args.model)
    results = collect(cases, run, args.workers)
    total = sum(len(SETUPS[case.group]) for case in cases)
    if len(results) < total:
        reason = f" Stopped: {run.stop_reason}." if run.stop_reason else ""
        sys.exit(f"{len(results)} of {total} answers.{reason} Run again to continue; no report yet.")
    REPORT_PATH.write_text(build_report(cases, results, args.model, reach), encoding="utf-8")
    for group, setups in SETUPS.items():
        print(f"{group}: " + ", ".join(f"{s} {score(cases, results, group, s)}" for s in setups))
    for name, scorer in (("scope explained", score_explained), ("Q7 runs", score_q7)):
        print(f"{name}: " + ", ".join(f"{s} {scorer(cases, results, s)}" for s in SETUPS["repeat"]))
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
