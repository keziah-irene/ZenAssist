"""Day 16: routing accuracy, errors, and the cost and latency the intent router adds.

Sends the 15 messages in eval/routing_messages.json through the router RUNS times. A message is
routed correctly if it takes the expected path. The reply is also checked for the expected text,
which shows that the expected action was carried out. No ticket is ever confirmed, so none is
created.

What the router adds is the classification step, which runs before every path. It is timed
around classify_intent(), and its cost is that of the model calls made inside it.

Writes docs/day16_routing_results.md. Exits with 1 if a run is below the target, or if a reply
check fails.

Run from the project root (about 80 paid calls, under a minute):
    .venv312\\Scripts\\python -m eval.routing_eval
"""

from __future__ import annotations

import json
import sys
import threading
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import mean, median
from typing import Any
from unittest.mock import patch

from app import json_request, router, structured_output
from app.cost_logger import log_model_call
from app.intent_classifier import Intent, IntentResult, classify_intent
from app.retriever_switch import retrieve_configured
from app.router import RouteResult, route_message
from app.settings import PROJECT_ROOT
from app.structured_output import StructuredOutputError
from claude_client import load_config

MESSAGES_PATH = PROJECT_ROOT / "eval" / "routing_messages.json"
REPORT_PATH = PROJECT_ROOT / "docs" / "day16_routing_results.md"
RUNS = 3
TARGET = 13  # of 15 messages, in every run
WORKERS = 3
QUERIES_PER_MONTH = 1720  # 400 a week x 4.3, as in docs/day9_cost_estimate.csv


@dataclass(frozen=True)
class Case:
    """One test message with its expected path and action.

    first_expected_intent is the label before a review changed it, and review says why.
    """

    id: str
    type: str
    message: str
    expected_intent: Intent
    expected_action: str
    reply_contains: str
    why: str
    first_expected_intent: Intent | None = None
    review: str = ""


@dataclass(frozen=True)
class Outcome:
    """The result of one message, with the time and cost of the classification step."""

    result: RouteResult
    total_s: float
    router_s: float
    router_costs: tuple[float | None, ...]  # one per model call; None if the price is unknown
    path_costs: tuple[float | None, ...]


def load_cases(path: Path = MESSAGES_PATH) -> list[Case]:
    """Read the messages. An unknown intent or field raises an error."""
    cases = []
    for item in json.loads(path.read_text(encoding="utf-8")):
        for name in ("expected_intent", "first_expected_intent"):
            if name in item:
                item[name] = Intent(item[name])
        cases.append(Case(**item))
    return cases


# ---------- Measuring ----------


class Meter(threading.local):
    """Time and cost of the message this thread is working on."""

    def __init__(self) -> None:
        self.start()

    def start(self) -> None:
        self.classifying = False
        self.router_s = 0.0
        self.router_costs: list[float | None] = []
        self.path_costs: list[float | None] = []

    def classify(self, message: str) -> IntentResult:
        """classify_intent(), timed."""
        self.classifying = True
        started = time.perf_counter()
        try:
            return classify_intent(message)
        finally:
            self.router_s = time.perf_counter() - started
            self.classifying = False

    def log_call(self, **usage: Any) -> dict[str, Any]:
        """log_model_call(), also adding the cost to the current step."""
        record = log_model_call(**usage)
        (self.router_costs if self.classifying else self.path_costs).append(record["cost_usd"])
        return record


def measure(message: str, meter: Meter) -> Outcome:
    """Route one message and measure it."""
    meter.start()
    started = time.perf_counter()
    result = route_message(message)
    total = time.perf_counter() - started
    return Outcome(
        result, total, meter.router_s, tuple(meter.router_costs), tuple(meter.path_costs)
    )


def run_all(cases: Sequence[Case], runs: int = RUNS) -> list[list[Outcome]]:
    """Every message `runs` times: one list of outcomes per run, in the order of `cases`."""
    meter = Meter()
    with (
        patch.object(router, "classify_intent", meter.classify),
        patch.object(json_request, "log_model_call", meter.log_call),
        patch.object(structured_output, "log_model_call", meter.log_call),
        ThreadPoolExecutor(WORKERS) as pool,
    ):
        found = list(pool.map(lambda case: measure(case.message, meter), [*cases] * runs))
    size = len(cases)
    return [found[start : start + size] for start in range(0, len(found), size)]


# ---------- Checks ----------


def find_failures(case: Case, result: RouteResult) -> list[str]:
    """What is wrong with the result, or [] if it passes."""
    failures = []
    if result.intent != case.expected_intent:
        failures.append(f"intent was {result.intent}")
    if case.reply_contains.casefold() not in result.reply.casefold():
        failures.append(f"reply lacks '{case.reply_contains}'")
    return failures


def error_category(expected: Intent, actual: Intent) -> str:
    """The kind of routing error."""
    if expected == Intent.CLARIFY:
        return "Missed ambiguity (acted instead of asking)"
    if actual == Intent.CLARIFY:
        return "Unnecessary question (asked instead of acting)"
    if expected == Intent.OUT_OF_SCOPE:
        return "Missed refusal (acted instead of refusing)"
    if actual == Intent.OUT_OF_SCOPE:
        return "Wrong refusal (refused a valid request)"
    return "Wrong path (chose another action)"


def correct_count(expected: Sequence[Intent], outcomes: Sequence[Outcome]) -> int:
    return sum(
        intent == item.result.intent for intent, item in zip(expected, outcomes, strict=True)
    )


def first_labels(cases: Sequence[Case]) -> list[Intent]:
    """The expected intents as they were before any review."""
    return [case.first_expected_intent or case.expected_intent for case in cases]


# ---------- Report ----------


def cell(text: str) -> str:
    """Text made safe for one Markdown table cell."""
    return "<br>".join(text.strip().splitlines()).replace("|", "\\|")


def percent(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.0%})"


def cost_per(costs: Sequence[float | None], messages: int) -> float | None:
    """Average cost per message, or None if the price of any call is unknown."""
    known = [cost for cost in costs if cost is not None]
    return sum(known) / messages if len(known) == len(costs) else None


def usd(cost: float | None, decimals: int = 5) -> str:
    return "unknown" if cost is None else f"${cost:.{decimals}f}"


def accuracy_rows(cases: Sequence[Case], runs: Sequence[Sequence[Outcome]]) -> list[str]:
    now, before = [case.expected_intent for case in cases], first_labels(cases)
    rows = []
    for number, outcomes in enumerate(runs, start=1):
        correct = correct_count(now, outcomes)
        rows.append(
            f"| {number} | {percent(correct, len(cases))} | "
            f"{percent(correct_count(before, outcomes), len(cases))} | "
            f"{'Yes' if correct >= TARGET else '**No**'} |"
        )
    return rows


def error_rows(cases: Sequence[Case], runs: Sequence[Sequence[Outcome]]) -> list[str]:
    """One row per message and wrong intent, against the current label or the first one."""
    rows = []
    for index, case in enumerate(cases):
        seen = Counter(outcomes[index].result.intent for outcomes in runs)
        labels = [("current", case.expected_intent)]
        if case.first_expected_intent:
            labels.append(("first", case.first_expected_intent))
        for label, expected in labels:
            rows += [
                f"| {case.id} | {cell(case.message)} | `{expected}` ({label} label) | "
                f"`{actual}` | {count} of {len(runs)} | {error_category(expected, actual)} | "
                f"{cell(case.review) or 'Not reviewed yet'} |"
                for actual, count in seen.items()
                if actual != expected
            ]
    return rows


def cost_and_latency(outcomes: Sequence[Outcome]) -> list[str]:
    """What the classification step adds, over all runs."""
    seconds = [item.router_s for item in outcomes]
    calls = [cost for item in outcomes for cost in item.router_costs]
    average = cost_per(calls, len(outcomes))
    monthly = None if average is None else average * QUERIES_PER_MONTH
    lines = [
        "| Added by the router, per message | Value |",
        "|---|---|",
        f"| Extra model calls | {len(calls) / len(outcomes):.2f} |",
        f"| Extra cost, average | {usd(average)} |",
        f"| Extra cost per month ({QUERIES_PER_MONTH:,} messages) | {usd(monthly, 2)} |",
        f"| Extra latency, median | {median(seconds):.2f} s |",
        f"| Extra latency, average | {mean(seconds):.2f} s |",
        f"| Extra latency, lowest to highest | {min(seconds):.2f} to {max(seconds):.2f} s |",
        "",
        "| Path | Messages timed | Router cost | Path cost | Router latency | Path latency |",
        "|---|---|---|---|---|---|",
    ]
    for intent in Intent:
        group = [item for item in outcomes if item.result.intent == intent]
        if not group:
            continue
        size = len(group)
        router_cost = cost_per([cost for item in group for cost in item.router_costs], size)
        path_cost = cost_per([cost for item in group for cost in item.path_costs], size)
        lines.append(
            f"| `{intent}` | {size} | {usd(router_cost)} | {usd(path_cost)} | "
            f"{median(item.router_s for item in group):.2f} s | "
            f"{median(item.total_s - item.router_s for item in group):.2f} s |"
        )
    return lines


def message_rows(cases: Sequence[Case], runs: Sequence[Sequence[Outcome]]) -> list[str]:
    """One row per message. The reply is from the first failed run, or else the first run."""
    rows = []
    for index, case in enumerate(cases):
        results = [outcomes[index].result for outcomes in runs]
        failed = [result for result in results if find_failures(case, result)]
        shown = (failed or results)[0]
        intents = Counter(result.intent for result in results)
        actual = ", ".join(f"`{intent}` x{count}" for intent, count in intents.items())
        check = "PASS"
        if failed:
            problems = cell("; ".join(find_failures(case, shown)))
            check = f"**FAIL** in {len(failed)} of {len(runs)}: {problems}"
        rows.append(
            f"| {case.id} | {case.type} | {cell(case.message)} | `{case.expected_intent}` | "
            f"{cell(case.expected_action)} | {actual} | {cell(shown.reply)} | {check} |"
        )
    return rows


def build_report(cases: Sequence[Case], runs: Sequence[Sequence[Outcome]], model: str) -> str:
    changed = ", ".join(case.id for case in cases if case.first_expected_intent) or "none"
    errors = error_rows(cases, runs)
    error_table = [
        "| # | Message | Expected | Actual | Runs | Category | Review |",
        "|---|---|---|---|---|---|---|",
        *errors,
    ]
    return "\n".join(
        [
            "# Day 16: intent router results",
            "",
            f"**Model:** `{model}`. **Date:** {date.today().isoformat()}.",
            "**Made by:** `eval/routing_eval.py` from `eval/routing_messages.json`, which also",
            f"gives the reason for each expected intent. Each message was sent {len(runs)} times.",
            "",
            "## Routing accuracy",
            "",
            f"Target: at least {TARGET} of {len(cases)} messages routed correctly.",
            "",
            "| Run | Correct | Correct with the first labels | Target met? |",
            "|---|---|---|---|",
            *accuracy_rows(cases, runs),
            "",
            f"Expected intents changed after the first test: {changed}. The third column scores",
            "the same replies with the labels as they were before that change.",
            "",
            "## Routing errors",
            "",
            *(error_table if errors else ["None."]),
            "",
            "## Cost and latency added by the router",
            "",
            "The router adds one classification step before every path. Path cost and latency are",
            "for the work after it, such as the RAG answer. Path rows show the average cost and",
            "median latency.",
            "",
            *cost_and_latency([item for outcomes in runs for item in outcomes]),
            "",
            f"Measured with {WORKERS} messages at a time, over the network. Costs use the full",
            "input price in `config/model_pricing.json`.",
            "",
            "## All messages",
            "",
            "| # | Type | Message | Expected intent | Expected action | Actual intent | Reply | Check |",
            "|---|---|---|---|---|---|---|---|",
            *message_rows(cases, runs),
            "",
        ]
    )


def main() -> None:
    model = load_config().model
    cases = load_cases()
    retrieve_configured(cases[0].message)  # load the embedding model once, before the threads
    try:
        runs = run_all(cases)
    except StructuredOutputError as exc:
        sys.exit(f"Stopped, no report written: {exc}")
    REPORT_PATH.write_text(build_report(cases, runs, model), encoding="utf-8")
    expected = [case.expected_intent for case in cases]
    correct = [correct_count(expected, outcomes) for outcomes in runs]
    failed = 0
    for number, outcomes in enumerate(runs, start=1):
        for case, item in zip(cases, outcomes, strict=True):
            if failures := find_failures(case, item.result):
                failed += 1
                print(f"FAIL run {number} {case.id}: {'; '.join(failures)}")
    print(f"Routed correctly per run: {correct} of {len(cases)} (target {TARGET})")
    print(f"Report: {REPORT_PATH}")
    if failed or min(correct) < TARGET:
        sys.exit(1)


if __name__ == "__main__":
    main()
