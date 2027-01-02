"""ZenAssist MCP server: two read-only policy tools for MCP clients such as Claude Code.

- get_policy_owner(doc_id): the team that owns a policy, and its contact.
- search_policies(query): the policy sections closest to a question.

Both reuse the functions behind the ZenAssist app, call no language model and change no policy
data (ChromaDB updates its own lock and index files whenever it is opened).
Ticket tools are left out on purpose: a ticket needs the user's confirmation, which only the
app can check.

MCPServer is the MCP SDK v2 name for FastMCP.

Run from the project folder (talks over stdin/stdout, so never print to stdout here):
    python -m mcp_server.server
"""

from __future__ import annotations

import logging
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from app import tools
from app.ingestion import EmbeddingError, VectorStoreError
from app.models import PolicyOwner
from app.rag_answer import is_relevant
from app.reranking import RerankingError
from app.retrieval import (
    InvalidQueryError,
    SearchResult,
    VectorStoreNotFoundError,
    clean_question,
)
from app.retriever_switch import retrieve_configured

logger = logging.getLogger(__name__)

# Only hints for the client; the tools are read-only because their code changes no data.
READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

# Real IDs have about 11 characters. DOC_ID_PATTERN sets no limit, and errors repeat the ID.
MAX_DOC_ID_LENGTH = 50

mcp = MCPServer(
    "zenassist-policies",
    instructions=(
        "Read-only access to ZenCorp's policies. Use search_policies for what a policy says and "
        "get_policy_owner for who owns it. Cite the doc_id and section of the text you use. "
        "This server cannot create helpdesk tickets or change policies."
    ),
)


class PolicyMatch(BaseModel):
    """One policy section found by search_policies."""

    doc_id: str = Field(description="Policy ID, e.g. POL-HR-001")
    title: str
    section: str = Field(description="Section number, e.g. 2.1")
    text: str
    score: float = Field(description="Cosine similarity to the query; higher is closer")


def to_match(chunk: SearchResult) -> PolicyMatch:
    """Keep the fields of a search result that a client needs."""
    return PolicyMatch(
        doc_id=chunk.doc_id,
        title=str(chunk.metadata.get("title", "")),
        section=chunk.section,
        text=chunk.text,
        score=round(chunk.score, 3),
    )


@mcp.tool(annotations=READ_ONLY)
def get_policy_owner(
    doc_id: Annotated[
        str,
        Field(
            max_length=MAX_DOC_ID_LENGTH,
            description="Policy ID, e.g. POL-HR-001. Never guess it; use search_policies to find it.",
        ),
    ],
) -> PolicyOwner:
    """Look up the team that owns a policy and its contact email.

    Use it when the user asks who owns or is responsible for a policy, or whom to contact about
    it. Do not use it for what a policy says: use search_policies. If the user names a policy
    without its ID, find the ID with search_policies first.
    """
    try:
        return tools.get_policy_owner(doc_id)
    except tools.ToolError as exc:  # its message is safe to show
        raise ToolError(str(exc)) from exc


@mcp.tool(annotations=READ_ONLY)
def search_policies(
    query: Annotated[str, Field(description="Question or topic, 3 to 1000 characters")],
) -> list[PolicyMatch]:
    """Search the company policies and return the closest sections, best first.

    Use it when the user asks about a rule, limit or process, or to find a policy's ID. Do not use
    it for who owns a policy or whom to contact: use get_policy_owner.

    Results can include unrelated sections, so check that the text answers the question. If it
    does not, or the list is empty, say the policies do not cover it. Do not answer from general
    knowledge.
    """
    try:
        text = clean_question(query)
        if not any(character.isalnum() for character in text):
            # Symbols alone still get a score above the relevance limit from the embedding model.
            raise InvalidQueryError("Question must contain letters or numbers")
        chunks = retrieve_configured(text)
    except InvalidQueryError as exc:
        raise ToolError(str(exc)) from exc
    except VectorStoreNotFoundError as exc:
        raise ToolError(
            "The policy knowledge base is empty. Run 'python -m app.ingestion' first."
        ) from exc
    except (VectorStoreError, EmbeddingError, RerankingError) as exc:
        # The details can contain file paths, so they go to the log (stderr), not the client.
        logger.exception("Policy search failed")
        raise ToolError("The policy search is not available right now.") from exc
    return [to_match(chunk) for chunk in chunks] if is_relevant(chunks) else []


if __name__ == "__main__":
    mcp.run()
