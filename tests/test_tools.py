"""Tests for app/tools.py: get_policy_owner and create_ticket."""

from __future__ import annotations

import inspect
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app import tools
from app.models import MAX_TICKET_SUMMARY_LENGTH
from app.settings import DEFAULT_POLICY_DIR
from app.tools import ToolError, create_ticket, get_policy_owner
from loader import load_documents


def read_tickets(path: Path) -> list[dict[str, str]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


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


# ---------- create_ticket ----------


def test_ticket_is_returned_and_written(tickets_in_tmp: Path) -> None:
    ticket = create_ticket("IT", "  Laptop will not start  ")
    assert ticket.category == "IT"
    assert ticket.summary == "Laptop will not start"
    assert ticket.status == "open"
    assert read_tickets(tickets_in_tmp) == [ticket.model_dump()]


def test_tickets_are_appended_one_per_line(tickets_in_tmp: Path) -> None:
    first = create_ticket("hr", "Line one\nline two")
    second = create_ticket("finance", "Claim of ₹500")
    assert read_tickets(tickets_in_tmp) == [first.model_dump(), second.model_dump()]
    assert first.ticket_id != second.ticket_id


def test_parallel_tickets_are_all_written(tickets_in_tmp: Path) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        created = list(pool.map(lambda n: create_ticket("IT", f"Request {n}"), range(40)))
    written = read_tickets(tickets_in_tmp)
    assert {item["ticket_id"] for item in written} == {ticket.ticket_id for ticket in created}
    assert len(written) == 40


@pytest.mark.parametrize("category", ["", "Legal", None])
def test_invalid_category_writes_nothing(tickets_in_tmp: Path, category: str) -> None:
    with pytest.raises(ToolError, match="Finance, HR, IT"):
        create_ticket(category, "Laptop will not start")
    assert not tickets_in_tmp.exists()


@pytest.mark.parametrize("summary", ["", "   ", "ab", "x" * (MAX_TICKET_SUMMARY_LENGTH + 1), None])
def test_invalid_summary_writes_nothing(tickets_in_tmp: Path, summary: str) -> None:
    with pytest.raises(ToolError, match="summary must be text"):
        create_ticket("IT", summary)
    assert not tickets_in_tmp.exists()


def test_write_failure_is_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(tools.TICKETS_FILE_ENV, str(tmp_path))  # a folder, not a file
    with pytest.raises(ToolError, match="could not be saved"):
        create_ticket("IT", "Laptop will not start")


def test_default_ticket_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(tools.TICKETS_FILE_ENV)
    assert tools.tickets_path() == tools.PROJECT_ROOT / "tickets.jsonl"


# ---------- definitions ----------


def test_definitions_match_the_functions() -> None:
    definitions = {item["function"]["name"]: item["function"] for item in tools.TOOL_DEFINITIONS}
    assert set(definitions) == {"get_policy_owner", "create_ticket"}
    for name, definition in definitions.items():
        parameters = inspect.signature(getattr(tools, name)).parameters.values()
        required = [item.name for item in parameters if item.default is inspect.Parameter.empty]
        assert definition["parameters"]["required"] == required
        assert set(definition["parameters"]["properties"]) == set(required)
