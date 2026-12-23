"""Unit tests for app.structured_output.

All model calls are mocked: `ask_model` is patched per test, and an autouse
guard makes any accidental real OpenRouter request fail the test.

Coverage:
  1. Invalid JSON responses
  2. Empty or truncated responses
  3. Refusals and repeated invalid responses

Each bad response type is run through the same checks:
  - bad -> valid : exactly one retry, validated Answer returned
  - bad -> bad   : exactly one retry, safe fallback returned, raw text never
                   returned or logged, failure logs contain the question ID
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from unittest.mock import MagicMock, patch

import pytest

import claude_client
from app import structured_output as so
from app.models import Answer, Citation
from claude_client import ClaudeClientError, ModelResponse

QUESTION = "How many annual leave days do I get?"
CONTEXT = "POL-HR-001 1.1 - Employees receive 18 working days of annual leave per calendar year."
QID = "Q-TEST-42"
VALID_PAYLOAD = {"answer": "You get 18 days.", "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}], "confidence": "high"}
VALID_JSON = json.dumps(VALID_PAYLOAD)
EXPECTED_ANSWER = Answer.model_validate(VALID_PAYLOAD)


# --- helpers ------------------------------------------------------------------

@pytest.fixture(autouse=True)
def block_real_api_calls() -> Iterator[None]:
    """Fail loudly if any test reaches the real OpenRouter client."""
    with patch.object(
        claude_client, "build_client", side_effect=AssertionError("real API call attempted")
    ):
        yield


def resp(
    text: str = "",
    finish: str | None = "stop",
    native: str | None = None,
    refusal: str | None = None,
) -> ModelResponse:
    return ModelResponse(
        answer=text,
        input_tokens=10,
        output_tokens=5,
        finish_reason=finish,
        native_finish_reason=native,
        refusal=refusal,
    )


@dataclass
class Run:
    result: Answer
    mock: MagicMock

    @property
    def calls(self) -> int:
        return self.mock.call_count

    def prompt(self, index: int) -> str:
        return str(self.mock.call_args_list[index].args[0])

    def max_tokens(self, index: int) -> int:
        return int(self.mock.call_args_list[index].kwargs["max_tokens"])


def run(*responses: ModelResponse, question_id: str | None = QID) -> Run:
    """Call get_structured_answer with scripted model responses."""
    with patch.object(so, "ask_model", side_effect=list(responses)) as mock:
        result = so.get_structured_answer(QUESTION, CONTEXT, question_id=question_id)
    return Run(result, mock)


@dataclass(frozen=True)
class BadCase:
    response: ModelResponse
    failure: str  # exception class name expected in the logs
    marker: str | None  # unique text inside the raw output that must never leak


def _incomplete(marker: str) -> str:
    return f'{{"answer": "You get 18 working days {marker}'


INVALID_JSON_CASES = {
    "prose": BadCase(resp("Sure! RAW-PROSE You get 18 days."),
                     "StructuredOutputError", "RAW-PROSE"),
    "markdown_fences": BadCase(resp(f"```json\n{json.dumps({**VALID_PAYLOAD, 'answer': 'RAW-FENCE'})}\n```"),
                               "StructuredOutputError", "RAW-FENCE"),
    "trailing_text": BadCase(resp(VALID_JSON + " RAW-TRAILING"),
                             "StructuredOutputError", "RAW-TRAILING"),
    "json_array": BadCase(resp('["RAW-ARRAY"]'), "StructuredOutputError", "RAW-ARRAY"),
    "missing_citations": BadCase(resp('{"answer": "RAW-NOCITE", "confidence": "high"}'),
                                 "StructuredOutputError", "RAW-NOCITE"),
    "bad_confidence": BadCase(
        resp('{"answer": "x", "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}], "confidence": "RAW-CONF"}'),
        "StructuredOutputError", "RAW-CONF"),
    "blank_answer": BadCase(resp('{"answer": "   ", "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}], "confidence": "high"}'),
                            "StructuredOutputError", None),
}

EMPTY_OR_TRUNCATED_CASES = {
    "empty": BadCase(resp(""), "EmptyResponseError", None),
    "whitespace_only": BadCase(resp("  \n\t"), "EmptyResponseError", None),
    "finish_length": BadCase(resp(_incomplete("RAW-LEN"), finish="length"),
                             "TruncatedResponseError", "RAW-LEN"),
    "native_max_tokens": BadCase(resp(_incomplete("RAW-NATIVE"), finish=None, native="max_tokens"),
                                 "TruncatedResponseError", "RAW-NATIVE"),
    "empty_at_token_limit": BadCase(resp("", finish="length", native="max_tokens"),
                                    "TruncatedResponseError", None),
    "incomplete_json_no_signal": BadCase(resp(_incomplete("RAW-CUT")),
                                         "TruncatedResponseError", "RAW-CUT"),
    "cut_mid_array": BadCase(resp('{"answer": "RAW-ARR-CUT", "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}'),
                             "TruncatedResponseError", "RAW-ARR-CUT"),
    "parseable_but_length": BadCase(
        resp(json.dumps({**VALID_PAYLOAD, "answer": "RAW-PARSEABLE"}), finish="length"),
        "TruncatedResponseError", "RAW-PARSEABLE"),
}

REFUSAL_CASES = {
    "refusal_field": BadCase(resp("", refusal="RAW-REFUSAL I can't help with that."),
                             "RefusalError", "RAW-REFUSAL"),
    "content_filter": BadCase(resp("", finish="content_filter"), "RefusalError", None),
    "native_refusal": BadCase(
        resp(json.dumps({**VALID_PAYLOAD, "answer": "RAW-NATREF"}), native="refusal"),
        "RefusalError", "RAW-NATREF"),
    "provider_error": BadCase(resp(VALID_JSON.replace("18", "RAW-ERR"), finish="error"),
                              "StructuredOutputError", "RAW-ERR"),
}

ALL_BAD_CASES = {**INVALID_JSON_CASES, **EMPTY_OR_TRUNCATED_CASES, **REFUSAL_CASES}


def _cases(group: dict[str, BadCase]) -> list[pytest.param]:  # type: ignore[valid-type]
    return [pytest.param(case, id=name) for name, case in group.items()]


# --- first attempt succeeds ----------------------------------------------------

def test_valid_first_response_makes_no_retry() -> None:
    outcome = run(resp(VALID_JSON))
    assert outcome.calls == 1
    assert outcome.result == EXPECTED_ANSWER


def test_valid_abstained_response_is_accepted() -> None:
    payload = {"answer": so.NOT_FOUND_ANSWER, "citations": [], "confidence": "low",
               "abstained": True}
    outcome = run(resp(json.dumps(payload)))
    assert outcome.calls == 1 and outcome.result.abstained is True


def test_first_prompt_has_schema_context_and_question() -> None:
    outcome = run(resp(VALID_JSON))
    kwargs = outcome.mock.call_args.kwargs
    assert json.dumps(Answer.model_json_schema(), indent=2) in kwargs["system_prompt"]
    assert "Return ONLY one JSON object" in kwargs["system_prompt"]
    assert kwargs["temperature"] == 0
    assert f"<context>\n{CONTEXT}\n</context>" in outcome.prompt(0)
    assert f"<question>\n{QUESTION}\n</question>" in outcome.prompt(0)


# --- 1/2/3: bad first response, valid retry -------------------------------------

@pytest.mark.parametrize("case", _cases(ALL_BAD_CASES))
def test_bad_then_valid_retries_exactly_once_and_returns_answer(case: BadCase) -> None:
    outcome = run(case.response, resp(VALID_JSON))
    assert outcome.calls == 2
    assert isinstance(outcome.result, Answer)
    assert outcome.result == EXPECTED_ANSWER


@pytest.mark.parametrize("case", _cases(ALL_BAD_CASES))
def test_retry_prompt_has_reason_and_json_only_instruction(case: BadCase) -> None:
    outcome = run(case.response, resp(VALID_JSON))
    retry = outcome.prompt(1)
    assert "<previous_error>" in retry
    assert "Return ONLY one valid JSON object" in retry
    assert QUESTION in retry and CONTEXT in retry
    if case.marker:
        assert case.marker not in retry, "raw invalid output was echoed into the retry prompt"


# --- 1/2/3: two failures, fallback ------------------------------------------------

@pytest.mark.parametrize("case", _cases(ALL_BAD_CASES))
def test_two_failures_return_safe_fallback(case: BadCase) -> None:
    outcome = run(case.response, case.response)
    assert outcome.calls == 2
    assert outcome.result == so.fallback_answer()
    assert outcome.result.abstained is True
    assert outcome.result.citations == []
    assert outcome.result.confidence == "low"
    assert outcome.result.answer == so.NOT_FOUND_ANSWER


@pytest.mark.parametrize("case", _cases(ALL_BAD_CASES))
def test_raw_invalid_text_is_never_returned(case: BadCase) -> None:
    outcome = run(case.response, case.response)
    returned = outcome.result.model_dump_json()
    assert case.response.answer.strip() == "" or case.response.answer not in returned
    if case.marker:
        assert case.marker not in returned


@pytest.mark.parametrize("case", _cases(ALL_BAD_CASES))
def test_failure_logs_have_question_id_and_reason_but_no_raw_text(
    case: BadCase, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=so.__name__):
        run(case.response, case.response)
    records = [r for r in caplog.records if r.name == so.__name__]
    assert [r.levelno for r in records] == [logging.WARNING, logging.ERROR]
    for record in records:
        message = record.getMessage()
        assert f"question_id={QID}" in message
        assert f"failure={case.failure}" in message
        assert "reason=" in message
        assert QUESTION not in message
        if case.marker:
            assert case.marker not in message


def test_retry_limit_is_never_exceeded() -> None:
    bad = resp("not json")
    with patch.object(so, "ask_model", side_effect=[bad] * 5) as mock:
        result = so.get_structured_answer(QUESTION, CONTEXT, question_id=QID)
    assert mock.call_count == 2
    assert result == so.fallback_answer()


def test_different_failures_on_each_attempt_return_fallback() -> None:
    outcome = run(resp(_incomplete("x"), finish="length"), resp("Sure, here you go"))
    assert outcome.calls == 2
    assert outcome.result == so.fallback_answer()


def test_missing_question_id_is_logged_as_na(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger=so.__name__):
        run(resp(""), resp(""), question_id=None)
    assert all("question_id=n/a" in r.getMessage() for r in caplog.records)


# --- fallback answer ------------------------------------------------------------

def test_fallback_passes_answer_model_validate() -> None:
    fallback = so.fallback_answer()
    revalidated = Answer.model_validate(fallback.model_dump())
    assert revalidated == fallback
    assert Answer.model_validate_json(fallback.model_dump_json()) == fallback


def test_fallback_is_a_fresh_object_each_time() -> None:
    first = so.fallback_answer()
    first.citations.append(Citation(doc_id="POL-HR-001", section="1.1"))
    assert so.fallback_answer().citations == []


# --- token limit on retry ------------------------------------------------------------

@pytest.mark.parametrize("case", _cases(EMPTY_OR_TRUNCATED_CASES))
def test_retry_token_limit(case: BadCase) -> None:
    outcome = run(case.response, resp(VALID_JSON))
    expected = (
        so.DEFAULT_MAX_TOKENS * so.TRUNCATION_TOKEN_MULTIPLIER
        if case.failure == "TruncatedResponseError"
        else so.DEFAULT_MAX_TOKENS
    )
    assert outcome.max_tokens(0) == so.DEFAULT_MAX_TOKENS
    assert outcome.max_tokens(1) == expected


def test_refusal_retry_offers_abstained_json() -> None:
    outcome = run(REFUSAL_CASES["refusal_field"].response, resp(VALID_JSON))
    assert "abstained JSON" in outcome.prompt(1)


# --- not response problems: no retry, no fallback ------------------------------------

def test_api_error_raises_and_is_not_retried() -> None:
    error = ClaudeClientError("OpenRouter API error (HTTP 402): more credits")
    with (
        patch.object(so, "ask_model", side_effect=error) as mock,
        pytest.raises(so.StructuredOutputError, match="Model call failed"),
    ):
        so.get_structured_answer(QUESTION, CONTEXT, question_id=QID)
    assert mock.call_count == 1


@pytest.mark.parametrize("question", ["", "   "])
def test_empty_question_rejected_without_model_call(question: str) -> None:
    with (
        patch.object(so, "ask_model") as mock,
        pytest.raises(so.StructuredOutputError, match="empty"),
    ):
        so.get_structured_answer(question, CONTEXT)
    mock.assert_not_called()


# --- fixed defects D1-D4 ------------------------------------------------------------

def test_d1_model_level_error_is_not_attributed_to_answer_field() -> None:
    with pytest.raises(so.StructuredOutputError) as info:
        so.validate_answer({"answer": "18 days", "confidence": "high"})
    message = str(info.value)
    assert f"{so.WHOLE_ANSWER_LABEL}: " in message
    assert "answer: " not in message.replace(so.WHOLE_ANSWER_LABEL, "")


def test_d1_field_errors_keep_their_field_name() -> None:
    with pytest.raises(so.StructuredOutputError, match="confidence: "):
        so.validate_answer({"answer": "x", "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}], "confidence": "sure"})


@pytest.mark.parametrize("confidence", ["medium", "high"])
def test_d2_abstained_with_confident_answer_is_retried_then_fallback(confidence: str) -> None:
    bad = json.dumps(
        {"answer": "You get 30 days.", "citations": [{"doc_id": "POL-HR-001", "section": "1.1"}],
         "confidence": confidence, "abstained": True}
    )
    outcome = run(resp(bad), resp(bad))
    assert outcome.calls == 2
    assert outcome.result == so.fallback_answer()
    assert "confidence must be 'low' when abstained is True" in outcome.prompt(1)


def test_d2_abstained_low_confidence_with_citation_still_allowed() -> None:
    payload = {"answer": "The policy does not say whether contractors are covered.",
               "citations": [{"doc_id": "POL-HR-002", "section": "1.1"}], "confidence": "low", "abstained": True}
    outcome = run(resp(json.dumps(payload)))
    assert outcome.calls == 1 and [c.doc_id for c in outcome.result.citations] == ["POL-HR-002"]


@pytest.mark.parametrize(
    ("question_id", "expected"),
    [
        ("Q1\nERROR Fake log line", "Q1\\nERROR Fake log line"),
        ("Q2\r\x1b[31m", "Q2\\r\\x1b[31m"),
        ("Q" * 100, "Q" * so.MAX_LOGGED_ID_LENGTH + "..."),
        (None, "n/a"),
        ("", "n/a"),
        ("Q-normal_7", "Q-normal_7"),
    ],
)
def test_d3_safe_log_id(question_id: str | None, expected: str) -> None:
    assert so.safe_log_id(question_id) == expected


def test_d3_newline_in_question_id_cannot_forge_log_lines(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger=so.__name__):
        run(resp(""), resp(""), question_id="Q1\nERROR Fake log line")
    for record in caplog.records:
        message = record.getMessage()
        assert "\n" not in message
        assert "question_id=Q1\\nERROR Fake log line" in message


def test_d4_unknown_field_is_rejected_and_retried() -> None:
    bad = json.dumps({**VALID_PAYLOAD, "internal_note": "RAW-EXTRA"})
    outcome = run(resp(bad), resp(VALID_JSON))
    assert outcome.calls == 2
    assert outcome.result == EXPECTED_ANSWER
    assert "Extra inputs are not permitted" in outcome.prompt(1)
    assert "RAW-EXTRA" not in outcome.prompt(1)


def test_d4_schema_in_prompt_forbids_extra_fields() -> None:
    outcome = run(resp(VALID_JSON))
    assert '"additionalProperties": false' in outcome.mock.call_args.kwargs["system_prompt"]


# --- rule 4: citations carry doc_id and section ------------------------------------

def test_rule4_valid_answer_keeps_doc_id_and_section() -> None:
    outcome = run(resp(VALID_JSON))
    assert outcome.result.citations == [Citation(doc_id="POL-HR-001", section="1.1")]


@pytest.mark.parametrize(
    ("citations", "expected_error"),
    [
        (["POL-HR-001"], "citations.0: "),  # old string form
        ([{"doc_id": "POL-HR-001"}], "citations.0.section: Field required"),
        ([{"doc_id": "POL-HR-001", "section": "Annual Leave"}], "citations.0.section: "),
        ([{"doc_id": "HR-001", "section": "1.1"}], "citations.0.doc_id: "),
    ],
)
def test_rule4_bad_citation_is_retried_then_fallback(
    citations: list[object], expected_error: str
) -> None:
    bad = json.dumps({"answer": "You get 18 days.", "citations": citations, "confidence": "high"})
    outcome = run(resp(bad), resp(bad))
    assert outcome.calls == 2
    assert outcome.result == so.fallback_answer()
    assert expected_error in outcome.prompt(1)


def test_rule4_prompt_asks_for_doc_id_and_section() -> None:
    prompt = so.build_system_prompt()
    assert '{"doc_id": "POL-HR-001", "section": "1.1"}' in prompt
    assert '"$ref": "#/$defs/Citation"' in prompt


# --- prompt caching -----------------------------------------------------------------

def test_structured_output_asks_for_system_prompt_caching() -> None:
    outcome = run(resp(VALID_JSON))
    kwargs = outcome.mock.call_args.kwargs
    assert kwargs["cache_system_prompt"] is True
    assert kwargs["system_prompt"] == so.build_system_prompt()  # instructions unchanged


def test_system_prompt_is_identical_on_every_call() -> None:
    """Caching only helps if the cached prefix never changes between calls."""
    outcome = run(resp("not json"), resp(VALID_JSON))
    prompts = [c.kwargs["system_prompt"] for c in outcome.mock.call_args_list]
    assert prompts[0] == prompts[1]
    assert QUESTION not in prompts[0] and CONTEXT not in prompts[0]
