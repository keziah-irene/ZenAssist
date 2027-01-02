"""Compare answer prompts v3 and v4 live, to decide whether the app should use v4.

v4 is v3 plus rule 8 and an example: if a rule names only some of the cases in the question,
say that the policy does not specify the others. Two parts:

    Q7      asked many times with each prompt, because its answer changes from run to run
    others  the other owner, scope and development questions once with v4, to find answers that
            got worse. The v3 scores are the 'after' answers in docs/fix_results.json

v4 is adopted only if Q7 passes at least Q7_TARGET times and no other group scores below v3.
Writes docs/answer_v4_results.md, with every answer.

Result on 2027-01-01: v3 was kept. accepts_q7() was corrected after that run, because it had
rejected four correct Q7 answers for their wording. See docs/failure_analysis.md.

Run from the project root (about 62 paid calls, under a minute):
    .venv312\\Scripts\\python -m eval.answer_v4_eval
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any
from unittest.mock import patch

EVAL_DIR = Path(__file__).resolve().parent
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from faithfulness_eval import EvalRun, cell
from fix_comparison import (
    Case,
    Result,
    accepts_q7,
    answer_case,
    explains,
    load_cases,
    load_results,
    passes,
)

from app import rag_answer, structured_output
from app.rag import PROMPT_PATH, build_prompt
from app.retriever_switch import retrieve_configured
from claude_client import ModelResponse, load_config

REPORT_PATH = EVAL_DIR.parent / "docs" / "answer_v4_results.md"
Q7_RUNS = {"v3": 10, "v4": 20}
Q7_TARGET = 19  # of the 20 v4 runs
WORKERS = 4
GROUPS = ("owner", "scope", "other")


@dataclass
class Attempt:
    """One question, its answer and the output tokens of each call made for it."""

    case: Case
    prompt: str
    result: Result | None = None
    tokens: list[int] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.result is not None and check(self.case, self.result)


def check(case: Case, result: Result) -> bool:
    """Scope questions must give the rule and its open point, not only 'not found'."""
    if case.id.startswith("Q7"):
        return not result.unusable and accepts_q7(result.answer)
    if case.group == "scope":
        return explains(result)
    return passes(case, result)


def split_cases(cases: Sequence[Case]) -> tuple[Case, list[Case]]:
    """Q7, and every question that is not Q7 or one of its repeats."""
    q7 = next(case for case in cases if case.id == "Q7")
    return q7, [case for case in cases if not case.id.startswith("Q7")]


def saved_v3_scores(others: Sequence[Case], saved: Sequence[Result]) -> dict[str, int]:
    """How many questions per group passed with v3, from the saved answers."""
    by_id = {result.id: result for result in saved if result.setup == "after"}
    return {
        group: sum(check(case, by_id[case.id]) for case in others if case.group == group)
        for group in GROUPS
    }


def adopt(q7_passed: int, v3: dict[str, int], v4: dict[str, int]) -> bool:
    return q7_passed >= Q7_TARGET and all(v4[group] >= v3[group] for group in GROUPS)


def ask_all(attempts: Sequence[Attempt], run: EvalRun) -> None:
    """Answer every attempt with its prompt. One prompt at a time: it is swapped process-wide."""
    chunks = {a.case.question: retrieve_configured(a.case.question) for a in attempts}
    local = threading.local()
    ask_model: Callable[..., ModelResponse] = structured_output.ask_model

    def counted(*args: Any, **kwargs: Any) -> ModelResponse:
        response = ask_model(*args, **kwargs)
        local.tokens.append(response.output_tokens or 0)
        return response

    def answer(attempt: Attempt) -> None:
        local.tokens = attempt.tokens
        attempt.result = answer_case(
            attempt.case, attempt.prompt, chunks[attempt.case.question], "", run
        )

    for prompt in Q7_RUNS:
        build = partial(build_prompt, prompt_path=PROMPT_PATH.with_name(f"answer_{prompt}.txt"))
        with (
            patch.object(rag_answer, "build_prompt", build),
            patch.object(structured_output, "ask_model", counted),
            ThreadPoolExecutor(WORKERS) as pool,
        ):
            list(pool.map(answer, [a for a in attempts if a.prompt == prompt]))


def build_report(attempts: Sequence[Attempt], v3: dict[str, int], model: str, today: date) -> str:
    """Scores, the decision and every answer. All attempts must have a result."""
    q7 = {p: [a for a in attempts if a.prompt == p and a.case.id.startswith("Q7")] for p in Q7_RUNS}
    others = [a for a in attempts if not a.case.id.startswith("Q7")]
    v4 = {g: sum(a.passed for a in others if a.case.group == g) for g in GROUPS}
    sizes = {g: sum(a.case.group == g for a in others) for g in GROUPS}
    passed = {p: sum(a.passed for a in items) for p, items in q7.items()}
    decision = "use v4" if adopt(passed["v4"], v3, v4) else "keep v3"
    return "\n".join(
        [
            "# Answer Prompt v3 and v4",
            "",
            (
                f"**Date:** {today}. **Answers by:** `{model}`, "
                f"limit {rag_answer.ANSWER_MAX_TOKENS} output tokens  "
            ),
            "**Made by:** `eval/answer_v4_eval.py`",
            "",
            (
                f"**Result: {decision}.** Rule set before the run: Q7 passes at least {Q7_TARGET} "
                f"of {Q7_RUNS['v4']} times with v4, and no other group scores below v3."
            ),
            "",
            "| Questions | v3 | v4 |",
            "|---|---|---|",
            (
                f"| Q7, repeated | {passed['v3']} of {len(q7['v3'])} | "
                f"{passed['v4']} of {len(q7['v4'])} |"
            ),
            *(f"| {g}, once each | {v3[g]} of {sizes[g]} | {v4[g]} of {sizes[g]} |" for g in GROUPS),
            "",
            (
                f"- Answers that needed a second call: {sum(len(a.tokens) > 1 for a in attempts)} "
                f"of {len(attempts)}. Most output tokens in one call: "
                f"{max((t for a in attempts for t in a.tokens), default=0)}."
            ),
            (
                "- v3 scores for the last three groups are from `docs/fix_results.json`, made "
                "with a 500-token limit."
            ),
            "- These are text checks, so read the answers too.",
            "",
            "| ID | Prompt | Question | Answer | Output tokens | Check |",
            "|---|---|---|---|---|---|",
            *(
                f"| {a.case.id} | {a.prompt} | {cell(a.case.question)} | "
                f"{cell(a.result.answer) if a.result else ''} | {', '.join(map(str, a.tokens))} | "
                f"{'pass' if a.passed else '**FAIL**'} |"
                for a in attempts
            ),
            "",
        ]
    )


def main() -> None:
    model = load_config().model
    q7, others = split_cases(load_cases())
    attempts = [
        Attempt(q7.model_copy(update={"id": f"Q7-{prompt}-{n}"}), prompt)
        for prompt, runs in Q7_RUNS.items()
        for n in range(1, runs + 1)
    ] + [Attempt(case, "v4") for case in others]
    run = EvalRun(model)
    ask_all(attempts, run)
    missing = sum(a.result is None for a in attempts)
    if missing:
        sys.exit(f"{missing} of {len(attempts)} not answered ({run.stop_reason}). No report.")
    v3 = saved_v3_scores(others, list(load_results().values()))
    REPORT_PATH.write_text(build_report(attempts, v3, model, date.today()), encoding="utf-8")
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
