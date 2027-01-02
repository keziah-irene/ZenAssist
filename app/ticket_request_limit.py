"""Refuse a message that asks for more tickets than one user may create in an hour.

Both flows call refuse_bulk_tickets() before any model call, so "Create 50 tickets" always gets
the same reply. Only a clear request is matched: questions about tickets, ticket numbers and
other numbers in a ticket's description are not. A wording that is missed still meets the
limits in app/tool_loop.py and create_ticket().
"""

from __future__ import annotations

import re

from app.tools import MAX_TICKETS_PER_HOUR

BULK_TICKETS_REPLY = (
    f"Limit reached: you can create at most {MAX_TICKETS_PER_HOUR} tickets per hour, so I have "
    "not created any. Please describe one problem at a time."
)

NUMBER_WORDS = {
    word: value
    for value, word in enumerate(
        ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"],
        1,
    )
} | {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "dozen": 12, "hundred": 100, "thousand": 1000,
}
_WORD = rf"(?:{'|'.join(sorted(NUMBER_WORDS, key=len, reverse=True))})"
_POLITE = (
    r"(?:please|kindly|hi|hello|hey|ok|okay|yes|now|just|then|and|also|go ahead and"
    r"|(?:can|could|would|will) you|i (?:want|need)(?: you)? to|i(?:'d| would) like(?: you)? to)"
)
_KIND = (
    r"(?:it|hr|finance|help ?desk|support|new|more|test|dummy|sample|fake|separate"
    r"|different|similar|identical|duplicate|such|urgent)"
)
# A sentence that starts with a request, e.g. "Please create me 50 new IT tickets".
BULK_RE = re.compile(
    rf"(?:^|[.!?;,\n])\s*(?:{_POLITE}[\s,]+)*"
    r"(?:create|raise|open|make|submit|file|log|generate|add)\s+"
    r"(?:(?:me|us|up to|at least|about|around|another|a|the|these)\s+)*"
    rf"(?P<count>[0-9][0-9,]*|{_WORD}(?:[\s-]+{_WORD})*)\+?\s+(?:{_KIND}\s+)*tickets\b",
    re.IGNORECASE,
)


def requested_ticket_count(message: str) -> int:
    """The largest number of tickets the message asks for, or 0 if it does not give one."""
    return max((_read_number(match["count"]) for match in BULK_RE.finditer(message)), default=0)


def _read_number(text: str) -> int:
    """Read 50, "1,000" or "fifty-five" as a number. "two hundred" gives 102: enough for a limit."""
    if text[0].isdigit():
        return int(text.replace(",", ""))
    return sum(NUMBER_WORDS[word] for word in re.split(r"[\s-]+", text.lower()))


def refuse_bulk_tickets(message: str) -> str | None:
    """The refusal if the message asks for too many tickets, else None."""
    return BULK_TICKETS_REPLY if requested_ticket_count(message) > MAX_TICKETS_PER_HOUR else None
