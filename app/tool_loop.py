"""Claude tool-use loop: Claude decides whether to call a tool, and the app runs it.

    user message + tool definitions -> Claude
        -> tool request -> check the arguments -> run the tool -> tool result -> Claude
           (repeated if needed)
        -> final answer

Policy text relevant to the message is sent with it, so Claude can answer policy questions
and find policy IDs. The tools are in app/tools.py, the rules in prompts/tool_assistant_v2.txt.

Arguments are validated with the Pydantic models in TOOL_ARGUMENTS. Every request in a reply
is checked before any of them runs; a rejected one is reported to Claude and never runs.

Any tool failure is returned to Claude as {"error": ...}, so it can explain the problem. Before
an answer is returned, code checks that its ticket IDs and email addresses really came from
the conversation. Claude gets one chance to correct them, then a fixed reply is used.

To continue a conversation, pass the earlier messages as `history`. app/conversation.py does
this, and keeps that history short.

Tickets take two steps. Claude can only propose one: the proposal is returned as
result.pending_ticket, and code shows it to the user exactly as stored. The caller passes it
back with the next message. Code creates the ticket if that message is a clear yes, without
asking Claude. Any other message drops the proposal, so a later yes cannot confirm it.

Logs hold tool names and outcomes, never messages, arguments or results.

To chat in the terminal, run app/conversation.py.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from app.cost_logger import log_model_call
from app.json_request import check_message
from app.models import PolicyOwnerArguments, TicketArguments
from app.rag import PromptTemplateError, assemble_context, escape_delimiters
from app.rag_answer import is_relevant
from app.retrieval import InvalidQueryError
from app.retriever_switch import retrieve_configured
from app.settings import PROJECT_ROOT
from app.structured_output import (
    EmptyResponseError,
    StructuredOutputError,
    build_user_message,
    check_response,
    describe_validation_error,
)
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
    TOOL_DEFINITIONS,
    ToolError,
    create_ticket,
    get_policy_owner,
    propose_ticket,
)
from claude_client import ClaudeClientError, ModelResponse, ToolCall, send_messages

logger = logging.getLogger(__name__)

PROMPT_PATH = PROJECT_ROOT / "prompts" / "tool_assistant_v2.txt"
MAX_TOKENS = 1000  # includes Claude's thinking; a cut-off reply is an error
MAX_TOOL_CALLS = 5  # per user message, including rejected and failed calls
TOOL_LIMIT_ERROR = "This tool was not run: the limit of tool calls for one message was reached."
UNEXPECTED_ERROR = "The tool failed unexpectedly, so its result is not known."
# Details that only a tool, the policy text or the user can supply: ticket IDs and emails.
CHECKED_DETAIL_RE = re.compile(r"\bTKT-\w+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
CORRECTION = (
    "Your last reply was not shown to the user: it contained a ticket ID or email address that "
    "no tool returned. Reply again using only details from tool results, the policy text or the "
    "user. If a tool failed or was not called, say so."
)
UNRELIABLE_ANSWER = "Sorry, I could not give a reliable answer to this. Please try again."
NO_CONTEXT = "(No relevant policy text was found for this message.)"

PROPOSE_TICKET = "propose_ticket"  # the tool Claude has
CREATE_TICKET = "create_ticket"  # run by code only, after a yes
SECOND_PROPOSAL_ERROR = (
    "Only one ticket can wait for confirmation. This one was not stored: propose it again after "
    "the user has answered the first."
)

# What Claude can call. Nothing here may write.
TOOL_FUNCTIONS: dict[str, Callable[..., BaseModel]] = {
    "get_policy_owner": get_policy_owner,
    PROPOSE_TICKET: propose_ticket,
}
TOOL_ARGUMENTS: dict[str, type[BaseModel]] = {
    "get_policy_owner": PolicyOwnerArguments,
    PROPOSE_TICKET: TicketArguments,
}

Message = dict[str, Any]


@dataclass(frozen=True)
class ToolRun:
    """One tool request and the result Claude was given ('error' if rejected or failed)."""

    name: str
    result: dict[str, Any]
    arguments: Any = None  # for the decision log; the raw text if they were invalid

    @property
    def failed(self) -> bool:
        return "error" in self.result


@dataclass(frozen=True)
class ToolLoopResult:
    """Claude's final answer, the tools run for it, and the conversation so far."""

    answer: str
    tool_runs: tuple[ToolRun, ...]
    messages: list[Message]  # without the system prompt; pass as `history` to continue
    pending_ticket: TicketArguments | None = None  # pass with the next message


class ToolLoopError(Exception):
    """The loop could not finish. tool_runs lists the earlier requests."""

    def __init__(self, message: str, tool_runs: Sequence[ToolRun] = ()) -> None:
        super().__init__(message)
        self.tool_runs = tuple(tool_runs)


# ---------- Tools ----------


def validate_arguments(call: ToolCall) -> BaseModel:
    """Check a request with its tool's Pydantic model. Raises ToolError; runs nothing.

    Unknown arguments are rejected too: the functions have parameters the model must not
    set, such as policy_dir.
    """
    model = TOOL_ARGUMENTS.get(call.name)
    if model is None:
        raise ToolError("There is no tool with that name.")
    try:
        arguments = json.loads(call.arguments or "{}")
    except json.JSONDecodeError as exc:
        raise ToolError("The arguments were not valid JSON.") from exc
    if not isinstance(arguments, dict):
        raise ToolError("The arguments must be a JSON object.")
    try:
        return model.model_validate(arguments)
    except ValidationError as exc:
        raise ToolError(f"Invalid arguments: {describe_validation_error(exc)}") from exc


def check_request(call: ToolCall) -> BaseModel | ToolRun:
    """The validated arguments, or the 'error' result to give Claude if they are invalid."""
    try:
        return validate_arguments(call)
    except ToolError as exc:
        # The name is model output, so only a known one is logged.
        name = call.name if call.name in TOOL_ARGUMENTS else "unknown"
        logger.warning("Tool request rejected. tool=%s", name)
        return ToolRun(call.name, {"error": str(exc)})


def run_tool(name: str, arguments: BaseModel) -> ToolRun:
    """Run a tool with validated arguments. A failure becomes an 'error' result for Claude.

    Unexpected exceptions are included, with a general message: their own text could contain
    paths or other internal details.
    """
    try:
        result = TOOL_FUNCTIONS[name](**arguments.model_dump()).model_dump()
    except ToolError as exc:
        logger.warning("Tool failed. tool=%s", name)
        return ToolRun(name, {"error": str(exc)})
    except Exception as exc:  # noqa: BLE001  # a tool must never crash the conversation
        logger.error("Tool failed unexpectedly. tool=%s error=%s", name, type(exc).__name__)
        return ToolRun(name, {"error": UNEXPECTED_ERROR})
    logger.info("Tool succeeded. tool=%s", name)
    return ToolRun(name, result)


# ---------- Messages ----------


def load_system_prompt(path: Path = PROMPT_PATH) -> str:
    """Read the assistant's rules."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise PromptTemplateError(
            f"Could not read prompt file {path} ({type(exc).__name__})"
        ) from exc


def find_context(text: str) -> str:
    """Policy text relevant to the message, or NO_CONTEXT (e.g. for a reply such as 'no')."""
    try:
        chunks = retrieve_configured(text)
    except InvalidQueryError:  # too short to search for
        return NO_CONTEXT
    return assemble_context(chunks) if is_relevant(chunks) else NO_CONTEXT


def user_message(text: str) -> Message:
    """The user's message with its policy context. Raises InvalidQueryError if unusable."""
    cleaned = check_message(text)
    content = build_user_message(escape_delimiters(cleaned), find_context(cleaned))
    return {"role": "user", "content": content}


def tool_request_message(response: ModelResponse) -> Message:
    """Claude's tool request, repeated in the conversation so the results can refer to it."""
    return {
        "role": "assistant",
        "content": response.answer or None,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": _json_object(call.arguments)},
            }
            for call in response.tool_calls
        ],
    }


def _json_object(arguments: str) -> str:
    """The arguments, or '{}' if not a JSON object: the API may reject the next request."""
    try:
        return arguments if isinstance(json.loads(arguments), dict) else "{}"
    except json.JSONDecodeError:
        return "{}"


def tool_result_message(call: ToolCall, run: ToolRun) -> Message:
    """A tool result, linked to its request by ID."""
    content = json.dumps(run.result, ensure_ascii=False)
    return {"role": "tool", "tool_call_id": call.id, "content": content}


# ---------- Answer check ----------


def has_invented_details(answer: str, messages: Sequence[Message]) -> bool:
    """True if the answer has a ticket ID or email that no tool, policy text or user gave.

    Claude's own messages do not count as a source.
    """
    sources = " ".join(m["content"] for m in messages if m["role"] in ("user", "tool"))
    known = {detail.casefold() for detail in CHECKED_DETAIL_RE.findall(sources)}
    return any(detail.casefold() not in known for detail in CHECKED_DETAIL_RE.findall(answer))


# ---------- Ticket confirmation ----------


def answer_confirmation(
    text: str, history: Sequence[Message], pending: TicketArguments, user_id: str
) -> ToolLoopResult | None:
    """Create or cancel the proposed ticket, without a model call.

    None if the message is not a clear yes or no. If saving fails, the proposal stays pending.
    The result is added to the user's message, so Claude can refer to the ticket later.
    """
    confirmed = read_confirmation(text)
    if confirmed is None:
        return None
    runs: tuple[ToolRun, ...] = ()
    still_pending = None
    content = f"<question>\n{escape_delimiters(text.strip())}\n</question>"
    if confirmed:
        try:
            ticket = create_ticket(pending, text, user_id)
            answer, run = format_created(ticket), ToolRun(CREATE_TICKET, ticket.model_dump())
        except ToolError as exc:
            answer, run = format_failed(exc), ToolRun(CREATE_TICKET, {"error": str(exc)})
            still_pending = pending
        arguments = {"pending": pending.model_dump(), "reply": text, "user_id": user_id}
        runs = (replace(run, arguments=arguments),)
        record = escape_delimiters(json.dumps(run.result, ensure_ascii=False))
        content += f"\n\n<ticket_result>\n{record}\n</ticket_result>"
    else:
        answer = TICKET_CANCELLED_REPLY
    created = any("ticket_id" in run.result for run in runs)  # not in a dry run
    logger.info("Ticket reply. confirmed=%s created=%s", confirmed, created)
    messages = [
        *history, {"role": "user", "content": content}, {"role": "assistant", "content": answer}
    ]
    return ToolLoopResult(answer, runs, messages, still_pending)


# ---------- Loop ----------


def call_claude(messages: list[Message], tool_choice: str, request_id: str) -> ModelResponse:
    """Send the conversation and the tools, log the usage, and check the reply is usable."""
    started = time.perf_counter()
    response = send_messages(
        messages, tools=TOOL_DEFINITIONS, tool_choice=tool_choice, max_tokens=MAX_TOKENS
    )
    log_model_call(
        request_id=request_id,
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
    try:
        check_response(response)  # a cut-off or refused reply must not run a tool
    except EmptyResponseError:
        if not response.tool_calls:
            raise
    return response


def run_tool_loop(
    text: str,
    history: Sequence[Message] = (),
    pending_ticket: TicketArguments | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> ToolLoopResult:
    """Answer the user's message, running any tools Claude asks for.

    `pending_ticket` is the previous result's. A yes creates it; anything else does not.
    At most MAX_TOOL_CALLS tools run; then Claude must answer in text, so the loop always ends.
    Always replace the stored one with the new result's, and drop it if this raises.

    Raises InvalidQueryError for an unusable message, PromptTemplateError or a retrieval
    error if the prompt or policies cannot be read, and ToolLoopError if a model call fails.
    """
    if pending_ticket is not None:
        confirmation = answer_confirmation(text, history, pending_ticket, user_id)
        if confirmation is not None:
            return confirmation

    refusal = refuse_bulk_tickets(check_message(text))
    if refusal is not None:
        logger.info("Too many tickets requested.")
        if pending_ticket is not None:
            refusal = f"{DRAFT_DROPPED_NOTE}\n{refusal}"
        question = f"<question>\n{escape_delimiters(text.strip())}\n</question>"
        new = [{"role": "user", "content": question}, {"role": "assistant", "content": refusal}]
        return ToolLoopResult(refusal, (), [*history, *new])

    request_id = uuid.uuid4().hex[:8]
    proposed: TicketArguments | None = None
    system: Message = {"role": "system", "content": load_system_prompt()}
    messages = [*history, user_message(text)]
    runs: list[ToolRun] = []
    correction: list[Message] = []  # a rejected answer and why; not kept in the conversation
    corrected = False

    while True:
        tool_choice = "auto" if len(runs) < MAX_TOOL_CALLS else "none"
        try:
            response = call_claude([system, *messages, *correction], tool_choice, request_id)
        except (ClaudeClientError, StructuredOutputError) as exc:
            raise ToolLoopError(f"The model call failed ({type(exc).__name__}).", runs) from exc
        if not response.tool_calls:
            answer = response.answer
            if has_invented_details(answer, messages):
                logger.warning("Answer had details no tool returned. request_id=%s", request_id)
                if not corrected and tool_choice == "auto":
                    corrected = True
                    correction = [
                        {"role": "assistant", "content": answer},
                        {"role": "user", "content": CORRECTION},
                    ]
                    continue
                answer = UNRELIABLE_ANSWER
            if pending_ticket is not None:
                answer = f"{DRAFT_DROPPED_NOTE}\n{answer}"
            if proposed is not None:
                answer = f"{answer}\n\n{format_proposal(proposed)}"
            messages.append({"role": "assistant", "content": answer})
            logger.info("Tool loop finished. request_id=%s tools_run=%d", request_id, len(runs))
            return ToolLoopResult(answer, tuple(runs), messages, proposed)
        if tool_choice == "none":
            break
        correction = []
        messages.append(tool_request_message(response))
        # Check every request before running any, so nothing runs ahead of a rejection.
        checked = [(call, check_request(call)) for call in response.tool_calls]
        for call, item in checked:
            if len(runs) >= MAX_TOOL_CALLS:
                run = ToolRun(call.name, {"error": TOOL_LIMIT_ERROR})
            elif isinstance(item, ToolRun):
                run = item
            elif call.name == PROPOSE_TICKET and proposed is not None:
                run = ToolRun(call.name, {"error": SECOND_PROPOSAL_ERROR})
            else:
                run = run_tool(call.name, item)
            if isinstance(item, TicketArguments) and not run.failed:
                proposed = item
            arguments = item.model_dump() if isinstance(item, BaseModel) else call.arguments
            runs.append(replace(run, arguments=arguments))
            messages.append(tool_result_message(call, run))

    raise ToolLoopError("Claude kept asking for tools instead of answering.", runs)
