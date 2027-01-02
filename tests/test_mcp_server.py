"""Tests for mcp_server/server.py, called through an in-memory MCP client."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp import Client, ListToolsResult
from mcp.types import CallToolResult, TextContent

from app.ingestion import EmbeddingError, VectorStoreError
from app.reranking import RerankingError
from app.retrieval import InvalidQueryError, SearchResult, VectorStoreNotFoundError
from mcp_server import server


def call(name: str, arguments: dict[str, Any]) -> CallToolResult:
    async def run() -> CallToolResult:
        async with Client(server.mcp) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(run())


def list_tools() -> ListToolsResult:
    async def run() -> ListToolsResult:
        async with Client(server.mcp) as client:
            return await client.list_tools()

    return asyncio.run(run())


def error_text(result: CallToolResult) -> str:
    assert result.is_error
    content = result.content[0]
    assert isinstance(content, TextContent)
    return content.text


def chunk(score: float) -> SearchResult:
    return SearchResult(
        rank=1,
        chunk_id="POL-HR-001#1.1",
        text="Employees receive 18 working days of annual leave.",
        doc_id="POL-HR-001",
        section="1.1",
        distance=1 - score,
        score=score,
        metadata={"title": "Leave Policy"},
    )


def stub_search(monkeypatch: pytest.MonkeyPatch, outcome: list[SearchResult] | Exception) -> None:
    def retrieve(query: str) -> list[SearchResult]:
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(server, "retrieve_configured", retrieve)


def test_only_the_two_read_only_tools_are_offered() -> None:
    offered = list_tools().tools
    assert {tool.name for tool in offered} == {"get_policy_owner", "search_policies"}
    for tool in offered:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False


def test_descriptions_say_when_to_use_the_other_tool() -> None:
    descriptions = {tool.name: tool.description or "" for tool in list_tools().tools}
    assert "use search_policies" in descriptions["get_policy_owner"]
    assert "use get_policy_owner" in descriptions["search_policies"]


def test_no_resources_or_prompts_are_offered() -> None:
    async def run() -> list[Any]:
        async with Client(server.mcp) as client:
            return [
                *(await client.list_resources()).resources,
                *(await client.list_resource_templates()).resource_templates,
                *(await client.list_prompts()).prompts,
            ]

    assert asyncio.run(run()) == []


@pytest.mark.parametrize("name", ["create_ticket", "propose_ticket"])
def test_ticket_tools_cannot_be_called(name: str, tickets_in_tmp: Path) -> None:
    result = call(name, {"category": "IT", "summary": "Laptop will not start"})
    assert "Unknown tool" in error_text(result)
    assert not tickets_in_tmp.exists()


@pytest.mark.parametrize("doc_id", ["POL-FIN-001", " pol-fin-001 "])
def test_policy_owner(doc_id: str) -> None:
    assert call("get_policy_owner", {"doc_id": doc_id}).structured_content == {
        "doc_id": "POL-FIN-001",
        "title": "Travel and Expense Policy",
        "owner": "Finance Operations",
        "contact": "finance-ops@zencorp.example",
    }


@pytest.mark.parametrize(
    ("doc_id", "message"),
    [
        ("", "must look like"),
        ("travel policy", "must look like"),
        ("   ", "must look like"),
        ("../POL-HR-001", "must look like"),
        ("HR-001", "must look like"),
        ("POL-HR-1", "must look like"),
        ("POL-HR-0001", "must look like"),
        ("POL_HR_001", "must look like"),
        ("POL-HR-001\nPOL-IT-001", "must look like"),
        ("POL-HR-001\x00", "must look like"),
        ("POL-HR-\u0660\u0660\u0661", "must look like"),  # Arabic digits
        ("P" * 10_000, "at most 50 characters"),
        ("POL-HR-999", "No policy found with ID POL-HR-999"),
    ],
)
def test_policy_owner_rejects_bad_ids(doc_id: str, message: str) -> None:
    assert message in error_text(call("get_policy_owner", {"doc_id": doc_id}))


def test_very_long_id_is_not_repeated_in_the_error() -> None:
    """It fits DOC_ID_PATTERN, so only the length limit stops it."""
    message = error_text(call("get_policy_owner", {"doc_id": "POL-" + "A" * 100_000 + "-001"}))
    assert "at most 50 characters" in message
    assert len(message) < 500


@pytest.mark.parametrize(
    ("name", "argument"), [("get_policy_owner", "doc_id"), ("search_policies", "query")]
)
@pytest.mark.parametrize("value", [None, 123, ["POL-HR-001"]])
def test_wrong_argument_type(name: str, argument: str, value: object) -> None:
    assert "valid string" in error_text(call(name, {argument: value}))


@pytest.mark.parametrize("name", ["get_policy_owner", "search_policies"])
def test_missing_argument(name: str) -> None:
    assert "Field required" in error_text(call(name, {}))


def test_search_returns_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_search(monkeypatch, [chunk(0.7)])
    assert call("search_policies", {"query": "annual leave"}).structured_content == {
        "result": [
            {
                "doc_id": "POL-HR-001",
                "title": "Leave Policy",
                "section": "1.1",
                "text": "Employees receive 18 working days of annual leave.",
                "score": 0.7,
            }
        ]
    }


@pytest.mark.parametrize("chunks", [[], [chunk(0.3)]])
def test_search_without_a_relevant_match(
    monkeypatch: pytest.MonkeyPatch, chunks: list[SearchResult]
) -> None:
    stub_search(monkeypatch, chunks)
    result = call("search_policies", {"query": "capital of France"})
    assert not result.is_error
    assert result.structured_content == {"result": []}


@pytest.mark.parametrize("query", ["", "  ", "ab", "x" * 1001, "?????", "\x00" * 4, "\U0001f3e8" * 4]
)
def test_search_rejects_bad_queries(query: str) -> None:
    assert "Question must" in error_text(call("search_policies", {"query": query}))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (InvalidQueryError("Question must not be empty"), "must not be empty"),
        (VectorStoreNotFoundError(r"C:\secret\chroma"), "python -m app.ingestion"),
        (VectorStoreError(r"C:\secret\chroma"), "not available"),
        (EmbeddingError(r"C:\secret\model"), "not available"),
        (RerankingError(r"C:\secret\model"), "not available"),
        (RuntimeError(r"C:\secret\bug"), "Error executing tool"),
    ],
)
def test_search_errors_do_not_expose_details(
    monkeypatch: pytest.MonkeyPatch, error: Exception, message: str
) -> None:
    stub_search(monkeypatch, error)
    result = call("search_policies", {"query": "annual leave"})
    assert message in error_text(result)
    assert "secret" not in json.dumps(result.model_dump(mode="json"))
