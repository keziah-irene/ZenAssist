"""Tests for the Answer model in app/models.py: 5 valid and 5 invalid cases."""
# python -m pytest test_models.py

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import app/ from any directory

from app.models import Answer  # noqa: E402


def assert_single_error(
    error: ValidationError, loc: tuple, error_type: str, message: str
) -> None:
    """Check the ValidationError has exactly one error, with the expected field, type and message.

    Checking for exactly one error ensures the input failed for the intended reason only.
    """
    errors = error.errors()
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}: {errors}"
    assert errors[0]["loc"] == loc
    assert errors[0]["type"] == error_type
    assert message in errors[0]["msg"]


# ---------- Valid answers ----------


def test_valid_answer_with_one_citation() -> None:
    answer = Answer(answer="You get 18 days of annual leave.", citations=["POL-HR-001"], confidence="high")

    assert answer.answer == "You get 18 days of annual leave."
    assert answer.citations == ["POL-HR-001"]
    assert answer.confidence == "high"
    assert answer.abstained is False


def test_valid_answer_with_multiple_citations() -> None:
    answer = Answer(
        answer="Lost devices must be reported to Information Security within 1 hour.",
        citations=["POL-IT-001", "POL-SEC-001"],
        confidence="medium",
    )

    assert answer.citations == ["POL-IT-001", "POL-SEC-001"]
    assert answer.confidence == "medium"


def test_valid_abstained_answer_without_citations() -> None:
    answer = Answer(
        answer="I could not find this in the policy documents.",
        confidence="low",
        abstained=True,
    )

    assert answer.abstained is True
    assert answer.citations == []


def test_valid_abstained_answer_with_citations() -> None:
    answer = Answer(
        answer="The policy does not say whether contractors are covered.",
        citations=["POL-HR-002"],
        confidence="low",
        abstained=True,
    )

    assert answer.abstained is True
    assert answer.citations == ["POL-HR-002"]


def test_valid_answer_whitespace_is_stripped() -> None:
    answer = Answer(answer="  Passwords need 14 characters.  ", citations=["  POL-IT-002 "], confidence="high")

    assert answer.answer == "Passwords need 14 characters."
    assert answer.citations == ["POL-IT-002"]


# ---------- Invalid answers ----------


def test_invalid_empty_answer_text() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="", citations=["POL-HR-001"], confidence="high")

    assert_single_error(exc_info.value, ("answer",), "value_error", "must not be empty or whitespace only")


def test_invalid_whitespace_only_answer_text() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="    ", citations=["POL-HR-001"], confidence="high")

    assert_single_error(exc_info.value, ("answer",), "value_error", "must not be empty or whitespace only")


def test_invalid_not_abstained_without_citations() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="You get 18 days of annual leave.", citations=[], confidence="high", abstained=False)

    assert_single_error(
        exc_info.value,
        (),  # model-level rule, so no single field
        "value_error",
        "citations must contain at least one item when abstained is False",
    )


def test_invalid_confidence_value() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="You get 18 days of annual leave.", citations=["POL-HR-001"], confidence="very high")

    assert_single_error(exc_info.value, ("confidence",), "literal_error", "'low', 'medium' or 'high'")


@pytest.mark.xfail(
    strict=True,
    reason="Rule not implemented: Answer.citations is list[str]; there is no Citation model "
    "with doc_id and section fields.",
)
def test_invalid_citation_missing_section() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="You get 18 days of annual leave.", citations=[{"doc_id": "POL-HR-001"}], confidence="high")

    assert_single_error(exc_info.value, ("citations", 0, "section"), "missing", "Field required")
