"""Routing workflow: classify a message, then code runs the one path for its intent.

    policy_qa     -> RAG pipeline (app/rag_answer.py)
    owner_lookup  -> find the policy, then get_policy_owner
    ticket        -> draft -> user confirms -> create_ticket
    out_of_scope  -> fixed polite refusal
    clarify       -> fixed clarifying question, also used if the classifier is unsure

Claude never chooses or calls a tool here. Every tool runs through run_allowed_tool(), which
refuses any tool that ALLOWED_TOOLS does not list for the classified intent.

A ticket is created only when the caller passes the draft from the previous result as
`pending_ticket` and the user's reply is a clear yes. That reply is checked in code
(app/ticket_confirmation.py), before classification. Any reply other than yes or no drops the
draft and is routed as a new message.

The router keeps no state: always replace the caller's draft with result.pending_ticket.
Every decision is written to the decision log (app/decision_log.py). The other logs hold the
path taken, never messages or replies.

Try it (makes model calls, and a confirmed ticket is written to tickets.jsonl):
    .venv312\\Scripts\\python -m app.router
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.decision_log import TurnLog, new_conversation_id
from app.ingestion import IngestionError
from app.intent_classifier import Intent, classify_intent
from app.json_request import check_message, request_json
from app.models import (
    MAX_TICKET_SUMMARY_LENGTH,
    MIN_TICKET_SUMMARY_LENGTH,
    Answer,
    PolicyOwner,
    Ticket,
    TicketArguments,
    TicketPreview,
)
from app.rag import PromptTemplateError, escape_delimiters
from app.rag_answer import answer_with_rag
from app.reranking import RerankingError
from app.retrieval import InvalidQueryError
from app.settings import DEFAULT_POLICY_DIR, PROJECT_ROOT
from app.structured_output import StructuredOutputError, build_user_message
from app.ticket_confirmation import (
    DRAFT_DROPPED_NOTE,
    TICKET_CANCELLED_REPLY,
    format_created,
    format_failed,
    format_proposal,
    read_confirmation,
)
from app.ticket_request_limit import refuse_bulk_tickets
from app.tools import (
    DEFAULT_USER_ID,
    DRY_RUN_NOTICE,
    ToolError,
    create_ticket,
    get_policy_owner,
    is_dry_run,
)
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


# ---------- Tool allow-list ----------

ToolRunner = Callable[..., Any]  # run_allowed_tool() for one intent: (tool name, **arguments)

TOOLS: dict[str, Callable[..., Any]] = {
    "get_policy_owner": get_policy_owner,
    "create_ticket": create_ticket,
}
# The only tools each intent may run. Read-only; an intent that is not listed may run none.
ALLOWED_TOOLS: Mapping[Intent, frozenset[str]] = MappingProxyType(
    {
        Intent.POLICY_QA: frozenset(),  # RAG only
        Intent.OWNER_LOOKUP: frozenset({"get_policy_owner"}),
        Intent.TICKET: frozenset({"create_ticket"}),
        Intent.OUT_OF_SCOPE: frozenset(),
        Intent.CLARIFY: frozenset(),
    }
)


class ToolNotAllowedError(ToolError):
    """The intent may not use this tool. The tool was not run."""


def run_allowed_tool(intent: Intent, name: str, **arguments: Any) -> Any:
    """Run a tool if the intent may use it, else raise ToolNotAllowedError."""
    if name not in ALLOWED_TOOLS.get(intent, frozenset()):
        logger.error("Tool blocked. intent=%s tool=%s", intent, name)
        raise ToolNotAllowedError("This action is not allowed for this type of request.")
    return TOOLS[name](**arguments)


def logged_runner(intent: Intent, log: TurnLog) -> ToolRunner:
    """run_allowed_tool() for one intent, with every request and result added to the log."""

    def run(name: str, **arguments: Any) -> Any:
        try:
            result = run_allowed_tool(intent, name, **arguments)
        except Exception as exc:
            error = str(exc) if isinstance(exc, ToolError) else type(exc).__name__
            log.add_tool(name, arguments, {"error": error})
            raise
        log.add_tool(name, arguments, result)
        return result

    return run


# ---------- One function per path ----------
# Each gets run_tool, which is tied to the classified intent: paths never call a tool directly.


def answer_policy_question(message: str, request_id: str, run_tool: ToolRunner) -> RouteResult:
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


def describe_owner(doc_id: str, run_tool: ToolRunner) -> str:
    """One sentence with the policy's owner and contact, or why they could not be found."""
    try:
        policy: PolicyOwner = run_tool("get_policy_owner", doc_id=doc_id)
    except ToolError as exc:
        return str(exc)
    return (
        f"The {policy.title} ({policy.doc_id}) is owned by {policy.owner}. "
        f"You can contact them at {policy.contact}."
    )


def look_up_owner(message: str, request_id: str, run_tool: ToolRunner) -> RouteResult:
    """owner_lookup: find which policy is meant, then call get_policy_owner."""
    try:
        titles = load_policy_titles()
    except ToolError as exc:
        return RouteResult(intent=Intent.OWNER_LOOKUP, reply=str(exc))
    doc_ids = find_policy_ids(message, titles, request_id)
    if doc_ids:
        reply = "\n".join(describe_owner(doc_id, run_tool) for doc_id in doc_ids)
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


def draft_ticket(message: str, request_id: str, run_tool: ToolRunner) -> RouteResult:
    """ticket, step 1: prepare the ticket and ask for confirmation. Creates nothing."""
    user_message = f"<question>\n{escape_delimiters(message)}\n</question>"
    draft = request_json(TicketDraft, TICKET_DRAFT_PROMPT, user_message, request_id)
    if draft is None or draft.summary is None:
        return RouteResult(intent=Intent.TICKET, reply=TICKET_DETAILS_REPLY)
    pending = TicketArguments(category=draft.category, summary=draft.summary)
    reply = f"{ticket_intro(message, pending.category)}\n{format_proposal(pending)}"
    return RouteResult(intent=Intent.TICKET, reply=reply, pending_ticket=pending)


def create_confirmed_ticket(
    pending: TicketArguments, message: str, user_id: str, run_tool: ToolRunner
) -> RouteResult:
    """ticket, step 2: save the confirmed draft. If saving fails, the draft stays pending."""
    try:
        ticket: Ticket | TicketPreview = run_tool(
            "create_ticket", pending=pending, reply=message, user_id=user_id
        )
    except ToolError as exc:
        return RouteResult(
            intent=Intent.TICKET, reply=format_failed(exc), pending_ticket=pending
        )
    saved = None if isinstance(ticket, TicketPreview) else ticket  # a dry run saves nothing
    return RouteResult(intent=Intent.TICKET, reply=format_created(ticket), ticket=saved)


def refuse(message: str, request_id: str, run_tool: ToolRunner) -> RouteResult:
    """out_of_scope: a fixed reply, without a model call."""
    return RouteResult(intent=Intent.OUT_OF_SCOPE, reply=REFUSAL_REPLY)


def ask_to_clarify(message: str, request_id: str, run_tool: ToolRunner) -> RouteResult:
    """clarify: a fixed question, without a model call."""
    return RouteResult(intent=Intent.CLARIFY, reply=CLARIFY_REPLY)


ROUTES: dict[Intent, Callable[[str, str, ToolRunner], RouteResult]] = {
    Intent.POLICY_QA: answer_policy_question,
    Intent.OWNER_LOOKUP: look_up_owner,
    Intent.TICKET: draft_ticket,
    Intent.OUT_OF_SCOPE: refuse,
    Intent.CLARIFY: ask_to_clarify,
}


# ---------- Router ----------


def route_message(
    message: str,
    pending_ticket: TicketArguments | None = None,
    user_id: str = DEFAULT_USER_ID,
    conversation_id: str | None = None,
) -> RouteResult:
    """Reply to one message by the path for its intent, and log the decisions made.

    Pass the same conversation_id for every message of a conversation, so it can be replayed.

    Raises InvalidQueryError for a blank or too long message, StructuredOutputError if a model
    call fails, PromptTemplateError if a prompt cannot be read, and IngestionError or
    RerankingError if the policies cannot be searched.
    """
    cleaned = check_message(message)
    with TurnLog(conversation_id or new_conversation_id(), cleaned) as log:
        result = choose_route(cleaned, pending_ticket, user_id, log)
        log.reply = result.reply
    return result


def choose_route(
    cleaned: str, pending_ticket: TicketArguments | None, user_id: str, log: TurnLog
) -> RouteResult:
    """Decide the intent, by the confirmation rule or the classifier, and run its path."""
    request_id = uuid.uuid4().hex[:8]
    if pending_ticket is not None:
        confirmed = read_confirmation(cleaned)
        if confirmed is not None:
            # Only the ticket path makes a draft, so its confirmation has the same intent.
            log.intent = Intent.TICKET
            logger.info("Ticket reply. request_id=%s confirmed=%s", request_id, confirmed)
            if confirmed:
                run_tool = logged_runner(Intent.TICKET, log)
                return create_confirmed_ticket(pending_ticket, cleaned, user_id, run_tool)
            return RouteResult(intent=Intent.TICKET, reply=TICKET_CANCELLED_REPLY)

    refusal = refuse_bulk_tickets(cleaned)
    if refusal is not None:
        log.intent = Intent.TICKET
        logger.info("Too many tickets requested. request_id=%s", request_id)
        if pending_ticket is not None:
            refusal = f"{DRAFT_DROPPED_NOTE}\n{refusal}"
        return RouteResult(intent=Intent.TICKET, reply=refusal)

    classified = classify_intent(cleaned)
    # Ask instead of acting on a guess.
    intent = Intent.CLARIFY if classified.confidence == "low" else classified.intent
    log.intent = intent
    logger.info("Message routed. request_id=%s path=%s", request_id, intent)
    result = ROUTES[intent](cleaned, request_id, logged_runner(intent, log))
    if pending_ticket is not None:
        return result.model_copy(update={"reply": f"{DRAFT_DROPPED_NOTE}\n{result.reply}"})
    return result


def main() -> None:
    """Chat in the terminal. An empty line ends the conversation."""
    pending: TicketArguments | None = None
    conversation_id = new_conversation_id()
    if is_dry_run():
        print(DRY_RUN_NOTICE)
    while text := input("You: ").strip():
        try:
            result = route_message(text, pending, conversation_id=conversation_id)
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
