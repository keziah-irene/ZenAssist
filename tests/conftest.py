"""Shared pytest fixtures."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def usage_log_in_tmp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Send usage logging to a temporary file so tests never write to logs/llm_usage.jsonl."""
    path = tmp_path / "logs" / "llm_usage.jsonl"
    monkeypatch.setenv("LLM_USAGE_LOG", str(path))
    return path
