"""Tests for the RETRIEVER config switch (offline)."""

import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import retriever_switch as rs
from app.main import app
from app.settings import RetrievalSettings, RetrieverName, get_retrieval_settings


def use(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """Set RETRIEVER as if the app had just started."""
    monkeypatch.setenv("RETRIEVER", value)
    get_retrieval_settings.cache_clear()


def test_default_is_vector_and_needs_no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RETRIEVER")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    settings = RetrievalSettings(_env_file=None)  # type: ignore[call-arg]

    assert settings.retriever is RetrieverName.VECTOR


def test_every_setting_has_a_retriever() -> None:
    assert set(rs.RETRIEVERS) == set(RetrieverName)


@pytest.mark.parametrize("name", list(RetrieverName))
def test_setting_selects_the_retriever(
    name: RetrieverName, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[RetrieverName, tuple[Any, ...]]] = []

    def fake(which: RetrieverName) -> Any:
        def retrieve(*args: Any) -> list[Any]:
            calls.append((which, args))
            return []

        return retrieve

    monkeypatch.setattr(rs, "RETRIEVERS", {n: fake(n) for n in RetrieverName})
    use(monkeypatch, f" {name.value.upper()} ")

    assert rs.retrieve_configured("Any question?", tmp_path) == []
    assert calls == [(name, ("Any question?", tmp_path, None))]


def test_app_logs_the_retriever_at_startup(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    use(monkeypatch, "hybrid")

    with caplog.at_level(logging.INFO, logger="app.main"), TestClient(app) as client:
        assert client.get("/health").status_code == 200

    assert "retriever=hybrid" in caplog.text


@pytest.mark.parametrize("value", ["", "bm25"])
def test_wrong_value_stops_the_app_at_startup(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, value)

    with pytest.raises(ValidationError, match="retriever"), TestClient(app):
        pass
