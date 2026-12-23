"""Tests for app.answer_schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.answer_schema import (
    SCHEMA_PATH,
    get_answer_schema,
    load_answer_schema,
    schema_to_json,
    validate_answer_json,
    write_answer_schema,
)
from app.models import DOC_ID_PATTERN, SECTION_PATTERN, Answer, Citation

CITE = {"doc_id": "POL-HR-001", "section": "1.1"}


def test_schema_comes_from_answer_model() -> None:
    assert get_answer_schema() == Answer.model_json_schema()


def test_schema_fields_and_rules() -> None:
    schema = get_answer_schema()
    assert schema["type"] == "object"
    assert set(schema["properties"]) == {"answer", "citations", "confidence", "abstained"}
    assert schema["required"] == ["answer", "confidence"]
    assert schema["properties"]["confidence"]["enum"] == ["low", "medium", "high"]
    assert schema["properties"]["citations"]["items"] == {"$ref": "#/$defs/Citation"}
    assert schema["properties"]["abstained"]["default"] is False
    assert schema["additionalProperties"] is False


def test_schema_citation_rules() -> None:
    citation = get_answer_schema()["$defs"]["Citation"]
    assert citation["required"] == ["doc_id", "section"]
    assert citation["properties"]["doc_id"]["pattern"] == DOC_ID_PATTERN
    assert citation["properties"]["section"]["pattern"] == SECTION_PATTERN
    assert citation["additionalProperties"] is False


def test_returned_schema_is_a_copy() -> None:
    get_answer_schema()["properties"].clear()
    assert "answer" in get_answer_schema()["properties"]


def test_saved_file_matches_model() -> None:
    """Fails if Answer changed but the saved schema was not regenerated."""
    assert SCHEMA_PATH.read_text(encoding="utf-8") == schema_to_json(get_answer_schema())


def test_write_and_load_round_trip(tmp_path: Path) -> None:
    path = write_answer_schema(tmp_path / "s" / "answer.schema.json")
    assert load_answer_schema(path) == get_answer_schema()


def test_validate_answer_json_accepts_valid_output() -> None:
    raw = json.dumps(
        {"answer": "You get 18 days.", "citations": [CITE], "confidence": "high"}
    )
    answer = validate_answer_json(raw)
    assert answer.citations == [Citation(**CITE)] and answer.abstained is False


@pytest.mark.parametrize(
    "payload",
    [
        {"answer": "18 days", "confidence": "high"},  # no citations, not abstained
        {"answer": "18 days", "citations": ["POL-HR-001"], "confidence": "high"},  # string citation
        {"answer": "18 days", "citations": [{"doc_id": "POL-HR-001"}], "confidence": "high"},  # no section
        {"answer": "   ", "citations": [CITE], "confidence": "high"},  # blank
        {"answer": "18 days", "citations": [CITE], "confidence": "certain"},
        {"citations": [CITE], "confidence": "high"},  # missing answer
    ],
)
def test_validate_answer_json_rejects_rule_breaks(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        validate_answer_json(json.dumps(payload))


def test_validate_answer_json_rejects_malformed_json() -> None:
    with pytest.raises(ValidationError):
        validate_answer_json("not json")
