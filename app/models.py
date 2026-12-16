"""Pydantic models for ZenAssist documents, questions and answers."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator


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


NonBlankStr = Annotated[str, AfterValidator(_reject_blank)]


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

    text: Annotated[NonBlankStr, _min_length(3)]
    asked_by: NonBlankStr | None = None


class Answer(BaseModel):
    """An answer to a question, with supporting policy citations."""

    answer: NonBlankStr
    citations: list[NonBlankStr] = Field(
        default_factory=list, description="doc_ids of the policies used"
    )
    confidence: Literal["low", "medium", "high"]
    abstained: bool = False

    @model_validator(mode="after")
    def require_citations_unless_abstained(self) -> "Answer":
        """An answer that does not abstain must cite at least one policy."""
        if not self.abstained and not self.citations:
            raise ValueError("citations must contain at least one item when abstained is False")
        return self
