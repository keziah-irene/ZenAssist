"""Day 16: send the 15 messages in eval/routing_messages.json through the intent router.

A message passes if it takes the expected path and its reply contains the expected text, which
shows that the expected action was carried out. No ticket is ever confirmed, so none is
created. Writes docs/day16_routing_results.md and exits with 1 if any message fails.

Run from the project root (about 25 paid calls):
    .venv312\\Scripts\\python -m eval.routing_eval
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.intent_classifier import Intent
from app.retriever_switch import retrieve_configured
from app.router import RouteResult, route_message
from app.settings import PROJECT_ROOT
from app.structured_output import StructuredOutputError
from claude_client import load_config

MESSAGES_PATH = PROJECT_ROOT / "eval" / "routing_messages.json"
REPORT_PATH = PROJECT_ROOT / "docs" / "day16_routing_results.md"
WORKERS = 5


@dataclass(frozen=True)
class Case:
    """One test message with its expected path and action."""

    id: str
    type: str
    message: str
    expected_intent: Intent
    expected_action: str
    reply_contains: str
    why: str


def load_cases(path: Path = MESSAGES_PATH) -> list[Case]:
    """Read the messages. An unknown intent or field raises an error."""
    items = json.loads(path.read_text(encoding="utf-8"))
    return [Case(**{**item, "expected_intent": Intent(item["expected_intent"])}) for item in items]


def find_failures(case: Case, result: RouteResult) -> list[str]:
    """What is wrong with the result, or [] if it passes."""
    failures = []
    if result.intent != case.expected_intent:
        failures.append(f"intent was {result.intent}")
    if case.reply_contains.casefold() not in result.reply.casefold():
        failures.append(f"reply lacks '{case.reply_contains}'")
    return failures


def cell(text: str) -> str:
    """Text made safe for one Markdown table cell."""
    return "<br>".join(text.strip().splitlines()).replace("|", "\\|")


def build_report(cases: Sequence[Case], results: Sequence[RouteResult], model: str) -> str:
    rows = []
    passed = 0
    for case, result in zip(cases, results, strict=True):
        failures = find_failures(case, result)
        passed += not failures
        check = "PASS" if not failures else f"**FAIL**: {cell('; '.join(failures))}"
        rows.append(
            f"| {case.id} | {case.type} | {cell(case.message)} | `{case.expected_intent}` | "
            f"{cell(case.expected_action)} | `{result.intent}` | {cell(result.reply)} | {check} |"
        )
    return "\n".join(
        [
            "# Day 16: intent router test",
            "",
            f"**Model:** `{model}`. **Date:** {date.today().isoformat()}.",
            ("**Made by:** `eval/routing_eval.py` from `eval/routing_messages.json`, which also "
            "gives the reason for each expected intent. Each message was sent once."),
            "",
            f"**Passed:** {passed} of {len(cases)} (expected intent, and expected text in the reply)",
            "",
            "| # | Type | Message | Expected intent | Expected action | Actual intent | Reply | Check |",
            "|---|---|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def main() -> None:
    model = load_config().model
    cases = load_cases()
    retrieve_configured(cases[0].message)  # load the embedding model once, before the threads
    with ThreadPoolExecutor(WORKERS) as pool:
        try:
            results = list(pool.map(lambda case: route_message(case.message), cases))
        except StructuredOutputError as exc:
            sys.exit(f"Stopped, no report written: {exc}")
    REPORT_PATH.write_text(build_report(cases, results, model), encoding="utf-8")
    failed = 0
    for case, result in zip(cases, results, strict=True):
        if failures := find_failures(case, result):
            failed += 1
            print(f"FAIL {case.id}: {'; '.join(failures)}")
    print(f"{len(cases) - failed} of {len(cases)} passed. Report: {REPORT_PATH}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
