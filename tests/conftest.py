"""Shared pytest fixtures."""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import app/ from any directory

from app.retrieval import SearchResult
from app.settings import get_retrieval_settings


@pytest.fixture(autouse=True)
def default_retriever(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Use the default retriever, whatever RETRIEVER is in the environment or .env."""
    monkeypatch.setenv("RETRIEVER", "vector")
    get_retrieval_settings.cache_clear()
    yield
    get_retrieval_settings.cache_clear()


@pytest.fixture(autouse=True)
def usage_log_in_tmp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Send usage logging to a temporary file so tests never write to logs/llm_usage.jsonl."""
    path = tmp_path / "logs" / "llm_usage.jsonl"
    monkeypatch.setenv("LLM_USAGE_LOG", str(path))
    return path


@pytest.fixture(autouse=True)
def tickets_in_tmp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Send mock tickets to a temporary file so tests never write to the real tickets.jsonl."""
    path = tmp_path / "tickets" / "tickets.jsonl"
    monkeypatch.setenv("TICKETS_FILE", str(path))
    return path


@pytest.fixture(autouse=True)
def decision_log_in_tmp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Send the decision log to a temporary file so tests never write to logs/."""
    path = tmp_path / "decisions" / "agent_decisions.jsonl"
    monkeypatch.setenv("DECISION_LOG", str(path))
    return path


@pytest.fixture(autouse=True)
def no_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn dry-run mode off, whatever DRY_RUN is in the environment or .env."""
    monkeypatch.delenv("DRY_RUN", raising=False)


@pytest.fixture
def leave_chunk(monkeypatch: pytest.MonkeyPatch) -> SearchResult:
    """Make retrieval return one annual leave chunk, so API tests need no vector store."""
    chunk = SearchResult(
        rank=1,
        chunk_id="POL-HR-001#1.1",
        text="Employees receive 18 working days of annual leave per calendar year.",
        doc_id="POL-HR-001",
        section="1.1",
        distance=0.3,
        score=0.7,
        metadata={},
    )
    monkeypatch.setattr("app.rag_answer.retrieve_configured", lambda *args: [chunk])
    return chunk
