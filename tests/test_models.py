"""Tests for the Document, Question, Citation and Answer models in app/models.py."""
# python -m pytest test_models.py

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import app/ from any directory

from app.models import MAX_QUESTION_LENGTH, Answer, Citation, Document, Question

HR_LEAVE = Citation(doc_id="POL-HR-001", section="1.1")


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
    answer = Answer(answer="You get 18 days of annual leave.", citations=[HR_LEAVE], confidence="high")

    assert answer.answer == "You get 18 days of annual leave."
    assert answer.citations == [HR_LEAVE]
    assert answer.citations[0].doc_id == "POL-HR-001"
    assert answer.citations[0].section == "1.1"
    assert answer.confidence == "high"
    assert answer.abstained is False


def test_valid_answer_with_multiple_citations() -> None:
    answer = Answer(
        answer="Lost devices must be reported to Information Security within 1 hour.",
        citations=[
            Citation(doc_id="POL-IT-001", section="3.1"),
            Citation(doc_id="POL-SEC-001", section="2.1"),
        ],
        confidence="medium",
    )

    assert [c.doc_id for c in answer.citations] == ["POL-IT-001", "POL-SEC-001"]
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
        citations=[Citation(doc_id="POL-HR-002", section="1.1")],
        confidence="low",
        abstained=True,
    )

    assert answer.abstained is True
    assert answer.citations == [Citation(doc_id="POL-HR-002", section="1.1")]


def test_valid_answer_whitespace_is_stripped() -> None:
    answer = Answer.model_validate(
        {
            "answer": "  Passwords need 14 characters.  ",
            "citations": [{"doc_id": "  POL-IT-002 ", "section": " 1.1 "}],
            "confidence": "high",
        }
    )

    assert answer.answer == "Passwords need 14 characters."
    assert answer.citations == [Citation(doc_id="POL-IT-002", section="1.1")]


# ---------- Invalid answers ----------


def test_invalid_empty_answer_text() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="", citations=[HR_LEAVE], confidence="high")

    assert_single_error(exc_info.value, ("answer",), "value_error", "must not be empty or whitespace only")


def test_invalid_whitespace_only_answer_text() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer(answer="    ", citations=[HR_LEAVE], confidence="high")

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


@pytest.mark.parametrize("confidence", ["medium", "high"])
def test_invalid_abstained_with_non_low_confidence(confidence: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer.model_validate(
            {
                "answer": "You get 30 days.",
                "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
                "confidence": confidence,
                "abstained": True,
            }
        )

    assert_single_error(
        exc_info.value,
        (),  # model-level rule, so no single field
        "value_error",
        "confidence must be 'low' when abstained is True",
    )


def test_invalid_unknown_field() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer.model_validate(
            {
                "answer": "You get 18 days of annual leave.",
                "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
                "confidence": "high",
                "internal_note": "not part of the model",
            }
        )

    assert_single_error(
        exc_info.value, ("internal_note",), "extra_forbidden", "Extra inputs are not permitted"
    )


def test_invalid_confidence_value() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer.model_validate(
            {
                "answer": "You get 18 days of annual leave.",
                "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
                "confidence": "very high",
            }
        )

    assert_single_error(exc_info.value, ("confidence",), "literal_error", "'low', 'medium' or 'high'")


def test_invalid_citation_missing_section() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer.model_validate(
            {
                "answer": "You get 18 days of annual leave.",
                "citations": [{"doc_id": "POL-HR-001"}],
                "confidence": "high",
            }
        )

    assert_single_error(exc_info.value, ("citations", 0, "section"), "missing", "Field required")


def test_invalid_citation_plain_string() -> None:
    """The old list[str] form is no longer accepted."""
    with pytest.raises(ValidationError) as exc_info:
        Answer.model_validate(
            {"answer": "You get 18 days.", "citations": ["POL-HR-001"], "confidence": "high"}
        )

    assert_single_error(exc_info.value, ("citations", 0), "model_type", "valid dictionary")


@pytest.mark.parametrize(
    ("field", "citation"),
    [
        ("doc_id", {"doc_id": "HR-001", "section": "1.1"}),
        ("doc_id", {"doc_id": "pol-hr-001", "section": "1.1"}),
        ("doc_id", {"doc_id": "POL-HR-01", "section": "1.1"}),
        ("section", {"doc_id": "POL-HR-001", "section": "1"}),
        ("section", {"doc_id": "POL-HR-001", "section": "Annual Leave"}),
        ("section", {"doc_id": "POL-HR-001", "section": ""}),
    ],
)
def test_invalid_citation_format(field: str, citation: dict[str, str]) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Answer.model_validate(
            {"answer": "You get 18 days.", "citations": [citation], "confidence": "high"}
        )

    assert_single_error(exc_info.value, ("citations", 0, field), "string_pattern_mismatch", "match pattern")


def test_invalid_citation_unknown_field() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Citation.model_validate({"doc_id": "POL-HR-001", "section": "1.1", "page": "2"})

    assert_single_error(exc_info.value, ("page",), "extra_forbidden", "Extra inputs are not permitted")


# ---------- Document ----------

VALID_DOCUMENT = {
    "doc_id": "POL-TEST-001",
    "title": "Test Policy",
    "owner": "Test Team",
    "version": "1.0",
    "source_file": "POL-TEST-001.md",
    "type": "md",
    "char_count": 100,
}


def test_invalid_document_type() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Document.model_validate({**VALID_DOCUMENT, "type": "xlsx"})

    assert_single_error(exc_info.value, ("type",), "literal_error", "'md' or 'json'")


def test_invalid_document_negative_char_count() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Document.model_validate({**VALID_DOCUMENT, "char_count": -1})

    assert_single_error(
        exc_info.value, ("char_count",), "greater_than_equal", "greater than or equal to 0"
    )


# ---------- Question ----------


def test_valid_question_trimmed_and_asked_by_defaults_to_none() -> None:
    question = Question(text="  How many leave days?  ")

    assert question.text == "How many leave days?"
    assert question.asked_by is None


def test_valid_question_with_asked_by() -> None:
    question = Question(text="How many leave days?", asked_by="Test User")

    assert question.asked_by == "Test User"


def test_invalid_question_too_short_after_trimming() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Question(text="  ab  ")

    assert_single_error(exc_info.value, ("text",), "value_error", "must be at least 3 characters")


@pytest.mark.parametrize("asked_by", ["", "   "])
def test_invalid_question_blank_asked_by(asked_by: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Question(text="How many leave days?", asked_by=asked_by)

    assert_single_error(
        exc_info.value, ("asked_by",), "value_error", "must not be empty or whitespace only"
    )


# F7 regression tests (docs/code_review_log.md): question length is limited.
def test_valid_question_at_max_length_after_trimming() -> None:
    question = Question(text="  " + "a" * MAX_QUESTION_LENGTH + "  ")

    assert len(question.text) == MAX_QUESTION_LENGTH


def test_invalid_question_over_max_length() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Question(text="a" * (MAX_QUESTION_LENGTH + 1))

    assert_single_error(
        exc_info.value, ("text",), "value_error", f"must be at most {MAX_QUESTION_LENGTH} characters"
    )
