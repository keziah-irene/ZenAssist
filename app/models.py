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
# Number of a '## N. Title' heading, e.g. 2.
SECTION_NUMBER_PATTERN = r"^[0-9]+$"

# Limits question size: caps token cost per request and the size of injection payloads.
MIN_QUESTION_LENGTH = 3
MAX_QUESTION_LENGTH = 1000

MIN_TICKET_SUMMARY_LENGTH = 3
MAX_TICKET_SUMMARY_LENGTH = 500


class Document(BaseModel):
    """A policy document from data/policies, as produced by loader.py."""

    doc_id: NonBlankStr = Field(description="Policy ID, e.g. POL-HR-001")
    title: NonBlankStr
    owner: NonBlankStr
    version: NonBlankStr
    source_file: NonBlankStr = Field(description="File name, e.g. POL-HR-001.md")
    type: Literal["md", "json"]
    char_count: int = Field(ge=0, description="Characters in the document body")


class Clause(BaseModel):
    """A numbered clause such as 2.1, with any wrapped lines joined into one line."""

    number: str = Field(pattern=SECTION_PATTERN, description="Clause number, e.g. 2.1")
    text: NonBlankStr = Field(description="Clause text without its number")


class Section(BaseModel):
    """A '## N. Title' section of a policy body, or the text before the first heading."""

    number: str | None = Field(
        default=None, pattern=SECTION_NUMBER_PATTERN, description="Section number, e.g. 2"
    )
    title: str | None = Field(default=None, description="Heading text without its number")
    text: str = Field(description="Section text: one line per clause or paragraph")
    clauses: list[Clause] = Field(default_factory=list)


class PolicyDocument(Document):
    """A Document with its full body text and parsed sections, for ingestion."""

    body: str = Field(description="Complete document body (Markdown), unchanged")
    sections: list[Section] = Field(default_factory=list)
    category: NonBlankStr | None = Field(
        default=None, description="Optional 'category' front matter field, e.g. HR"
    )


class PolicySection(BaseModel):
    """One numbered clause (e.g. 2.1) of a policy, with its document's metadata attached.

    This is the unit that will be embedded and retrieved, and that answers cite.
    """

    model_config = ConfigDict(extra="forbid")

    section_id: str = Field(description="Unique ID: doc_id#section, e.g. POL-HR-001#2.1")
    doc_id: str = Field(pattern=DOC_ID_PATTERN, description="Policy ID, e.g. POL-HR-001")
    title: NonBlankStr = Field(description="Document title")
    owner: NonBlankStr
    version: NonBlankStr
    category: NonBlankStr = Field(description="Policy category, e.g. HR, IT, FIN, SEC")
    source_file: NonBlankStr
    section: str = Field(pattern=SECTION_PATTERN, description="Clause number, e.g. 2.1")
    heading: str | None = Field(default=None, description="Parent heading, e.g. '2. Sick Leave'")
    text: NonBlankStr = Field(description="Complete clause text, wrapped lines joined")


class Chunk(PolicySection):
    """A piece of a PolicySection sized for embedding, with all of its metadata.

    A short section is one chunk (chunk_id == section_id); a long one is split at
    sentence boundaries into chunks with IDs like POL-HR-001#2.1-1, -2, ...
    """

    chunk_id: str = Field(description="Unique chunk ID, e.g. POL-HR-001#2.1 or POL-HR-001#2.1-2")
    chunk_index: int = Field(ge=1, description="Position of this chunk in its section, from 1")
    chunk_count: int = Field(ge=1, description="Number of chunks the section was split into")


class Question(BaseModel):
    """An employee question."""

    text: Annotated[NonBlankStr, _min_length(MIN_QUESTION_LENGTH), _max_length(MAX_QUESTION_LENGTH)]
    asked_by: NonBlankStr | None = None


class PolicyOwnerArguments(BaseModel):
    """Arguments the model may send to get_policy_owner. Same limits as its JSON schema."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    doc_id: str = Field(pattern=DOC_ID_PATTERN)


class TicketArguments(BaseModel):
    """A proposed ticket: what the model may send to propose_ticket, with the same limits as its
    JSON schema. Frozen, so the ticket created is the one the user was shown.

    Spaces are stripped before the length check, so a summary of only spaces is rejected.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    category: Literal["Finance", "HR", "IT"]
    summary: str = Field(
        min_length=MIN_TICKET_SUMMARY_LENGTH, max_length=MAX_TICKET_SUMMARY_LENGTH
    )


class TicketProposal(TicketArguments):
    """The result of propose_ticket. Nothing has been created yet."""

    status: Literal["waiting for the user to confirm"] = "waiting for the user to confirm"


class PolicyOwner(BaseModel):
    """The team that owns a policy, as returned by the get_policy_owner tool."""

    doc_id: str = Field(pattern=DOC_ID_PATTERN, description="Policy ID, e.g. POL-HR-001")
    title: NonBlankStr
    owner: NonBlankStr = Field(description="Owner team, e.g. HR Operations")
    contact: NonBlankStr = Field(description="Email address of the owner team")


class Ticket(BaseModel):
    """A mock helpdesk ticket, stored as one line of tickets.jsonl."""

    ticket_id: str = Field(pattern=r"^TKT-[0-9A-F]{8}$")
    created_at: str = Field(description="UTC time, e.g. 2026-12-31T09:30:00Z")
    category: Literal["Finance", "HR", "IT"]
    summary: Annotated[
        NonBlankStr, _min_length(MIN_TICKET_SUMMARY_LENGTH), _max_length(MAX_TICKET_SUMMARY_LENGTH)
    ]
    status: Literal["open"] = "open"


class TicketPreview(TicketArguments):
    """The ticket a dry run would have created. It has no ID, because nothing was saved."""

    status: Literal["dry run: not created"] = "dry run: not created"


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
