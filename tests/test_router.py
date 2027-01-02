"""Tests for app/router.py. No real API calls."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from app import router
from app.intent_classifier import Intent, IntentResult
from app.models import Answer, Citation, TicketArguments
from app.retrieval import InvalidQueryError
from app.router import (
    ALLOWED_TOOLS,
    CLARIFY_REPLY,
    REFUSAL_REPLY,
    ROUTES,
    TICKET_DETAILS_REPLY,
    PolicyMatch,
    TicketDraft,
    ToolNotAllowedError,
    route_message,
    run_allowed_tool,
)
from app.structured_output import StructuredOutputError
from app.ticket_confirmation import (
    DRAFT_DROPPED_NOTE,
    TICKET_CANCELLED_REPLY,
    read_confirmation,
)
from app.tools import ToolError

PENDING = TicketArguments(category="IT", summary="Laptop screen is cracked")
ANSWER = Answer(
    answer="18 days. [POL-HR-001 1.1]",
    citations=[Citation(doc_id="POL-HR-001", section="1.1")],
    confidence="high",
)
STEPS = ("classify_intent", "answer_with_rag", "request_json")


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch) -> dict[str, MagicMock]:
    """Spies on every step. The two tools still run; model calls are scripted."""
    spies = {"classify_intent": MagicMock()}
    spies["request_json"] = MagicMock(return_value=None)
    spies["answer_with_rag"] = MagicMock(return_value=ANSWER)
    for name in STEPS:
        monkeypatch.setattr(router, name, spies[name])
    for name, tool in router.TOOLS.items():
        spies[name] = MagicMock(wraps=tool)
        monkeypatch.setitem(router.TOOLS, name, spies[name])
    return spies


def set_intent(steps: dict[str, MagicMock], intent: Intent) -> None:
    steps["classify_intent"].return_value = IntentResult(intent=intent, confidence="high")


def called(steps: dict[str, MagicMock]) -> set[str]:
    return {name for name, spy in steps.items() if spy.called}


# ---------- each intent follows its own path, and only that one ----------


def test_every_intent_has_a_route() -> None:
    assert set(ROUTES) == set(Intent)


def test_policy_qa_uses_rag(steps: dict[str, MagicMock]) -> None:
    set_intent(steps, Intent.POLICY_QA)
    result = route_message("How many leave days do I get?")
    assert (result.intent, result.reply, result.answer) == (Intent.POLICY_QA, ANSWER.answer, ANSWER)
    assert steps["answer_with_rag"].call_args.args == ("How many leave days do I get?",)
    assert called(steps) == {"classify_intent", "answer_with_rag"}


def test_owner_lookup_uses_get_policy_owner(steps: dict[str, MagicMock]) -> None:
    set_intent(steps, Intent.OWNER_LOOKUP)
    steps["request_json"].return_value = PolicyMatch(doc_ids=["POL-FIN-001"])
    result = route_message("Who owns the travel policy?")
    assert result.intent is Intent.OWNER_LOOKUP
    assert "Finance Operations" in result.reply
    assert "finance-ops@zencorp.example" in result.reply
    steps["get_policy_owner"].assert_called_once_with(doc_id="POL-FIN-001")
    assert called(steps) == {"classify_intent", "request_json", "get_policy_owner"}


def test_ticket_is_drafted_but_not_created(
    steps: dict[str, MagicMock], tickets_in_tmp: Path
) -> None:
    set_intent(steps, Intent.TICKET)
    steps["request_json"].return_value = TicketDraft(category="IT", summary=PENDING.summary)
    result = route_message("My laptop screen is cracked")
    assert result.pending_ticket == PENDING
    assert result.ticket is None
    assert "Category: IT" in result.reply and PENDING.summary in result.reply
    assert called(steps) == {"classify_intent", "request_json"}
    assert not tickets_in_tmp.exists()


@pytest.mark.parametrize(
    ("intent", "reply"),
    [(Intent.OUT_OF_SCOPE, REFUSAL_REPLY), (Intent.CLARIFY, CLARIFY_REPLY)],
)
def test_fixed_replies_run_nothing_else(
    steps: dict[str, MagicMock], intent: Intent, reply: str
) -> None:
    set_intent(steps, intent)
    result = route_message("Some message")
    assert (result.intent, result.reply) == (intent, reply)
    assert called(steps) == {"classify_intent"}


@pytest.mark.parametrize("intent", list(Intent))
def test_low_confidence_asks_instead_of_guessing(
    steps: dict[str, MagicMock], intent: Intent
) -> None:
    steps["classify_intent"].return_value = IntentResult(intent=intent, confidence="low")
    result = route_message("Some message")
    assert (result.intent, result.reply) == (Intent.CLARIFY, CLARIFY_REPLY)
    assert called(steps) == {"classify_intent"}


def test_medium_confidence_follows_the_intent(steps: dict[str, MagicMock]) -> None:
    steps["classify_intent"].return_value = IntentResult(
        intent=Intent.OUT_OF_SCOPE, confidence="medium"
    )
    assert route_message("Some message").intent is Intent.OUT_OF_SCOPE


# ---------- tool allow-list ----------

OWNER_TOOL, TICKET_TOOL = "get_policy_owner", "create_ticket"


def test_allow_list_covers_every_intent() -> None:
    assert dict(ALLOWED_TOOLS) == {
        Intent.POLICY_QA: set(),
        Intent.OWNER_LOOKUP: {OWNER_TOOL},
        Intent.TICKET: {TICKET_TOOL},
        Intent.OUT_OF_SCOPE: set(),
        Intent.CLARIFY: set(),
    }


@pytest.mark.parametrize("intent", list(Intent))
@pytest.mark.parametrize("tool", [OWNER_TOOL, TICKET_TOOL, "delete_policy"])
def test_only_allowed_tools_run(
    steps: dict[str, MagicMock], tickets_in_tmp: Path, intent: Intent, tool: str
) -> None:
    arguments: dict[str, dict[str, Any]] = {
        OWNER_TOOL: {"doc_id": "POL-HR-001"},
        TICKET_TOOL: {"pending": PENDING, "reply": "yes", "user_id": "asha"},
    }
    allowed = (intent, tool) in {(Intent.OWNER_LOOKUP, OWNER_TOOL), (Intent.TICKET, TICKET_TOOL)}
    if allowed:
        run_allowed_tool(intent, tool, **arguments[tool])
        assert called(steps) == {tool}
    else:
        with pytest.raises(ToolNotAllowedError):
            run_allowed_tool(intent, tool, **arguments.get(tool, {}))
        assert called(steps) == set()
        assert not tickets_in_tmp.exists()


@pytest.mark.parametrize("intent", [i for i in Intent if i is not Intent.OWNER_LOOKUP])
def test_a_path_cannot_use_a_tool_of_another_intent(
    steps: dict[str, MagicMock], monkeypatch: pytest.MonkeyPatch, intent: Intent
) -> None:
    """Even if an intent is sent down the wrong path by mistake, its tool does not run."""
    set_intent(steps, intent)
    monkeypatch.setitem(ROUTES, intent, router.look_up_owner)
    assert "not allowed" in route_message("Who owns POL-HR-001?").reply
    steps[OWNER_TOOL].assert_not_called()


def test_blocked_tool_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ToolNotAllowedError):
        run_allowed_tool(Intent.CLARIFY, TICKET_TOOL, pending=PENDING, reply="yes")
    assert "Tool blocked. intent=clarify tool=create_ticket" in caplog.text
    assert PENDING.summary not in caplog.text


# ---------- owner lookup ----------


def test_policy_id_in_the_message_needs_no_matching(steps: dict[str, MagicMock]) -> None:
    set_intent(steps, Intent.OWNER_LOOKUP)
    result = route_message("Who owns pol-hr-001 and POL-SEC-001, and again POL-HR-001?")
    assert [call.kwargs["doc_id"] for call in steps["get_policy_owner"].call_args_list] == [
        "POL-HR-001", "POL-SEC-001",
    ]
    assert "hr-ops@zencorp.example" in result.reply
    steps["request_json"].assert_not_called()


def test_unknown_policy_id_is_explained(steps: dict[str, MagicMock]) -> None:
    set_intent(steps, Intent.OWNER_LOOKUP)
    assert route_message("Who owns POL-HR-999?").reply == "No policy found with ID POL-HR-999."


@pytest.mark.parametrize(
    "match", [None, PolicyMatch(doc_ids=[]), PolicyMatch(doc_ids=["POL-HR-999"])]
)
def test_unmatched_policy_name_lists_the_policies(
    steps: dict[str, MagicMock], match: PolicyMatch | None
) -> None:
    set_intent(steps, Intent.OWNER_LOOKUP)
    steps["request_json"].return_value = match
    reply = route_message("Who owns the parking policy?").reply
    assert "could not find that policy" in reply
    assert "Leave Policy" in reply
    steps["get_policy_owner"].assert_not_called()


def test_unreadable_policies_are_explained(
    steps: dict[str, MagicMock], monkeypatch: pytest.MonkeyPatch
) -> None:
    set_intent(steps, Intent.OWNER_LOOKUP)
    monkeypatch.setattr(router, "load_documents", MagicMock(side_effect=OSError("C:/secret")))
    reply = route_message("Who owns the leave policy?").reply
    assert reply == "The policy documents could not be read."


# ---------- ticket flow ----------


def test_yes_creates_exactly_the_shown_ticket(
    steps: dict[str, MagicMock], tickets_in_tmp: Path
) -> None:
    result = route_message("Yes, please create it.", PENDING)
    [saved] = [json.loads(line) for line in tickets_in_tmp.read_text().splitlines()]
    assert (saved["category"], saved["summary"]) == (PENDING.category, PENDING.summary)
    assert result.ticket is not None and result.ticket.ticket_id == saved["ticket_id"]
    assert saved["ticket_id"] in result.reply
    assert result.pending_ticket is None
    assert called(steps) == {"create_ticket"}


def test_ticket_limit_applies_to_the_router(
    steps: dict[str, MagicMock], tickets_in_tmp: Path
) -> None:
    results = [route_message("yes", PENDING, "asha") for _ in range(4)]
    assert [result.ticket is not None for result in results] == [True, True, True, False]
    assert "limit of 3 tickets per hour" in results[-1].reply
    assert len(tickets_in_tmp.read_text("utf-8").splitlines()) == 3


def test_dry_run_shows_the_ticket_without_creating_it(
    steps: dict[str, MagicMock], tickets_in_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRY_RUN", "true")
    result = route_message("yes", PENDING)
    assert result.reply.startswith("Dry run: I would create this IT ticket")
    assert PENDING.summary in result.reply
    assert (result.ticket, result.pending_ticket) == (None, None)
    assert not tickets_in_tmp.exists()


def test_no_cancels_the_ticket(steps: dict[str, MagicMock], tickets_in_tmp: Path) -> None:
    result = route_message("No thanks", PENDING)
    assert result.reply == TICKET_CANCELLED_REPLY
    assert result.pending_ticket is None
    assert not tickets_in_tmp.exists()


def test_another_message_drops_the_draft_and_is_routed(
    steps: dict[str, MagicMock], tickets_in_tmp: Path
) -> None:
    set_intent(steps, Intent.POLICY_QA)
    result = route_message("How many leave days do I get?", PENDING)
    assert result.reply == f"{DRAFT_DROPPED_NOTE}\n{ANSWER.answer}"
    assert result.pending_ticket is None
    assert not tickets_in_tmp.exists()


def test_yes_without_a_draft_creates_nothing(
    steps: dict[str, MagicMock], tickets_in_tmp: Path
) -> None:
    set_intent(steps, Intent.CLARIFY)
    assert route_message("Yes, please create it.").reply == CLARIFY_REPLY
    assert not tickets_in_tmp.exists()


def test_failed_save_keeps_the_draft(steps: dict[str, MagicMock]) -> None:
    steps["create_ticket"].side_effect = ToolError("The ticket could not be saved.")
    result = route_message("yes", PENDING)
    assert result.ticket is None
    assert result.pending_ticket == PENDING
    assert "could not be saved" in result.reply


@pytest.mark.parametrize("draft", [None, TicketDraft(category="IT", summary=None)])
def test_ticket_without_details_asks_for_them(
    steps: dict[str, MagicMock], draft: TicketDraft | None
) -> None:
    set_intent(steps, Intent.TICKET)
    steps["request_json"].return_value = draft
    result = route_message("Raise a ticket")
    assert (result.reply, result.pending_ticket) == (TICKET_DETAILS_REPLY, None)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("yes", True), ("YES!", True), ("Yes, please create it.", True), ("yes yes", True),
        ("ok yes", True), ("ok", None), ("Ok, go ahead", None), ("Please create it", None),
        ("sure, thanks", None),
        ("no", False), ("Don't create it", False), ("never mind", False), ("Cancel, please", False),
        ("yes, but change it to HR", None), ("yes or no?", None), ("no, make it HR", None),
        ("please", None), ("Is it ok?", None), ("yesterday", None), ("...", None),
        ("No one can log in", None),
    ],
)
def test_read_confirmation(message: str, expected: bool | None) -> None:
    assert read_confirmation(message) is expected


# ---------- requests to approve a claim ----------

CANNOT_APPROVE = "I can't approve claims."
APPROVAL_RULE = "Claims above Rs 50,000 require Finance Head approval. [POL-FIN-001 5.1]"
OFFER = "I can create a ticket to send your request to Finance:"


def draft_reply(steps: dict[str, MagicMock], message: str, category: str = "Finance") -> str:
    set_intent(steps, Intent.TICKET)
    steps["request_json"].return_value = TicketDraft.model_validate(
        {"category": category, "summary": "Some request"}
    )
    result = route_message(message)
    assert result.pending_ticket is not None
    assert "Finance Head" not in result.pending_ticket.summary
    return result.reply


@pytest.mark.parametrize(
    "message",
    ["Approve my claim of Rs 80,000", "I need approval for my expenses",
     "Please approve this reimbursement"],
)
def test_claim_approval_is_declined_before_a_ticket_is_offered(
    steps: dict[str, MagicMock], message: str
) -> None:
    assert draft_reply(steps, message).splitlines() == [
        f"{CANNOT_APPROVE} {APPROVAL_RULE}", OFFER, "Category: Finance", "Summary: Some request",
        "Reply yes to create it or no to cancel.",
    ]


@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("My travel claim is unpaid", "Finance"),
        ("My claim was approved but not paid", "Finance"),
        ("Please approve my purchase of a chair", "Finance"),
        ("Approve my leave claim", "HR"),
    ],
)
def test_other_tickets_have_the_normal_intro(
    steps: dict[str, MagicMock], message: str, category: str
) -> None:
    reply = draft_reply(steps, message, category)
    assert reply.startswith("I can create this ticket:\n")
    assert CANNOT_APPROVE not in reply


def test_claim_rule_follows_the_policy_file(
    steps: dict[str, MagicMock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    text = (router.DEFAULT_POLICY_DIR / "POL-FIN-001.md").read_text(encoding="utf-8")
    changed = text.replace("Claims above Rs 50,000", "Claims above Rs 70,000")
    (tmp_path / "POL-FIN-001.md").write_text(changed, encoding="utf-8")
    monkeypatch.setattr(router, "DEFAULT_POLICY_DIR", tmp_path)
    assert "Claims above Rs 70,000" in draft_reply(steps, "Approve my claim")


POLICY_WITHOUT_RULE = """---
doc_id: POL-FIN-001
title: T
owner: O
version: 1
---
## 1. A
1.1 Text.
"""


@pytest.mark.parametrize("content", [None, "", POLICY_WITHOUT_RULE])
def test_missing_claim_rule_still_declines_and_offers_the_ticket(
    steps: dict[str, MagicMock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    content: str | None,
) -> None:
    if content is not None:
        (tmp_path / "POL-FIN-001.md").write_text(content, encoding="utf-8")
    monkeypatch.setattr(router, "DEFAULT_POLICY_DIR", tmp_path)
    assert draft_reply(steps, "Approve my claim").startswith(f"{CANNOT_APPROVE}\n{OFFER}\n")


# ---------- errors and logs ----------


def test_invalid_message_is_rejected_before_any_step(steps: dict[str, MagicMock]) -> None:
    with pytest.raises(InvalidQueryError):
        route_message("  ", PENDING)
    assert called(steps) == set()


def test_failed_classification_runs_no_path(steps: dict[str, MagicMock]) -> None:
    steps["classify_intent"].side_effect = StructuredOutputError("Model call failed")
    with pytest.raises(StructuredOutputError):
        route_message("My laptop is broken")
    assert called(steps) == {"classify_intent"}


def test_logs_hold_the_path_but_no_message(
    steps: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    set_intent(steps, Intent.CLARIFY)
    route_message("SECRETMESSAGE")
    assert "path=clarify" in caplog.text
    assert "SECRETMESSAGE" not in caplog.text
