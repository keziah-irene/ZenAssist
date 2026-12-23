"""API tests for GET /health and POST /ask."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import app/ from any directory

from app.main import app
from app.models import MAX_QUESTION_LENGTH

client = TestClient(app)

STUB_RESPONSE = {
    "answer": "[stub] Not implemented yet.",
    "citations": [],
    "confidence": "low",
    "abstained": True,
}


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ask_valid_question_returns_stub_answer() -> None:
    response = client.post("/ask", json={"text": "How many days of annual leave do I get?"})

    assert response.status_code == 200
    assert response.json() == STUB_RESPONSE


def test_ask_empty_question_returns_422() -> None:
    response = client.post("/ask", json={"text": ""})

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "text"]
    assert errors[0]["type"] == "value_error"
    assert "must not be empty or whitespace only" in errors[0]["msg"]


def test_ask_missing_text_field_returns_422() -> None:
    response = client.post("/ask", json={})

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "text"]
    assert errors[0]["type"] == "missing"


def test_ask_missing_body_returns_422() -> None:
    response = client.post("/ask")

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body"]
    assert errors[0]["type"] == "missing"


def test_ask_short_question_returns_422() -> None:
    response = client.post("/ask", json={"text": "ab"})

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "text"]
    assert "must be at least 3 characters" in errors[0]["msg"]


def test_ask_valid_question_with_asked_by_returns_stub() -> None:
    response = client.post(
        "/ask", json={"text": "How many days of annual leave do I get?", "asked_by": "Test User"}
    )

    assert response.status_code == 200
    assert response.json() == STUB_RESPONSE


def test_ask_question_over_max_length_returns_422() -> None:
    """F7 regression test: an over-long question is rejected before any processing."""
    response = client.post("/ask", json={"text": "a" * (MAX_QUESTION_LENGTH + 1)})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "text"]


def test_ask_question_at_max_length_returns_200() -> None:
    response = client.post("/ask", json={"text": "a" * MAX_QUESTION_LENGTH})

    assert response.status_code == 200
