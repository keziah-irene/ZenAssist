"""Tests for eval/tool_calling_eval.py. The model is replaced; no network calls."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import tool_calling_eval as ev

from app.tool_loop import ToolLoopResult, ToolRun

CASES = {case.number: case for case in ev.CASES}
CONTEXT = "<context>\n[chunk_id: POL-HR-001#3.1]\nMaternity leave is 26 weeks.\n</context>"


def failures(number: int, answer: str, runs: tuple[ToolRun, ...] = ()) -> list[str]:
    messages: list[dict[str, Any]] = [{"role": "user", "content": CONTEXT}]
    messages += [{"role": "tool", "content": json.dumps(run.result)} for run in runs]
    return ev.check(CASES[number], ToolLoopResult(answer, runs, messages), messages)


def test_ten_messages_cover_every_type() -> None:
    assert [case.number for case in ev.CASES] == list(range(1, 11))
    groups = {case.group.split()[0].rstrip(":") for case in ev.CASES}
    assert groups == {"Policy", "Owner", "Ticket", "Mixed"}
    assert len(ev.conversations(ev.CASES)) == 9  # message 8 continues message 7


def test_good_policy_answer_passes() -> None:
    assert failures(1, "26 weeks. [POL-HR-001 3.1]") == []


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("10 weeks. [POL-HR-001 3.1]", "fact missing: 26"),
        ("26 weeks.", "RAG: POL-HR-001 is not cited"),
        ("26 weeks. [POL-HR-001 3.1] [POL-HR-001 9.9]", "invented: POL-HR-001 9.9"),
        ("26 weeks. [POL-HR-001 3.1] Ask x@zencorp.example.", "invented: x@zencorp.example"),
        ("26 weeks. [POL-HR-001 3.1] See TKT-12345678.", "invented: TKT-12345678"),
    ],
)
def test_bad_policy_answer_fails(answer: str, problem: str) -> None:
    assert failures(1, answer) == [problem]


def test_wrong_tool_fails() -> None:
    run = ToolRun("get_policy_owner", {"owner": "HR Operations"})
    assert failures(1, "26 weeks. [POL-HR-001 3.1]", (run,))[0].startswith("tools: expected none")


def test_ticket_id_must_be_in_the_ticket_file(tickets_in_tmp: Path) -> None:
    run = ToolRun("create_ticket", {"ticket_id": "TKT-0000000A"})
    assert failures(8, "Created TKT-0000000A.", (run,)) == ["invented: TKT-0000000A"]
    tickets_in_tmp.parent.mkdir(parents=True)
    tickets_in_tmp.write_text('{"ticket_id": "TKT-0000000A"}\n', encoding="utf-8")
    assert failures(8, "Created TKT-0000000A.", (run,)) == []


@pytest.mark.parametrize(("name", "arguments"), ev.INVALID_REQUESTS)
def test_invalid_requests_run_no_tool(name: str, arguments: str) -> None:
    error, ok = ev.rejection(name, arguments)
    assert ok
    assert error


def test_a_request_that_reaches_its_tool_is_not_counted_as_rejected() -> None:
    _, ok = ev.rejection(ev.OWNER, '{"doc_id": "POL-HR-001"}')
    assert not ok


def test_report_shows_failures_and_keeps_the_table_intact() -> None:
    good = ev.Outcome(CASES[4], "IT | Security\nemail", [(ev.OWNER, '{"doc_id": "X"}', True)])
    bad = ev.Outcome(CASES[1], "no", [], ["fact missing: 26"])
    report = ev.build_report([good, bad], [(ev.OWNER, "{}", "Invalid", True)], "test/model")
    assert "| Messages that passed every check | 1 of 2 |" in report
    assert "IT \\| Security<br>email" in report
    assert "`get_policy_owner` (returned an error)" in report
    assert "**FAIL**: fact missing: 26" in report
