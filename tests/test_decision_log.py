"""Tests for app/decision_log.py and the decisions logged by the chat and the router."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from app import conversation, decision_log, router, tool_loop
from app.conversation import ConversationState, reply_to
from app.decision_log import (
    TurnLog,
    format_replay,
    mask_secrets,
    read_records,
    select_conversation,
)
from app.intent_classifier import Intent, IntentResult
from app.models import TicketArguments
from app.router import TicketDraft, route_message
from app.structured_output import StructuredOutputError
from app.tool_loop import ToolLoopError
from claude_client import ClaudeClientError, ModelResponse, ToolCall

PENDING = TicketArguments(category="IT", summary="Broken mouse")
FIELDS = {"ts", "conversation_id", "turn_id", "message", "intent", "tool", "arguments", "result"}


def summary(records: list[dict[str, Any]]) -> list[tuple[str, str | None]]:
    return [(record["intent"], record["tool"]) for record in records]


@pytest.fixture
def classify(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake = MagicMock()
    monkeypatch.setattr(router, "classify_intent", fake)
    return fake


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Claude's scripted replies in the chat."""
    fake = MagicMock()
    monkeypatch.setattr(tool_loop, "send_messages", fake)
    monkeypatch.setattr(tool_loop, "find_context", lambda _: tool_loop.NO_CONTEXT)
    return fake


def asks(*calls: tuple[str, str]) -> ModelResponse:
    requests = tuple(ToolCall(f"c{i}", name, text) for i, (name, text) in enumerate(calls))
    return ModelResponse("", 1, 1, model="test/model", tool_calls=requests)


def says(text: str) -> ModelResponse:
    return ModelResponse(text, 1, 1, model="test/model")


# ---------- router ----------


def test_router_conversation_can_be_replayed(
    classify: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    classify.side_effect = [
        IntentResult(intent=Intent.OWNER_LOOKUP, confidence="high"),
        IntentResult(intent=Intent.TICKET, confidence="high"),
    ]
    draft = TicketDraft(category="IT", summary="Broken mouse")
    monkeypatch.setattr(router, "request_json", MagicMock(return_value=draft))
    replies = [route_message("Who owns POL-HR-001?", conversation_id="c1")]
    replies.append(route_message("My mouse broke", conversation_id="c1"))
    route_message("no", PENDING, conversation_id="other")
    replies.append(route_message("yes", replies[1].pending_ticket, "asha", "c1"))

    records = select_conversation(read_records(), "c1")
    assert all(set(record) == FIELDS for record in records)
    assert summary(records) == [
        ("owner_lookup", "get_policy_owner"), ("owner_lookup", None),
        ("ticket", None),
        ("ticket", "create_ticket"), ("ticket", None),
    ]
    assert records[0]["arguments"] == {"doc_id": "POL-HR-001"}
    assert records[0]["result"]["owner"] == "HR Operations"
    assert records[3]["arguments"] == {
        "pending": PENDING.model_dump(), "reply": "yes", "user_id": "asha"
    }
    assert replies[2].ticket is not None
    assert records[3]["result"]["ticket_id"] == replies[2].ticket.ticket_id

    replay = format_replay(records)
    messages = ["You: Who owns POL-HR-001?", "You: My mouse broke", "You: yes"]
    expected = [text for pair in zip(messages, (r.reply for r in replies), strict=True) for text in pair]
    positions = [replay.index(text) for text in expected]
    assert positions == sorted(positions)


def test_blocked_tool_is_logged(classify: MagicMock, monkeypatch: pytest.MonkeyPatch) -> None:
    classify.return_value = IntentResult(intent=Intent.POLICY_QA, confidence="high")
    monkeypatch.setitem(router.ROUTES, Intent.POLICY_QA, router.look_up_owner)
    route_message("Who owns POL-HR-001?")
    blocked = read_records()[0]
    assert (blocked["intent"], blocked["tool"]) == ("policy_qa", "get_policy_owner")
    assert "not allowed" in blocked["result"]["error"]


def test_failed_message_is_logged_without_error_details(classify: MagicMock) -> None:
    classify.side_effect = StructuredOutputError("provider detail")
    with pytest.raises(StructuredOutputError):
        route_message("Hello")
    [record] = read_records()
    assert (record["intent"], record["tool"]) == ("not_classified", None)
    assert record["result"] == {"error": "StructuredOutputError"}
    assert "Error: StructuredOutputError" in format_replay([record])


# ---------- chat ----------


def test_chat_conversation_is_logged(claude: MagicMock) -> None:
    claude.side_effect = [
        asks(("propose_ticket", '{"category": "IT", "summary": "Broken mouse"}'),
             ("get_policy_owner", "{bad")),
        says("Please check."),
        says("You are welcome."),
    ]
    state = ConversationState()
    for text in ("My mouse broke", "yes", "Thanks"):
        _, state = reply_to(text, state)
    records = select_conversation(read_records())
    assert {record["conversation_id"] for record in records} == {state.conversation_id}
    assert summary(records) == [
        ("ticket", "propose_ticket"), ("owner_lookup", "get_policy_owner"), ("owner_lookup", None),
        ("ticket", "create_ticket"), ("ticket", None),
        ("not_classified", None),
    ]
    assert records[0]["arguments"] == PENDING.model_dump()
    assert records[1]["arguments"] == "{bad"
    assert "not valid JSON" in records[1]["result"]["error"]
    assert records[3]["result"]["ticket_id"].startswith("TKT-")
    assert records[5]["result"] == {"reply": "You are welcome."}


def test_tools_run_before_a_failure_are_logged(claude: MagicMock) -> None:
    claude.side_effect = [
        asks(("get_policy_owner", '{"doc_id": "POL-HR-001"}')), ClaudeClientError("secret detail")
    ]
    with pytest.raises(ToolLoopError):
        reply_to("Who owns POL-HR-001?", ConversationState())
    tool, final = read_records()
    assert tool["result"]["owner"] == "HR Operations"
    assert final["result"] == {"error": "ToolLoopError"}


def test_summarising_keeps_the_conversation_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conversation, "request_json", MagicMock(return_value=conversation.EMPTY_NOTES))
    turn = conversation.Turn("Hi", ({"role": "user", "content": "Hi"},))
    state = ConversationState(turns=(turn,) * 7)
    assert conversation.compact(state).conversation_id == state.conversation_id


# ---------- the log itself ----------


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("My password is Hunter2!", "My password is [REDACTED]"),
        ("pwd: hunter", "pwd: [REDACTED]"),
        ("api key = abc", "api key = [REDACTED]"),
        ("use sk-or-v1-abcdef123456", "use [REDACTED]"),
        ("My password is not working", "My password is not working"),
        ("How long must my password be?", "How long must my password be?"),
    ],
)
def test_secrets_are_masked(text: str, masked: str) -> None:
    assert mask_secrets({"a": [text]}) == {"a": [masked]}


def test_secret_is_masked_in_every_field(decision_log_in_tmp: Path) -> None:
    with TurnLog("c1", "password: abc123") as turn:
        turn.add_tool("propose_ticket", {"summary": "password: abc123"}, {"x": "password: abc123"})
        turn.reply = "password: abc123"
    assert "abc123" not in decision_log_in_tmp.read_text("utf-8")


def test_secret_repeated_by_claude_is_masked(decision_log_in_tmp: Path) -> None:
    with TurnLog("c1", "My password is Test123! Raise a ticket.") as turn:
        turn.add_tool("propose_ticket", {"summary": "Reset Test123!"}, {"error": "Test123"})
        turn.reply = "Please change it: Test123! is too short."
    assert "Test123" not in decision_log_in_tmp.read_text("utf-8")
    assert read_records()[-1]["result"]["reply"].endswith("is too short.")


def test_logging_problem_does_not_break_the_reply(
    classify: MagicMock, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("DECISION_LOG", str(tmp_path))  # a folder, so writing fails
    classify.return_value = IntentResult(intent=Intent.CLARIFY, confidence="high")
    assert route_message("PRIVATE").reply == router.CLARIFY_REPLY
    assert "Decision log not written" in caplog.text
    assert "PRIVATE" not in caplog.text


def test_damaged_line_is_skipped(
    decision_log_in_tmp: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with TurnLog("c1", "Hi") as turn:
        turn.reply = "Hello"
    with decision_log_in_tmp.open("a", encoding="utf-8") as file:
        file.write('{"ts": "2027\n')
    with caplog.at_level(logging.WARNING):
        assert len(read_records()) == 1
    assert "line 2 is damaged" in caplog.text


def test_replay_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], decision_log_in_tmp: Path
) -> None:
    monkeypatch.setattr(sys, "argv", ["decision_log"])
    with pytest.raises(SystemExit, match="no decision log"):
        decision_log.main()
    for name in ("c1", "c2"):
        with TurnLog(name, f"Message {name}") as turn:
            turn.reply = "Hello"
    before = decision_log_in_tmp.read_bytes()
    decision_log.main()
    assert "Message c2" in (latest := capsys.readouterr().out) and "Message c1" not in latest
    monkeypatch.setattr(sys, "argv", ["decision_log", "c1"])
    decision_log.main()
    assert "Message c1" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["decision_log", "missing"])
    with pytest.raises(SystemExit, match="not in the decision log"):
        decision_log.main()
    assert decision_log_in_tmp.read_bytes() == before  # a replay adds nothing
    assert all(json.loads(line) for line in before.splitlines())
