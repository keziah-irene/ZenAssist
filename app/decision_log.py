"""Log of every agent decision, detailed enough to replay a conversation.

Each decision is one JSON line in logs/agent_decisions.jsonl:
    {"ts": "...", "conversation_id": "...", "turn_id": "...", "message": "Who owns POL-HR-001?",
     "intent": "owner_lookup", "tool": "get_policy_owner",
     "arguments": {"doc_id": "POL-HR-001"}, "result": {"owner": "HR Operations", ...}}

A user message (a turn) gives one line for each tool requested, including refused and failed
ones, then one line with "tool": null for the final decision: its result is {"reply": ...}, or
{"error": ...} if the message could not be answered.

Unlike the other logs, this one holds what users wrote, because a replay needs it. Keep it
private: logs/ is not committed. Obvious passwords and keys are masked before writing, but a
secret written in an unusual way can be missed. A logging problem never breaks the reply.

Replay a conversation (shows what happened; calls no model and runs no tool):
    .venv312\\Scripts\\python -m app.decision_log                     # the latest one
    .venv312\\Scripts\\python -m app.decision_log <conversation_id>

Optional environment variable:
    DECISION_LOG - path to the log file (default logs/agent_decisions.jsonl)
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from pydantic_core import to_jsonable_python

from app.settings import PROJECT_ROOT

logger = logging.getLogger(__name__)

DEFAULT_LOG_PATH = PROJECT_ROOT / "logs" / "agent_decisions.jsonl"
LOG_PATH_ENV = "DECISION_LOG"
NOT_CLASSIFIED = "not_classified"  # no intent was decided, e.g. the classifier call failed
MASK = "[REDACTED]"
# "password: x" and "password is x1": after "is", only a value with a digit or symbol is masked,
# so "my password is not working" stays readable.
SECRET_RE = re.compile(
    r"\b((?:password|passcode|passphrase|pwd|pin|secret|token|api[ _-]?key)"
    r"(?:\s*[:=]\s*|\s+(?:is|was)\s+(?=\S*[^A-Za-z\s.,;!?])))(\S+)",
    re.IGNORECASE,
)
KEY_RE = re.compile(r"\bsk-[\w-]{8,}")
MIN_SECRET_LENGTH = 4  # shorter values would also mask ordinary text

_write_lock = threading.Lock()  # FastAPI runs requests in several threads

Record = dict[str, Any]


def log_path() -> Path:
    """DECISION_LOG if set (relative paths are from the project folder), else the default."""
    raw = os.getenv(LOG_PATH_ENV, "").strip()
    return PROJECT_ROOT / raw if raw else DEFAULT_LOG_PATH


def new_conversation_id() -> str:
    return uuid.uuid4().hex[:12]


def find_secrets(text: str) -> list[str]:
    """The obvious passwords in a message, so that replies repeating them are masked too."""
    found = (match[2].strip(".,;!?\"'") for match in SECRET_RE.finditer(text))
    return sorted((item for item in found if len(item) >= MIN_SECRET_LENGTH), key=len, reverse=True)


def mask_secrets(value: Any, known: Sequence[str] = ()) -> Any:
    """The JSON value with obvious passwords and keys, and the known ones, masked in its texts."""
    if isinstance(value, str):
        for secret in known:
            value = value.replace(secret, MASK)
        return KEY_RE.sub(MASK, SECRET_RE.sub(rf"\1{MASK}", value))
    if isinstance(value, list):
        return [mask_secrets(item, known) for item in value]
    if isinstance(value, dict):
        return {key: mask_secrets(item, known) for key, item in value.items()}
    return value


# ---------- Writing ----------


@dataclass
class TurnLog:
    """Collects the decisions for one user message and writes them when the block ends.

    with TurnLog(conversation_id, message) as turn:
        turn.intent = ...
        turn.add_tool(...)   # for each tool
        turn.reply = ...     # if this is never set, the error is logged
    """

    conversation_id: str
    message: str
    intent: str = NOT_CLASSIFIED
    reply: str | None = None
    _records: list[Record] = field(default_factory=list)
    _turn_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def add_tool(self, tool: str, arguments: Any, result: Any, intent: str | None = None) -> None:
        """Record one tool request and its result."""
        self._add(intent or self.intent, tool, arguments, result)

    def _add(self, intent: str, tool: str | None, arguments: Any, result: Any) -> None:
        record = {
            "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "conversation_id": self.conversation_id,
            "turn_id": self._turn_id,
            "message": self.message,
            "intent": str(intent),
            "tool": tool,
            "arguments": to_jsonable_python(arguments),
            "result": to_jsonable_python(result),
        }
        self._records.append(mask_secrets(record, find_secrets(self.message)))

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        # The error's type only: its text can hold provider details.
        result = {"error": error_type.__name__} if error_type else {"reply": self.reply}
        self._add(self.intent, None, None, result)
        write_records(self._records)


def write_records(records: Sequence[Record]) -> None:
    """Append one turn's lines together. A failure is only reported as a warning."""
    lines = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    path = log_path()
    try:
        with _write_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as file:
                file.write(lines)
    except (OSError, UnicodeError) as exc:
        logger.warning("Decision log not written: %s", type(exc).__name__)


# ---------- Replay ----------


def read_records(path: Path | None = None) -> list[Record]:
    """Every decision in the log, oldest first. Damaged lines are skipped with a warning."""
    records = []
    for number, line in enumerate((path or log_path()).read_text("utf-8").splitlines(), 1):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            logger.warning("Decision log line %d is damaged and was skipped.", number)
    return records


def select_conversation(
    records: Sequence[Record], conversation_id: str | None = None
) -> list[Record]:
    """The decisions of one conversation (default: the latest), in the order they were made."""
    if conversation_id is None and records:
        conversation_id = records[-1]["conversation_id"]
    return [record for record in records if record["conversation_id"] == conversation_id]


def format_replay(records: Sequence[Record]) -> str:
    """One conversation as text: each message, the decisions made for it, and the reply."""
    lines = []
    turn_id = None
    for record in records:
        if record["turn_id"] != turn_id:
            turn_id = record["turn_id"]
            lines.append(f"\n[{record['ts']}] You: {record['message']}")
        if record["tool"] is None:
            lines.append(f"  intent: {record['intent']}")
            result = record["result"]
            lines.append(
                f"ZenAssist: {result['reply']}" if "reply" in result else f"Error: {result['error']}"
            )
        else:
            arguments, result = (
                json.dumps(record[name], ensure_ascii=False) for name in ("arguments", "result")
            )
            lines.append(
                f"  intent: {record['intent']} | tool: {record['tool']}\n"
                f"    arguments: {arguments}\n    result: {result}"
            )
    return "\n".join(lines)


def main() -> None:
    """Replay the conversation given on the command line, or the latest one."""
    wanted = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        found = select_conversation(read_records(), wanted)
    except OSError:
        sys.exit("There is no decision log yet.")
    if not found:
        sys.exit("That conversation is not in the decision log.")
    print(f"Conversation {found[0]['conversation_id']}\n{format_replay(found)}")


if __name__ == "__main__":
    main()
