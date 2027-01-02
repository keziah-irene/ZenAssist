"""The confirmation step for tickets: what counts as a yes, and the fixed texts around it.

Used by create_ticket() itself and by both flows that offer tickets (app/tool_loop.py and
app/router.py), so they all follow the same rule.
"""

from __future__ import annotations

import re

from app.models import Ticket, TicketArguments, TicketPreview

TICKET_CANCELLED_REPLY = "OK, I have not created the ticket."
DRAFT_DROPPED_NOTE = "(Your earlier ticket was not created, because you did not confirm it.)"

# The whole reply must consist of these phrases, so "yes, but change it to HR" is not a yes.
# It must also contain the word "yes": "ok" or "sure" alone does not create a ticket.
_YES = (
    r"(?:yes|yeah|yep|ok|okay|sure|confirm|confirmed|correct|go ahead|do it"
    r"|(?:create|raise) (?:it|the ticket|this ticket))"
)
_NO = r"(?:no|nope|cancel|cancel it|stop|don t|do not|don t create it|do not create it|never ?mind)"
_POLITE = r"(?:please|thanks|thank you)"
YES_RE = re.compile(rf"(?:{_POLITE} )?{_YES}(?: (?:{_YES}|{_POLITE}))*")
NO_RE = re.compile(rf"{_NO}(?: (?:{_NO}|{_POLITE}))*")


def read_confirmation(message: str) -> bool | None:
    """True for a clear yes, False for a clear no, None for anything else."""
    words = re.findall(r"\w+", message.casefold())
    text = " ".join(words)
    if "yes" in words and YES_RE.fullmatch(text):
        return True
    return False if NO_RE.fullmatch(text) else None


def format_proposal(pending: TicketArguments) -> str:
    """The stored proposal, exactly as it will be created, and how to confirm it."""
    return (
        f"Category: {pending.category}\nSummary: {pending.summary}\n"
        "Reply yes to create it or no to cancel."
    )


def format_created(ticket: Ticket | TicketPreview) -> str:
    """Tell the user that the ticket was saved, or what a dry run would have saved."""
    if isinstance(ticket, TicketPreview):
        return (
            f"Dry run: I would create this {ticket.category} ticket now, but nothing was "
            f"created.\nCategory: {ticket.category}\nSummary: {ticket.summary}"
        )
    return f"Your {ticket.category} ticket has been created. The ticket ID is {ticket.ticket_id}."


def format_failed(error: Exception) -> str:
    """Tell the user that saving failed. The proposal is still waiting."""
    return f"{error} Reply yes to try again or no to cancel."
