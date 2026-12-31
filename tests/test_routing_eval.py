"""Tests for eval/routing_eval.py and its 15 messages. No model calls."""

from __future__ import annotations

from collections import Counter

from app.intent_classifier import Intent
from app.router import RouteResult
from eval.routing_eval import build_report, find_failures, load_cases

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


def test_report_shows_failures_and_keeps_the_table_intact() -> None:
    results = [
        RouteResult(intent=Intent.POLICY_QA, reply="10 | days\n[POL-HR-001 2.1]"),
        RouteResult(intent=Intent.TICKET, reply="Information Security"),
    ]
    report = build_report(CASES[:2], results, "test/model")
    assert "**Passed:** 1 of 2" in report
    assert "10 \\| days<br>[POL-HR-001 2.1]" in report
    assert "**FAIL**: intent was ticket" in report
