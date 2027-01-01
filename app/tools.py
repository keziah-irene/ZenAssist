"""Tools ZenAssist can offer to the model: policy owner lookup and mock helpdesk tickets.

- get_policy_owner(doc_id): owner team from the policy's front matter, contact from
  config/policy_contacts.json (the policy files have no contact).
- propose_ticket(category, summary): step 1 of a ticket. Writes nothing; the caller stores the
  proposal and asks the user to confirm it.
- create_ticket(pending, reply, user_id): step 2. Appends one JSON line to tickets.jsonl, but only for a
  stored proposal and a reply that is a clear yes, and at most MAX_TICKETS_PER_HOUR per user.
  No real helpdesk is called.
- TOOL_DEFINITIONS describes the first two in the function format used by claude_client.py's
  API. create_ticket is not offered to the model: only code can write.

They raise ToolError with a message that is safe to show to the user or the model.

Optional environment variables:
    TICKETS_FILE - path to the ticket file (default tickets.jsonl in the project folder)
    DRY_RUN      - "true" makes create_ticket() do every check but return a TicketPreview
                   instead of writing (default false)
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.category_filter import PolicyCategory
from app.models import (
    DOC_ID_PATTERN,
    MAX_TICKET_SUMMARY_LENGTH,
    MIN_TICKET_SUMMARY_LENGTH,
    PolicyOwner,
    Ticket,
    TicketArguments,
    TicketPreview,
    TicketProposal,
)
from app.settings import DEFAULT_POLICY_DIR, PROJECT_ROOT
from app.ticket_confirmation import read_confirmation
from loader import load_documents

CONTACTS_PATH = PROJECT_ROOT / "config" / "policy_contacts.json"
DEFAULT_TICKETS_PATH = PROJECT_ROOT / "tickets.jsonl"
TICKETS_FILE_ENV = "TICKETS_FILE"
DRY_RUN_ENV = "DRY_RUN"
DRY_RUN_OFF = {"", "false", "0", "no", "off"}
DRY_RUN_NOTICE = "[Dry run: no tickets will be created.]"

MAX_TICKETS_PER_HOUR = 3  # for each user
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"  # sorts by time as text
DEFAULT_USER_ID = "local-user"  # used until the app knows who the user is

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
            "name": "propose_ticket",
            "description": (
                "Propose a helpdesk ticket. Use this when the user asks for a ticket, or needs "
                "help from a support team that the policies cannot give, such as a broken laptop. "
                "It creates nothing: the app shows the proposal to the user and creates the "
                "ticket only if they reply yes. Do not use it for questions the policies can "
                "answer, or to find a policy's owner or contact (use get_policy_owner)."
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


# ---------- Tickets: propose, then create ----------


def tickets_path() -> Path:
    """TICKETS_FILE if set (relative paths are from the project folder), else the default."""
    raw = os.getenv(TICKETS_FILE_ENV, "").strip()
    return PROJECT_ROOT / raw if raw else DEFAULT_TICKETS_PATH


def is_dry_run() -> bool:
    """True if DRY_RUN is set. An unknown value counts as on, so a typo never causes a write."""
    return os.getenv(DRY_RUN_ENV, "").strip().lower() not in DRY_RUN_OFF


def propose_ticket(category: str, summary: str) -> TicketProposal:
    """Step 1: check the details of a ticket. Writes nothing."""
    try:
        return TicketProposal.model_validate({"category": category, "summary": summary})
    except ValueError as exc:  # includes pydantic's ValidationError
        raise ToolError(
            f"category must be one of: {', '.join(PolicyCategory)}, and summary must be text of "
            f"{MIN_TICKET_SUMMARY_LENGTH} to {MAX_TICKET_SUMMARY_LENGTH} characters."
        ) from exc


def create_ticket(
    pending: TicketArguments | None, reply: str, user_id: str
) -> Ticket | TicketPreview:
    """Step 2: save the stored proposal as a mock ticket, if the user's reply is a clear yes.

    In a dry run the same checks are made, but a preview is returned and nothing is written.

    Raises ToolError, without writing, if there is no proposal, the reply is not a yes, or the
    user has reached the hourly limit. user_id must come from the app, never from the model.
    """
    if pending is None:
        raise ToolError("There is no ticket waiting for confirmation.")
    if read_confirmation(reply) is not True:
        raise ToolError("The ticket was not created, because it was not confirmed.")
    ticket = Ticket(
        ticket_id=f"TKT-{uuid.uuid4().hex[:8].upper()}",
        created_at=datetime.now(UTC).strftime(TIME_FORMAT),
        category=pending.category,
        summary=pending.summary,
    )
    dry_run = is_dry_run()
    _save_ticket(ticket, user_id, tickets_path(), dry_run)
    if dry_run:
        return TicketPreview(category=ticket.category, summary=ticket.summary)
    return ticket


def _count_recent_tickets(user_id: str, path: Path) -> int:
    """How many tickets the user created in the last hour."""
    if not path.exists():
        return 0
    since = (datetime.now(UTC) - timedelta(hours=1)).strftime(TIME_FORMAT)
    saved = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return sum(
        item.get("user_id") == user_id and item.get("created_at", "") >= since for item in saved
    )


def _save_ticket(ticket: Ticket, user_id: str, path: Path, dry_run: bool) -> None:
    """Check the user's hourly limit, then append one JSON line (unless this is a dry run).

    Both happen under one lock, so simultaneous requests cannot pass the limit together. Any
    failure is raised: an unsaved ticket is never reported, and the limit is never skipped.
    """
    line = json.dumps({**ticket.model_dump(), "user_id": user_id}, ensure_ascii=False) + "\n"
    try:
        with _write_lock:
            if _count_recent_tickets(user_id, path) >= MAX_TICKETS_PER_HOUR:
                raise ToolError(
                    f"You have reached the limit of {MAX_TICKETS_PER_HOUR} tickets per hour, so "
                    "this ticket was not created. Please try again later."
                )
            if dry_run:
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as file:
                file.write(line)
    except (OSError, ValueError, AttributeError) as exc:  # the last two: unreadable tickets
        raise ToolError("The ticket could not be saved. Please try again.") from exc
