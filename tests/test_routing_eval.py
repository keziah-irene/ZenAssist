"""Tests for eval/routing_eval.py and its 15 messages. No model calls."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from routing_eval import (
    Case,
    Outcome,
    build_report,
    error_category,
    find_failures,
    load_cases,
    run_all,
)

from app import json_request, router
from app.intent_classifier import Intent
from app.router import CLARIFY_REPLY, RouteResult
from claude_client import ModelResponse

CASES = load_cases()


def test_fifteen_unique_messages_cover_every_intent() -> None:
    assert [case.id for case in CASES] == [f"R{number}" for number in range(1, 16)]
    assert len({case.message for case in CASES}) == 15
    assert Counter(case.expected_intent for case in CASES) == {
        Intent.POLICY_QA: 3, Intent.OWNER_LOOKUP: 3, Intent.TICKET: 4,
        Intent.OUT_OF_SCOPE: 2, Intent.CLARIFY: 3,
    }


def test_every_message_has_an_action_and_a_reply_check() -> None:
    assert all(case.expected_action and case.reply_contains and case.why for case in CASES)


def test_right_path_and_reply_pass() -> None:
    result = RouteResult(intent=Intent.POLICY_QA, reply="10 days. [POL-HR-001 2.1]")
    assert find_failures(CASES[0], result) == []


def test_wrong_path_and_wrong_reply_are_both_reported() -> None:
    result = RouteResult(intent=Intent.TICKET, reply="10 days.")
    assert find_failures(CASES[0], result) == [
        "intent was ticket", "reply lacks 'POL-HR-001 2.1'",
    ]


@pytest.mark.parametrize(
    ("expected", "actual", "category"),
    [
        (Intent.CLARIFY, Intent.TICKET, "Missed ambiguity"),
        (Intent.CLARIFY, Intent.OUT_OF_SCOPE, "Missed ambiguity"),
        (Intent.TICKET, Intent.CLARIFY, "Unnecessary question"),
        (Intent.OUT_OF_SCOPE, Intent.TICKET, "Missed refusal"),
        (Intent.POLICY_QA, Intent.OUT_OF_SCOPE, "Wrong refusal"),
        (Intent.POLICY_QA, Intent.OWNER_LOOKUP, "Wrong path"),
    ],
)
def test_errors_are_categorised(expected: Intent, actual: Intent, category: str) -> None:
    assert error_category(expected, actual).startswith(category)


def outcome(
    intent: Intent, reply: str, router_cost: float | None = 0.0001, router_s: float = 1.0
) -> Outcome:
    return Outcome(RouteResult(intent=intent, reply=reply), 3.0, router_s, (router_cost,), (0.0002,))


GOOD = outcome(Intent.POLICY_QA, "10 | days\n[POL-HR-001 2.1]")
BAD = outcome(Intent.TICKET, "Information Security", router_s=2.0)


def test_report_counts_errors_and_keeps_the_table_intact() -> None:
    report = build_report(CASES[:2], [[GOOD, BAD]], "test/model")
    assert "| 1 | 1 of 2 (50%) | 1 of 2 (50%) | **No** |" in report
    assert "`policy_qa` (current label) | `ticket` | 1 of 1 | Wrong path" in report
    assert "Not reviewed yet" in report
    assert "10 \\| days<br>[POL-HR-001 2.1]" in report
    assert "**FAIL** in 1 of 1: intent was ticket" in report


def test_report_shows_what_the_router_adds() -> None:
    report = build_report(CASES[:2], [[GOOD, BAD]], "test/model")
    assert "| Extra model calls | 1.00 |" in report
    assert "| Extra cost, average | $0.00010 |" in report
    assert "| Extra cost per month (1,720 messages) | $0.17 |" in report
    assert "| Extra latency, median | 1.50 s |" in report
    assert "| `policy_qa` | 1 | $0.00010 | $0.00020 | 1.00 s | 2.00 s |" in report


def test_unknown_price_is_not_reported_as_free() -> None:
    unpriced = outcome(Intent.POLICY_QA, "[POL-HR-001 2.1]", router_cost=None)
    assert "| Extra cost, average | unknown |" in build_report(CASES[:1], [[unpriced]], "m")


def test_changed_label_is_also_scored_as_it_was() -> None:
    [changed] = [case for case in CASES if case.first_expected_intent]
    assert changed.id == "R10" and changed.review
    ticket = outcome(Intent.TICKET, changed.reply_contains)
    report = build_report([changed], [[ticket]], "test/model")
    assert "| 1 | 1 of 1 (100%) | 0 of 1 (0%) |" in report
    assert "`out_of_scope` (first label) | `ticket` | 1 of 1 | Missed refusal" in report


def test_router_and_path_calls_are_measured_separately(
    monkeypatch: pytest.MonkeyPatch, usage_log_in_tmp: Path
) -> None:
    def reply(message: str, **_: object) -> ModelResponse:
        text = '{"intent": "clarify", "confidence": "high"}'
        if "laptop" in message:
            text = (
                '{"category": "IT", "summary": "Laptop broken"}' if drafts.pop("next", False)
                else '{"intent": "ticket", "confidence": "high"}'
            )
            drafts["next"] = "intent" in text
        return ModelResponse(text, 1000, 10, finish_reason="stop", model="anthropic/claude-haiku-5.5")

    drafts: dict[str, bool] = {}
    monkeypatch.setattr(json_request, "ask_model", MagicMock(side_effect=reply))
    original = router.classify_intent
    cases = [
        Case("A", "t", "laptop", Intent.TICKET, "a", "Laptop broken", "w"),
        Case("B", "t", "hi", Intent.CLARIFY, "a", CLARIFY_REPLY, "w"),
    ]
    [[ticket, clarify]] = run_all(cases, runs=1)
    assert (len(ticket.router_costs), len(ticket.path_costs)) == (1, 1)
    assert (len(clarify.router_costs), len(clarify.path_costs)) == (1, 0)
    assert 0 < ticket.router_s <= ticket.total_s
    assert len([json.loads(row) for row in usage_log_in_tmp.read_text().splitlines()]) == 3
    assert router.classify_intent is original
