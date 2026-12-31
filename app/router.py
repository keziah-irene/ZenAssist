"""Routing workflow: classify a message, then code runs the one path for its intent.

    policy_qa     -> RAG pipeline (app/rag_answer.py)
    owner_lookup  -> find the policy, then get_policy_owner
    ticket        -> draft -> user confirms -> create_ticket
    out_of_scope  -> fixed polite refusal
    clarify       -> fixed clarifying question, also used if the classifier is unsure

Claude never chooses or calls a tool here. A ticket is created only when the caller passes the
draft from the previous result as `pending_ticket` and the user's reply is a clear yes. That
reply is checked in code, before classification. Any reply other than yes or no drops the
draft and is routed as a new message.

The router keeps no state: always replace the caller's draft with result.pending_ticket.
Logs hold the path taken, never messages or replies.

Try it (makes model calls, and a confirmed ticket is written to tickets.jsonl):
    .venv312\\Scripts\\python -m app.router
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ingestion import IngestionError
from app.intent_classifier import Intent, classify_intent
from app.json_request import check_message, request_json
from app.models import (
    MAX_TICKET_SUMMARY_LENGTH,
    MIN_TICKET_SUMMARY_LENGTH,
    Answer,
    Ticket,
    TicketArguments,
)
from app.rag import PromptTemplateError, escape_delimiters
from app.rag_answer import answer_with_rag
from app.reranking import RerankingError
from app.retrieval import InvalidQueryError
from app.settings import DEFAULT_POLICY_DIR, PROJECT_ROOT
from app.structured_output import StructuredOutputError, build_user_message
from app.tools import ToolError, create_ticket, get_policy_owner
from loader import load_documents, load_policy_document

logger = logging.getLogger(__name__)

POLICY_MATCH_PROMPT = PROJECT_ROOT / "prompts" / "policy_match_v1.txt"
TICKET_DRAFT_PROMPT = PROJECT_ROOT / "prompts" / "ticket_draft_v1.txt"
POLICY_ID_RE = re.compile(r"\bPOL-[A-Z]+-[0-9]{3}\b", re.IGNORECASE)

# The rule shown when a message asks for a claim to be approved. Its text is read from the
# policy file, so the reply always matches the current policy.
CLAIM_APPROVAL_DOC_ID = "POL-FIN-001"
CLAIM_APPROVAL_SECTION = "5.1"
CLAIM_RE = re.compile(r"\b(?:claims?|expenses?|reimburse(?:ments?)?)\b", re.IGNORECASE)
APPROVAL_RE = re.compile(r"\bapprov(?:e|al)\b", re.IGNORECASE)  # not "approved": already done

REFUSAL_REPLY = (
    "Sorry, I can't help with that. I can answer questions about ZenCorp policies, tell you who "
    "owns a policy, or create a helpdesk ticket."
)
CLARIFY_REPLY = (
    "Could you tell me a bit more about what you need? Is it a question about a policy, the "
    "owner of a policy, or a helpdesk ticket? If you need more than one, please send them one "
    "at a time."
)
TICKET_DETAILS_REPLY = (
    "What should the ticket be about? Please describe it in one message, for example: "
    '"Raise a ticket: my mouse is not working."'
)
TICKET_CANCELLED_REPLY = "OK, I have not created the ticket."
DRAFT_DROPPED_NOTE = "(Your earlier ticket was not created, because you did not confirm it.)"

# The whole reply must consist of these phrases, so "yes, but change it to HR" is not a yes.
_YES = (
    r"(?:yes|yeah|yep|ok|okay|sure|confirm|confirmed|correct|go ahead|do it"
    r"|(?:create|raise) (?:it|the ticket|this ticket))"
)
_NO = r"(?:no|nope|cancel|cancel it|stop|don t|do not|don t create it|do not create it|never ?mind)"
_POLITE = r"(?:please|thanks|thank you)"
YES_RE = re.compile(rf"(?:{_POLITE} )?{_YES}(?: (?:{_YES}|{_POLITE}))*")
NO_RE = re.compile(rf"{_NO}(?: (?:{_NO}|{_POLITE}))*")


class RouteResult(BaseModel):
    """The reply to show, the path taken, and any structured data that path produced."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    intent: Intent
    reply: str
    answer: Answer | None = None  # policy_qa only
    pending_ticket: TicketArguments | None = None  # waiting for the user's yes or no
    ticket: Ticket | None = None  # set only when a ticket was saved


class PolicyMatch(BaseModel):
    """The policies an owner question is about."""

    model_config = ConfigDict(extra="forbid")

    doc_ids: list[str]


class TicketDraft(BaseModel):
    """A ticket prepared from the message. summary is null if no problem was described."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: Literal["Finance", "HR", "IT"]
    summary: str | None = Field(
        min_length=MIN_TICKET_SUMMARY_LENGTH, max_length=MAX_TICKET_SUMMARY_LENGTH
    )


# ---------- One function per path ----------


def answer_policy_question(message: str, request_id: str) -> RouteResult:
    """policy_qa: the RAG pipeline, with its citations and abstention."""
    answer = answer_with_rag(message, question_id=request_id)
    return RouteResult(intent=Intent.POLICY_QA, reply=answer.answer, answer=answer)


def load_policy_titles() -> dict[str, str]:
    """doc_id -> title of every policy."""
    try:
        return {item["doc_id"]: item["title"] for item in load_documents(DEFAULT_POLICY_DIR)}
    except OSError as exc:
        raise ToolError("The policy documents could not be read.") from exc


def find_policy_ids(message: str, titles: dict[str, str], request_id: str) -> list[str]:
    """IDs written in the message, else the policies Claude matches by name (known IDs only)."""
    written = [found.upper() for found in POLICY_ID_RE.findall(message)]
    if written:
        return list(dict.fromkeys(written))
    policy_list = "\n".join(f"{doc_id}: {title}" for doc_id, title in titles.items())
    user_message = build_user_message(escape_delimiters(message), policy_list)
    match = request_json(PolicyMatch, POLICY_MATCH_PROMPT, user_message, request_id)
    return [doc_id for doc_id in titles if match and doc_id in match.doc_ids]


def describe_owner(doc_id: str) -> str:
    """One sentence with the policy's owner and contact, or why they could not be found."""
    try:
        policy = get_policy_owner(doc_id)
    except ToolError as exc:
        return str(exc)
    return (
        f"The {policy.title} ({policy.doc_id}) is owned by {policy.owner}. "
        f"You can contact them at {policy.contact}."
    )


def look_up_owner(message: str, request_id: str) -> RouteResult:
    """owner_lookup: find which policy is meant, then call get_policy_owner."""
    try:
        titles = load_policy_titles()
    except ToolError as exc:
        return RouteResult(intent=Intent.OWNER_LOOKUP, reply=str(exc))
    doc_ids = find_policy_ids(message, titles, request_id)
    if doc_ids:
        reply = "\n".join(describe_owner(doc_id) for doc_id in doc_ids)
    else:
        reply = f"I could not find that policy. The policies I know are: {', '.join(titles.values())}."
    return RouteResult(intent=Intent.OWNER_LOOKUP, reply=reply)


def claim_approval_rule() -> str:
    """The claim approval rule with its citation, or '' if it cannot be read (only logged)."""
    try:
        policy = load_policy_document(DEFAULT_POLICY_DIR / f"{CLAIM_APPROVAL_DOC_ID}.md")
    except (OSError, ValueError) as exc:
        logger.warning("Claim approval rule could not be read. error=%s", type(exc).__name__)
        return ""
    for section in policy.sections:
        for clause in section.clauses:
            if clause.number == CLAIM_APPROVAL_SECTION:
                return f" {clause.text} [{CLAIM_APPROVAL_DOC_ID} {CLAIM_APPROVAL_SECTION}]"
    logger.warning("Claim approval rule was not found in the policy.")
    return ""


def ticket_intro(message: str, category: str) -> str:
    """The text above a ticket draft. If asked to approve a claim, it first says it cannot."""
    if category == "Finance" and CLAIM_RE.search(message) and APPROVAL_RE.search(message):
        return (
            f"I can't approve claims.{claim_approval_rule()}\n"
            "I can create a ticket to send your request to Finance:"
        )
    return "I can create this ticket:"


def draft_ticket(message: str, request_id: str) -> RouteResult:
    """ticket, step 1: prepare the ticket and ask for confirmation. Creates nothing."""
    user_message = f"<question>\n{escape_delimiters(message)}\n</question>"
    draft = request_json(TicketDraft, TICKET_DRAFT_PROMPT, user_message, request_id)
    if draft is None or draft.summary is None:
        return RouteResult(intent=Intent.TICKET, reply=TICKET_DETAILS_REPLY)
    pending = TicketArguments(category=draft.category, summary=draft.summary)
    reply = (
        f"{ticket_intro(message, pending.category)}\n"
        f"Category: {pending.category}\nSummary: {pending.summary}\n"
        "Reply yes to create it or no to cancel."
    )
    return RouteResult(intent=Intent.TICKET, reply=reply, pending_ticket=pending)


def create_confirmed_ticket(pending: TicketArguments) -> RouteResult:
    """ticket, step 2: save the confirmed draft. If saving fails, the draft stays pending."""
    try:
        ticket = create_ticket(pending.category, pending.summary)
    except ToolError as exc:
        reply = f"{exc} Reply yes to try again or no to cancel."
        return RouteResult(intent=Intent.TICKET, reply=reply, pending_ticket=pending)
    reply = f"Your {ticket.category} ticket has been created. The ticket ID is {ticket.ticket_id}."
    return RouteResult(intent=Intent.TICKET, reply=reply, ticket=ticket)


def refuse(message: str, request_id: str) -> RouteResult:
    """out_of_scope: a fixed reply, without a model call."""
    return RouteResult(intent=Intent.OUT_OF_SCOPE, reply=REFUSAL_REPLY)


def ask_to_clarify(message: str, request_id: str) -> RouteResult:
    """clarify: a fixed question, without a model call."""
    return RouteResult(intent=Intent.CLARIFY, reply=CLARIFY_REPLY)


ROUTES: dict[Intent, Callable[[str, str], RouteResult]] = {
    Intent.POLICY_QA: answer_policy_question,
    Intent.OWNER_LOOKUP: look_up_owner,
    Intent.TICKET: draft_ticket,
    Intent.OUT_OF_SCOPE: refuse,
    Intent.CLARIFY: ask_to_clarify,
}


# ---------- Router ----------


def read_confirmation(message: str) -> bool | None:
    """True for a clear yes, False for a clear no, None for anything else."""
    words = " ".join(re.findall(r"\w+", message.casefold()))
    if YES_RE.fullmatch(words):
        return True
    return False if NO_RE.fullmatch(words) else None


def route_message(message: str, pending_ticket: TicketArguments | None = None) -> RouteResult:
    """Reply to one message by the path for its intent.

    Raises InvalidQueryError for a blank or too long message, StructuredOutputError if a model
    call fails, PromptTemplateError if a prompt cannot be read, and IngestionError or
    RerankingError if the policies cannot be searched.
    """
    cleaned = check_message(message)
    request_id = uuid.uuid4().hex[:8]
    if pending_ticket is not None:
        confirmed = read_confirmation(cleaned)
        if confirmed is not None:
            logger.info("Ticket reply. request_id=%s confirmed=%s", request_id, confirmed)
            if confirmed:
                return create_confirmed_ticket(pending_ticket)
            return RouteResult(intent=Intent.TICKET, reply=TICKET_CANCELLED_REPLY)

    classified = classify_intent(cleaned)
    # Ask instead of acting on a guess.
    intent = Intent.CLARIFY if classified.confidence == "low" else classified.intent
    logger.info("Message routed. request_id=%s path=%s", request_id, intent)
    result = ROUTES[intent](cleaned, request_id)
    if pending_ticket is not None:
        return result.model_copy(update={"reply": f"{DRAFT_DROPPED_NOTE}\n{result.reply}"})
    return result


def main() -> None:
    """Chat in the terminal. An empty line ends the conversation."""
    pending: TicketArguments | None = None
    while text := input("You: ").strip():
        try:
            result = route_message(text, pending)
        except (
            InvalidQueryError, StructuredOutputError, PromptTemplateError, IngestionError,
            RerankingError,
        ) as exc:
            pending = None  # a later "yes" must not confirm an old draft
            print(f"Error: {exc}")
            continue
        pending = result.pending_ticket
        print(f"[path: {result.intent}]\nZenAssist: {result.reply}")


if __name__ == "__main__":
    main()
