"""Tools ZenAssist can offer to the model: policy owner lookup and mock helpdesk tickets.

- get_policy_owner(doc_id): owner team from the policy's front matter, contact from
  config/policy_contacts.json (the policy files have no contact).
- create_ticket(category, summary): appends one JSON line to tickets.jsonl. No real
  helpdesk is called.
- TOOL_DEFINITIONS describes both in the function format used by claude_client.py's API.

Both raise ToolError with a message that is safe to show to the user or the model.
create_ticket() writes straight away: the caller must get the user's confirmation first.

Optional environment variable:
    TICKETS_FILE - path to the ticket file (default tickets.jsonl in the project folder)
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.category_filter import PolicyCategory
from app.models import (
    DOC_ID_PATTERN,
    MAX_TICKET_SUMMARY_LENGTH,
    MIN_TICKET_SUMMARY_LENGTH,
    PolicyOwner,
    Ticket,
)
from app.settings import DEFAULT_POLICY_DIR, PROJECT_ROOT
from loader import load_documents

CONTACTS_PATH = PROJECT_ROOT / "config" / "policy_contacts.json"
DEFAULT_TICKETS_PATH = PROJECT_ROOT / "tickets.jsonl"
TICKETS_FILE_ENV = "TICKETS_FILE"

_write_lock = threading.Lock()  # FastAPI runs requests in several threads


class ToolError(Exception):
    """A tool could not do what was asked. The message is safe to show."""


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_policy_owner",
            "description": (
                "Look up the team that owns a policy document and how to contact it. Use this "
                "when the user asks who owns or is responsible for a policy, or whom to contact "
                "about it. Do not use it for questions about what a policy says: it does not "
                "return the policy's rules."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "doc_id": {
                        "type": "string",
                        "pattern": DOC_ID_PATTERN,
                        "description": (
                            "Policy document ID, e.g. POL-HR-001. Take it from the user's message "
                            "or the retrieved policy text. Never guess an ID; if it is not known, "
                            "ask the user which policy they mean."
                        ),
                    }
                },
                "required": ["doc_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": (
                "Create a helpdesk ticket. Use this when the user asks for a ticket, or needs "
                "help from a support team that the policies cannot give, such as a broken laptop. "
                "Call it only after the user has confirmed the category and summary. Do not use "
                "it for questions the policies can answer, or to find a policy's owner or contact "
                "(use get_policy_owner). Each call creates a new ticket."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": [category.value for category in PolicyCategory],
                        "description": (
                            "Team that should handle the ticket. Finance: expenses, travel and "
                            "purchases. HR: leave, remote work, conduct, onboarding and "
                            "performance reviews. IT: devices, software, passwords, access and "
                            "security incidents."
                        ),
                    },
                    "summary": {
                        "type": "string",
                        "minLength": MIN_TICKET_SUMMARY_LENGTH,
                        "maxLength": MAX_TICKET_SUMMARY_LENGTH,
                        "description": (
                            "Short description of the problem or request. Do not include "
                            "passwords or other secrets."
                        ),
                    },
                },
                "required": ["category", "summary"],
                "additionalProperties": False,
            },
        },
    },
]


# ---------- get_policy_owner ----------


def load_contacts(path: Path = CONTACTS_PATH) -> dict[str, str]:
    """Read the owner team -> contact mapping."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolError("The policy contact list could not be read.") from exc
    contacts = data.get("contacts") if isinstance(data, dict) else None
    if not isinstance(contacts, dict):
        raise ToolError("The policy contact list is not in the expected format.")
    return contacts


def get_policy_owner(
    doc_id: str, policy_dir: Path = DEFAULT_POLICY_DIR, contacts_path: Path = CONTACTS_PATH
) -> PolicyOwner:
    """Return the owner team and contact for a policy. Letter case and outer spaces are ignored."""
    policy_id = doc_id.strip().upper() if isinstance(doc_id, str) else ""
    if not re.fullmatch(DOC_ID_PATTERN, policy_id):
        raise ToolError("doc_id must look like POL-HR-001.")
    try:
        documents = load_documents(policy_dir)
    except OSError as exc:
        raise ToolError("The policy documents could not be read.") from exc
    document = next((item for item in documents if item["doc_id"] == policy_id), None)
    if document is None:
        raise ToolError(f"No policy found with ID {policy_id}.")
    owner = document["owner"].strip()
    contact = load_contacts(contacts_path).get(owner)
    if not isinstance(contact, str) or not contact.strip():
        raise ToolError(f"{policy_id} is owned by {owner}, but no contact is listed for that team.")
    return PolicyOwner(doc_id=policy_id, title=document["title"], owner=owner, contact=contact)


# ---------- create_ticket ----------


def tickets_path() -> Path:
    """TICKETS_FILE if set (relative paths are from the project folder), else the default."""
    raw = os.getenv(TICKETS_FILE_ENV, "").strip()
    return PROJECT_ROOT / raw if raw else DEFAULT_TICKETS_PATH


def parse_category(category: str) -> PolicyCategory:
    """Match a category name in any letter case, e.g. 'hr' -> HR."""
    wanted = category.strip().lower() if isinstance(category, str) else ""
    for option in PolicyCategory:
        if option.value.lower() == wanted:
            return option
    raise ToolError(f"category must be one of: {', '.join(PolicyCategory)}.")


def create_ticket(category: str, summary: str) -> Ticket:
    """Create a mock helpdesk ticket and append it to the ticket file."""
    ticket_category = parse_category(category)
    try:
        ticket = Ticket(
            ticket_id=f"TKT-{uuid.uuid4().hex[:8].upper()}",
            created_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            category=ticket_category.value,
            summary=summary,
        )
    except ValueError as exc:  # includes pydantic's ValidationError
        raise ToolError(
            f"summary must be text of {MIN_TICKET_SUMMARY_LENGTH} to "
            f"{MAX_TICKET_SUMMARY_LENGTH} characters."
        ) from exc
    _append_ticket(ticket, tickets_path())
    return ticket


def _append_ticket(ticket: Ticket, path: Path) -> None:
    """Append one JSON line. A failure is raised, so an unsaved ticket is never reported."""
    line = json.dumps(ticket.model_dump(), ensure_ascii=False) + "\n"
    try:
        with _write_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as file:
                file.write(line)
    except (OSError, UnicodeError) as exc:
        raise ToolError("The ticket could not be saved. Please try again.") from exc
