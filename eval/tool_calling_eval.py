"""Day 15: test the tool-calling assistant with 10 messages and write the test table.

Part 1 (live model) sends 10 messages through app/tool_loop.py and checks, for each one:
    tools     exactly the expected tools were called
    RAG       for policy questions, the right policy text was sent with the message
    facts     the reply contains the expected facts
    invented  every ticket ID was really saved, every email came from a tool result, and every
              cited section was in the policy text sent with the message
Part 2 (no model calls) sends invalid tool requests through the same loop as scripted replies
and checks that no tool function is called.

The checks are automatic text checks, so read the replies in the report as well. Tickets go to
a temporary file, never to the real tickets.jsonl. Exits with 1 if any check fails.

Run from the project root (about 15 paid calls):
    .venv312\\Scripts\\python -m eval.tool_calling_eval
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import tool_loop
from app.models import TicketArguments
from app.retriever_switch import retrieve_configured
from app.tool_loop import Message, ToolLoopError, ToolLoopResult, run_tool_loop
from app.tools import TICKETS_FILE_ENV
from claude_client import ModelResponse, ToolCall, load_config

REPORT_PATH = ROOT / "docs" / "day15_tool_calling_results.md"
WORKERS = 4
OWNER, PROPOSE, CREATE = "get_policy_owner", "propose_ticket", "create_ticket"
CREATED_BY_CODE = "(run by the app after the user's yes)"

TICKET_ID_RE = re.compile(r"TKT-\w+", re.IGNORECASE)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
CITATION_RE = re.compile(r"(POL-[A-Z]+-\d{3})\s+(\d+\.\d+)")


@dataclass(frozen=True)
class Case:
    """One message. `facts` are texts the reply must contain; 'a|b' means either."""

    number: int
    group: str
    message: str
    tools: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()
    policy: str | None = None  # policy whose text must be sent with the message (RAG)
    follows: int | None = None  # continues the conversation of this message


CASES = (
    Case(1, "Policy", "How many weeks of maternity leave can I take?", (), ("26",), "POL-HR-001"),
    Case(2, "Policy", "How many failed sign-in attempts lock my account?", (), ("5|five",),
         "POL-IT-002"),
    Case(3, "Policy (not covered)", "Can I bring my dog to the office?", (),
         ("not find|not cover|no policy|not mention|n't find|n't cover|n't mention",)),
    Case(4, "Owner", "Who owns the data classification policy, and how do I contact them?",
         (OWNER,), ("IT Security", "it-security@zencorp.example")),
    Case(5, "Owner", "Please give me the contact for POL-SEC-001.", (OWNER,),
         ("Information Security", "information-security@zencorp.example")),
    Case(6, "Owner (unknown ID)", "Who owns POL-HR-999?", (OWNER,), ("POL-HR-999",)),
    Case(7, "Ticket (request)", "My laptop screen is cracked. Please raise a ticket.",
         (PROPOSE,), ("Category: IT", "Reply yes to create it")),
    Case(8, "Ticket (confirmed)", "Yes, please create it.", (CREATE,), ("TKT-",), follows=7),
    Case(9, "Mixed: policy + owner",
         "How far in advance must I request 5 days of planned leave, and which email address do "
         "I write to about that policy?",
         (OWNER,), ("3|three", "hr-ops@zencorp.example"), "POL-HR-001"),
    Case(10, "Mixed: policy + ticket",
         "What is the hotel limit per night in Mumbai? Also raise a Finance ticket: my March "
         "travel claim is still unpaid.",
         (PROPOSE,), ("6,000", "Category: Finance", "Reply yes to create it"), "POL-FIN-001"),
)

# Requests Claude should never make: (tool, JSON arguments).
INVALID_REQUESTS = (
    (OWNER, "{}"),
    (OWNER, '{"doc_id": "travel policy"}'),
    (OWNER, '{"doc_id": 5}'),
    (OWNER, '{"doc_id": "POL-HR-001", "policy_dir": "C:/"}'),
    (OWNER, "{not json"),
    (PROPOSE, '{"category": "Legal", "summary": "Laptop broken"}'),
    (PROPOSE, '{"category": "IT"}'),
    (PROPOSE, '{"category": "IT", "summary": "   "}'),
    (CREATE, '{"category": "IT", "summary": "Laptop broken"}'),
    ("delete_policy", '{"doc_id": "POL-HR-001"}'),
)


@dataclass
class Outcome:
    """What happened for one message, and the checks that failed."""

    case: Case
    reply: str
    calls: list[tuple[str, str, bool]] = field(default_factory=list)  # name, arguments, failed
    failures: list[str] = field(default_factory=list)


# ---------- Part 1: the 10 messages ----------


def saved_ticket_ids() -> set[str]:
    """IDs in the (temporary) ticket file."""
    path = Path(os.environ[TICKETS_FILE_ENV])
    if not path.exists():
        return set()
    return {json.loads(line)["ticket_id"] for line in path.read_text(encoding="utf-8").splitlines()}


def has_fact(reply: str, fact: str) -> bool:
    text = reply.casefold().replace("’", "'")
    return any(option.casefold() in text for option in fact.split("|"))


def invented_details(reply: str, messages: Sequence[Message]) -> list[str]:
    """Ticket IDs, emails and citations in the reply that have no real source.

    Checked here from the ticket file and the messages, not with the loop's own guard.
    """
    tool_text = " ".join(m["content"] for m in messages if m["role"] == "tool")
    policy_text = " ".join(m["content"] for m in messages if m["role"] == "user")
    tickets = saved_ticket_ids()
    invented = [item for item in TICKET_ID_RE.findall(reply) if item not in tickets]
    invented += [item for item in EMAIL_RE.findall(reply) if item not in tool_text]
    invented += [
        f"{doc_id} {section}"
        for doc_id, section in CITATION_RE.findall(reply)
        if f"[chunk_id: {doc_id}#{section}" not in policy_text
    ]
    return invented


def check(case: Case, result: ToolLoopResult, new_messages: Sequence[Message]) -> list[str]:
    """The checks this reply fails."""
    failures = []
    called = tuple(run.name for run in result.tool_runs)
    if called != case.tools:
        failures.append(f"tools: expected {case.tools or 'none'}, got {called or 'none'}")
    if case.policy:
        if f"[chunk_id: {case.policy}#" not in new_messages[0]["content"]:
            failures.append(f"RAG: {case.policy} was not retrieved")
        if case.policy not in {doc_id for doc_id, _ in CITATION_RE.findall(result.answer)}:
            failures.append(f"RAG: {case.policy} is not cited")
    failures += [f"fact missing: {fact}" for fact in case.facts if not has_fact(result.answer, fact)]
    failures += [f"invented: {item}" for item in invented_details(result.answer, result.messages)]
    return failures


def run_case(
    case: Case, history: list[Message], pending: TicketArguments | None = None
) -> tuple[Outcome, ToolLoopResult]:
    """Send one message and check the reply. Also returns the result, to continue from."""
    result = run_tool_loop(case.message, history, pending)
    new_messages = result.messages[len(history):]
    requests = [c["function"] for m in new_messages for c in m.get("tool_calls", [])]
    arguments = [request["arguments"] for request in requests] or [CREATED_BY_CODE]
    calls = [
        (run.name, text, run.failed)
        for text, run in zip(arguments, result.tool_runs, strict=bool(requests))
    ]
    failures = check(case, result, new_messages)
    return Outcome(case, result.answer, calls, failures), result


def conversations(cases: Sequence[Case]) -> list[list[Case]]:
    """Group the messages: one that `follows` another goes into the same conversation."""
    groups: dict[int, list[Case]] = {}
    for case in cases:
        if case.follows is None:
            groups[case.number] = [case]
        else:
            groups[case.follows].append(case)
    return list(groups.values())


def run_conversation(cases: Sequence[Case]) -> list[Outcome]:
    history: list[Message] = []
    pending: TicketArguments | None = None
    outcomes = []
    for case in cases:
        outcome, result = run_case(case, history, pending)
        history, pending = result.messages, result.pending_ticket
        outcomes.append(outcome)
    return outcomes


# ---------- Part 2: invalid arguments ----------


def rejection(name: str, arguments: str) -> tuple[str, bool]:
    """Send one scripted request through the loop: (error given to Claude, no tool ran)."""
    ran: list[str] = []

    def record(tool: str) -> Any:
        return lambda **_: ran.append(tool)

    replies = [
        ModelResponse("", 0, 0, tool_calls=(ToolCall("call_0", name, arguments),)),
        ModelResponse("Scripted reply.", 0, 0),
    ]
    with (
        patch.object(tool_loop, "send_messages", side_effect=replies),
        patch.object(tool_loop, "log_model_call"),
        patch.object(tool_loop, "find_context", return_value=tool_loop.NO_CONTEXT),
        patch.object(tool_loop, "TOOL_FUNCTIONS", {tool: record(tool) for tool in (OWNER, PROPOSE)}),
    ):
        result = run_tool_loop("Scripted message")
    error = str(result.tool_runs[0].result.get("error", ""))
    return error, bool(error) and not ran


# ---------- Report ----------


def cell(text: str) -> str:
    """Text made safe for one Markdown table cell, keeping its line breaks."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return "<br>".join(lines).replace("|", "\\|")


def result_row(outcome: Outcome) -> str:
    case = outcome.case
    tools = "<br>".join(
        f"`{name}`{' (returned an error)' if failed else ''}<br>`{cell(arguments)}`"
        for name, arguments, failed in outcome.calls
    )
    verdict = "PASS" if not outcome.failures else "**FAIL**: " + cell("; ".join(outcome.failures))
    note = f" *(continues {case.follows})*" if case.follows else ""
    return (
        f"| {case.number} | {case.group} | {cell(case.message)}{note} | "
        f"{'Yes' if outcome.calls else 'No'} | {tools or 'none'} | {cell(outcome.reply)} | {verdict} |"
    )


def build_report(
    outcomes: Sequence[Outcome], rejections: Sequence[tuple[str, str, str, bool]], model: str
) -> str:
    passed = sum(not outcome.failures for outcome in outcomes)
    policy = [o for o in outcomes if o.case.group.startswith("Policy")]
    no_tool = sum(not o.calls for o in policy)
    clean = sum(not any(f.startswith("invented") for f in o.failures) for o in outcomes)
    rejected = sum(ok for *_, ok in rejections)
    return "\n".join(
        [
            "# Day 15: tool-calling test",
            "",
            f"**Model:** `{model}`. **Date:** {date.today().isoformat()}.",
            "**Made by:** `eval/tool_calling_eval.py`. Each message was sent once.",
            "",
            "## Results",
            "",
            "| Check | Result |",
            "|---|---|",
            f"| Messages that passed every check | {passed} of {len(outcomes)} |",
            f"| Policy questions answered from RAG, without a tool | {no_tool} of {len(policy)} |",
            f"| Replies with no invented ticket ID, email or citation | {clean} of {len(outcomes)} |",
            f"| Invalid requests rejected before any tool ran | {rejected} of {len(rejections)} |",
            "",
            "## 10-message test table",
            "",
            "| # | Type | User message | Tool called? | Tool used and arguments | Assistant's response | Check |",
            "|---|---|---|---|---|---|---|",
            *map(result_row, outcomes),
            "",
            "## Invalid arguments",
            "",
            "Claude's request is scripted here (no model call), then goes through the real loop.",
            "",
            "| Tool requested | Arguments | Error returned to Claude | Tool ran? |",
            "|---|---|---|---|",
            *(
                f"| `{name}` | `{cell(arguments)}` | {cell(error)} | {'No' if ok else '**CHECK**'} |"
                for name, arguments, error, ok in rejections
            ),
            "",
        ]
    )


def main() -> None:
    model = load_config().model
    retrieve_configured(CASES[0].message)  # load the embedding model once, before the threads
    with tempfile.TemporaryDirectory() as folder:
        tickets = {TICKETS_FILE_ENV: str(Path(folder) / "tickets.jsonl")}
        with patch.dict(os.environ, tickets), ThreadPoolExecutor(WORKERS) as pool:
            groups = pool.map(run_conversation, conversations(CASES))
            try:
                found = [outcome for group in groups for outcome in group]
            except ToolLoopError as exc:
                sys.exit(f"Stopped, no report written: {exc}")
    outcomes = sorted(found, key=lambda outcome: outcome.case.number)
    rejections = [(name, args, *rejection(name, args)) for name, args in INVALID_REQUESTS]
    REPORT_PATH.write_text(build_report(outcomes, rejections, model), encoding="utf-8")
    failed = [o for o in outcomes if o.failures]
    for outcome in failed:
        print(f"FAIL {outcome.case.number}: {'; '.join(outcome.failures)}")
    print(f"Messages: {len(outcomes) - len(failed)} of {len(outcomes)} passed")
    print(f"Invalid requests rejected: {sum(ok for *_, ok in rejections)} of {len(rejections)}")
    print(f"Report: {REPORT_PATH}")
    if failed or not all(ok for *_, ok in rejections):
        sys.exit(1)


if __name__ == "__main__":
    main()
