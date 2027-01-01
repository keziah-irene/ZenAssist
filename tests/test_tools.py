"""Tests for app/tools.py: policy owners and the two ticket steps."""

from __future__ import annotations

import inspect
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app import tools
from app.models import MAX_TICKET_SUMMARY_LENGTH, Ticket, TicketArguments
from app.settings import DEFAULT_POLICY_DIR
from app.tools import ToolError, create_ticket, get_policy_owner, propose_ticket
from loader import load_documents


def read_tickets(path: Path) -> list[dict[str, str]]:
    """The saved tickets, without the user_id that is stored with each one."""
    saved = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return [{key: value for key, value in item.items() if key != "user_id"} for item in saved]


# ---------- get_policy_owner ----------


def test_owner_matches_golden_question_q14() -> None:
    result = get_policy_owner("POL-FIN-001")
    assert result.model_dump() == {
        "doc_id": "POL-FIN-001",
        "title": "Travel and Expense Policy",
        "owner": "Finance Operations",
        "contact": "finance-ops@zencorp.example",
    }


def test_every_policy_has_an_owner_and_contact() -> None:
    documents = load_documents(DEFAULT_POLICY_DIR)
    assert documents
    for document in documents:
        result = get_policy_owner(document["doc_id"])
        assert result.owner == document["owner"]
        assert result.contact.endswith("@zencorp.example")


def test_doc_id_ignores_case_and_spaces() -> None:
    assert get_policy_owner(" pol-sec-001 ").owner == "Information Security"


def test_unknown_policy() -> None:
    with pytest.raises(ToolError, match="No policy found with ID POL-HR-999"):
        get_policy_owner("POL-HR-999")


@pytest.mark.parametrize("doc_id", ["", "travel policy", "../POL-HR-001", None])
def test_malformed_doc_id(doc_id: str) -> None:
    with pytest.raises(ToolError, match="must look like"):
        get_policy_owner(doc_id)


def test_missing_policy_folder(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="documents could not be read"):
        get_policy_owner("POL-HR-001", policy_dir=tmp_path / "missing")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "could not be read"),
        ("{not json", "could not be read"),
        ("[]", "expected format"),
        ('{"contacts": {}}', "owned by HR Operations, but no contact"),
    ],
)
def test_bad_contact_list(tmp_path: Path, content: str | None, message: str) -> None:
    path = tmp_path / "contacts.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(ToolError, match=message):
        get_policy_owner("POL-HR-001", contacts_path=path)


# ---------- tickets ----------


def proposal(category: str = "IT", summary: str = "Laptop will not start") -> TicketArguments:
    return TicketArguments.model_validate({"category": category, "summary": summary})


def create(category: str, summary: str, user_id: str = "asha") -> Ticket:
    ticket = create_ticket(proposal(category, summary), "yes", user_id)
    assert isinstance(ticket, Ticket)
    return ticket


def test_proposing_writes_nothing(tickets_in_tmp: Path) -> None:
    result = propose_ticket("IT", "  Laptop will not start  ")
    assert (result.category, result.summary) == ("IT", "Laptop will not start")
    assert "waiting" in result.status
    assert not tickets_in_tmp.exists()


@pytest.mark.parametrize(
    ("category", "summary"),
    [("Legal", "Laptop broken"), ("", "Laptop broken"), (None, "Laptop broken"), ("IT", "ab"),
     ("IT", "   "), ("IT", "x" * (MAX_TICKET_SUMMARY_LENGTH + 1)), ("IT", None)],
)
def test_invalid_proposal(category: str, summary: str) -> None:
    with pytest.raises(ToolError, match="Finance, HR, IT"):
        propose_ticket(category, summary)


def test_confirmed_ticket_is_returned_and_written(tickets_in_tmp: Path) -> None:
    ticket = create_ticket(proposal(), "Yes", "asha")
    assert (ticket.category, ticket.summary) == ("IT", "Laptop will not start")
    assert ticket.status == "open"
    assert read_tickets(tickets_in_tmp) == [ticket.model_dump()]


def test_yes_without_a_proposal_writes_nothing(tickets_in_tmp: Path) -> None:
    with pytest.raises(ToolError, match="no ticket waiting"):
        create_ticket(None, "yes", "asha")
    assert not tickets_in_tmp.exists()


@pytest.mark.parametrize("reply", ["", "no", "ok", "maybe", "yes, but make it HR", "yes?no"])
def test_proposal_without_a_yes_writes_nothing(tickets_in_tmp: Path, reply: str) -> None:
    with pytest.raises(ToolError, match="not confirmed"):
        create_ticket(proposal(), reply, "asha")
    assert not tickets_in_tmp.exists()


def test_proposal_cannot_be_changed_after_it_is_shown() -> None:
    with pytest.raises(ValueError, match="frozen"):
        proposal().summary = "Something else"


def test_tickets_are_appended_one_per_line(tickets_in_tmp: Path) -> None:
    first = create("HR", "Line one\nline two")
    second = create("Finance", "Claim of ₹500")
    assert read_tickets(tickets_in_tmp) == [first.model_dump(), second.model_dump()]
    assert first.ticket_id != second.ticket_id


def test_parallel_tickets_are_all_written(tickets_in_tmp: Path) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        created = list(pool.map(lambda n: create("IT", f"Request {n}", f"user{n}"), range(40)))
    written = read_tickets(tickets_in_tmp)
    assert {item["ticket_id"] for item in written} == {ticket.ticket_id for ticket in created}
    assert len(written) == 40


def test_write_failure_is_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(tools.TICKETS_FILE_ENV, str(tmp_path))  # a folder, not a file
    with pytest.raises(ToolError, match="could not be saved"):
        create_ticket(proposal(), "yes", "asha")


# ---------- at most 3 tickets per user per hour ----------


def save_old_ticket(path: Path, minutes_ago: float, user_id: str | None = "asha") -> None:
    created = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    item = {"created_at": created.strftime(tools.TIME_FORMAT)}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(item | ({"user_id": user_id} if user_id else {})) + "\n")


def test_limit_is_per_user(tickets_in_tmp: Path) -> None:
    for number in range(3):
        create("IT", f"Request {number}")
    with pytest.raises(ToolError, match="limit of 3 tickets per hour"):
        create("IT", "Request 4")
    create("IT", "Another user", "ravi")
    assert len(read_tickets(tickets_in_tmp)) == 4


def test_only_the_last_hour_counts(tickets_in_tmp: Path) -> None:
    for minutes in (61, 59, 30):
        save_old_ticket(tickets_in_tmp, minutes)
    save_old_ticket(tickets_in_tmp, 5, user_id=None)  # saved before users were recorded
    create("IT", "Third in this hour")
    with pytest.raises(ToolError, match="limit"):
        create("IT", "Fourth in this hour")


def test_simultaneous_requests_cannot_pass_the_limit(tickets_in_tmp: Path) -> None:
    def attempt(number: int) -> bool:
        try:
            create("IT", f"Request {number}")
        except ToolError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(20))) == 3
    assert len(read_tickets(tickets_in_tmp)) == 3


@pytest.mark.parametrize("content", ["{broken", "[]"])
def test_unreadable_tickets_do_not_bypass_the_limit(tickets_in_tmp: Path, content: str) -> None:
    tickets_in_tmp.parent.mkdir(parents=True)
    tickets_in_tmp.write_text(content + "\n", encoding="utf-8")
    with pytest.raises(ToolError, match="could not be saved"):
        create("IT", "Laptop broken")
    assert tickets_in_tmp.read_text("utf-8") == content + "\n"


# ---------- dry run ----------


def test_dry_run_shows_the_ticket_but_writes_nothing(
    tickets_in_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRY_RUN", "true")
    preview = create_ticket(proposal(), "yes", "asha")
    assert preview.model_dump() == {
        "category": "IT", "summary": "Laptop will not start", "status": "dry run: not created"
    }
    assert not tickets_in_tmp.parent.exists()  # not even the folder


@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), (" TRUE ", True), ("1", True), ("ture", True),
     ("", False), ("false", False), ("False", False), ("0", False), ("no", False), ("off", False)],
)
def test_dry_run_values(monkeypatch: pytest.MonkeyPatch, value: str, expected: bool) -> None:
    monkeypatch.setenv("DRY_RUN", value)
    assert tools.is_dry_run() is expected


def test_dry_run_makes_the_same_checks(
    tickets_in_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(3):
        create("IT", f"Request {number}")
    before = tickets_in_tmp.read_bytes()
    monkeypatch.setenv("DRY_RUN", "true")
    with pytest.raises(ToolError, match="limit of 3"):
        create_ticket(proposal(), "yes", "asha")
    with pytest.raises(ToolError, match="not confirmed"):
        create_ticket(proposal(), "ok", "ravi")
    with pytest.raises(ToolError, match="no ticket waiting"):
        create_ticket(None, "yes", "ravi")
    assert tickets_in_tmp.read_bytes() == before


def test_default_ticket_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(tools.TICKETS_FILE_ENV)
    assert tools.tickets_path() == tools.PROJECT_ROOT / "tickets.jsonl"


# ---------- definitions ----------


def test_definitions_match_the_functions() -> None:
    definitions = {item["function"]["name"]: item["function"] for item in tools.TOOL_DEFINITIONS}
    assert set(definitions) == {"get_policy_owner", "propose_ticket"}  # the model cannot write
    for name, definition in definitions.items():
        parameters = inspect.signature(getattr(tools, name)).parameters.values()
        required = [item.name for item in parameters if item.default is inspect.Parameter.empty]
        assert definition["parameters"]["required"] == required
        assert set(definition["parameters"]["properties"]) == set(required)
