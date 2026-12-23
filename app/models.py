"""Pydantic models for ZenAssist documents, questions and answers."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def _reject_blank(value: str) -> str:
    """Strip surrounding whitespace and reject empty or whitespace-only strings."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("must not be empty or whitespace only")
    return stripped


def _min_length(minimum: int) -> AfterValidator:
    """Reject strings shorter than `minimum` characters (checked after stripping)."""

    def check(value: str) -> str:
        if len(value) < minimum:
            raise ValueError(f"must be at least {minimum} characters")
        return value

    return AfterValidator(check)


def _max_length(maximum: int) -> AfterValidator:
    """Reject strings longer than `maximum` characters (checked after stripping)."""

    def check(value: str) -> str:
        if len(value) > maximum:
            raise ValueError(f"must be at most {maximum} characters")
        return value

    return AfterValidator(check)


NonBlankStr = Annotated[str, AfterValidator(_reject_blank)]

# Policy IDs look like POL-HR-001; sections are numbered like 1.1 in data/policies.
DOC_ID_PATTERN = r"^POL-[A-Z]+-[0-9]{3}$"
SECTION_PATTERN = r"^[0-9]+\.[0-9]+$"

# Limits question size: caps token cost per request and the size of injection payloads.
MIN_QUESTION_LENGTH = 3
MAX_QUESTION_LENGTH = 1000


class Document(BaseModel):
    """A policy document from data/policies, as produced by loader.py."""

    doc_id: NonBlankStr = Field(description="Policy ID, e.g. POL-HR-001")
    title: NonBlankStr
    owner: NonBlankStr
    version: NonBlankStr
    source_file: NonBlankStr = Field(description="File name, e.g. POL-HR-001.md")
    type: Literal["md", "json"]
    char_count: int = Field(ge=0, description="Characters in the document body")


class Question(BaseModel):
    """An employee question."""

    text: Annotated[NonBlankStr, _min_length(MIN_QUESTION_LENGTH), _max_length(MAX_QUESTION_LENGTH)]
    asked_by: NonBlankStr | None = None


class Citation(BaseModel):
    """A reference to one numbered section of a policy document."""

    # Strip whitespace before the pattern check; reject unknown fields.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    doc_id: str = Field(pattern=DOC_ID_PATTERN, description="Policy ID, e.g. POL-HR-001")
    section: str = Field(pattern=SECTION_PATTERN, description="Section number, e.g. 1.1")


class Answer(BaseModel):
    """An answer to a question, with supporting policy citations."""

    # Reject unknown fields (e.g. from model output) instead of silently dropping them.
    model_config = ConfigDict(extra="forbid")

    answer: NonBlankStr
    citations: list[Citation] = Field(
        default_factory=list, description="Policy sections used to answer"
    )
    confidence: Literal["low", "medium", "high"]
    abstained: bool = False

    @model_validator(mode="after")
    def require_citations_unless_abstained(self) -> "Answer":
        """An answer that does not abstain must cite at least one policy."""
        if not self.abstained and not self.citations:
            raise ValueError("citations must contain at least one item when abstained is False")
        return self

    @model_validator(mode="after")
    def require_low_confidence_when_abstained(self) -> "Answer":
        """An answer that abstains cannot claim medium or high confidence."""
        if self.abstained and self.confidence != "low":
            raise ValueError("confidence must be 'low' when abstained is True")
        return self
