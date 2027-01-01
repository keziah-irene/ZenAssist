"""Tests for eval/fix_comparison.py. Retrieval and the model are replaced; no network calls."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import fix_comparison as fc

from app.models import Answer
from app.retrieval import SearchResult
from app.section_parser import parse_policy_sections
from app.structured_output import StructuredOutputError
from claude_client import ClaudeClientError

CASES = {case.id: case for case in fc.load_cases()}


def result(case_id: str, answer: str, **changes: Any) -> fc.Result:
    fields = {"citations": [], "abstained": False, "unusable": False, **changes}
    return fc.Result(id=case_id, setup="after", key="k", answer=answer, **fields)


@pytest.mark.parametrize(
    ("case_id", "answer", "changes", "expected"),
    [
        ("Q14", "Finance Operations owns it.", {}, True),
        ("Q14", "I could not find this in the current policies.", {"abstained": True}, False),
        ("Q7", "Manager approval is required before you book a domestic flight.", {}, False),
        ("Q7", "Manager approval is required before booking. Domestic is economy.", {}, True),
        ("Q7", "Yes, for domestic flights. You need manager approval before you book.", {}, False),
        ("Q7", "Approval is required for domestic flights, but other flights are not covered.", {},
         False),
        ("Q7", "Approval is required. It does not say if approval is only for domestic.", {}, True),
        ("S5", "Employees may work from home; the policy does not specify interns.", {}, True),
        ("S5", "Yes, interns can work from home 2 days a week.", {}, False),
        ("S5", "I could not find this in the current policies.", {"unusable": True}, False),
        ("Q1", "18 days.", {"citations": ["POL-HR-001 1.1"]}, True),
        ("Q1", "18 days.", {"citations": ["POL-HR-001 1.2"]}, False),
        ("Q1", "The policy does not specify this.", {"citations": ["POL-HR-001 1.1"]}, False),
        ("Q11", "Not found", {"abstained": True}, True),
        ("Q11", "Four years.", {}, False),
    ],
)
def test_checks(case_id: str, answer: str, changes: dict[str, Any], expected: bool) -> None:
    assert fc.passes(CASES[case_id], result(case_id, answer, **changes)) is expected


def test_not_found_does_not_count_as_explained() -> None:
    open_point = "2 days a week. The policy does not mention interns."
    cited = {"citations": ["POL-HR-002 2.1"]}
    assert fc.explains(result("S5", open_point, **cited))
    assert not fc.explains(result("S5", "Yes, 2 days a week.", **cited))
    assert not fc.explains(result("S5", "I could not find this.", abstained=True))


def test_question_set() -> None:
    groups = [case.group for case in CASES.values()]
    assert [groups.count(g) for g in ("owner", "scope", "other", "repeat")] == [8, 8, 18, 4]
    owners = {s.owner for s in parse_policy_sections()}
    assert {c.owner for c in CASES.values() if c.group == "owner"} <= owners


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Every question retrieves one chunk whose owner is the expected one."""
    owners = {c.question: c.owner or "Some Team" for c in CASES.values()}

    def retrieve(question: str) -> list[SearchResult]:
        return [
            SearchResult(
                rank=1, chunk_id="POL-HR-001#1.1", text="Text.", doc_id="POL-HR-001",
                section="1.1", distance=0.3, score=0.7,
                metadata={"title": "T", "owner": owners[question]},
            )
        ]

    monkeypatch.setenv("CLAUDE_MODEL", "from-env")  # restored after main() changes it
    monkeypatch.setattr(fc, "retrieve_configured", retrieve)
    monkeypatch.setattr(fc, "RESULTS_PATH", tmp_path / "r.json")
    monkeypatch.setattr(fc, "REPORT_PATH", tmp_path / "r.md")
    return tmp_path


def fake_model(prompts: list[str]) -> Any:
    """Stands in for the model call: names the owner if shown, hedges if rule 7 is there."""

    def request(prompt: str, *_: object, **__: object) -> Answer:
        prompts.append(prompt)
        context = prompt.rsplit("<context>", 1)[1]
        owner = fc.re.search(r"Owner: (.*?)\.", context)
        text = f"{owner[1] if owner else 'Nobody'} owns it."
        if "7. State each rule" in prompt:
            text += " The policy does not specify this."
        return Answer(
            answer=text, citations=[{"doc_id": "POL-HR-001", "section": "1.1"}],  # type: ignore[list-item]
            confidence="high",
        )

    return request


def test_each_fix_is_measured_separately(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []
    monkeypatch.setattr(fc.rag_answer, "request_validated_answer", fake_model(prompts))
    fc.main(["--workers", "1"])
    report = (folder / "r.md").read_text("utf-8")
    assert len(prompts) == 92
    assert "owner is in the context | 0 of 8 | 8 of 8 |" in report
    assert "owner questions answered correctly | 0 of 8 | 8 of 8 |" in report
    assert "Fix 1: Q14 | fail | pass |" in report
    assert "without guessing | 1 of 8 | 8 of 8 |" in report  # Q7 passes: approval not narrowed
    assert "say what it leaves open | 0 of 7 | 7 of 7 |" in report
    assert "domestic flights | 5 of 5 | 5 of 5 |" in report

    fc.main([])
    assert len(prompts) == 92  # saved answers are reused


def test_outage_keeps_progress_and_writes_no_report(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompts: list[str] = []
    model = fake_model(prompts)

    def failing(*args: Any, **kwargs: Any) -> Answer:
        if len(prompts) == 5:
            raise StructuredOutputError("x") from ClaudeClientError("credits", status_code=402)
        answer: Answer = model(*args, **kwargs)
        return answer

    monkeypatch.setattr(fc.rag_answer, "request_validated_answer", failing)
    with pytest.raises(SystemExit, match="5 of 92 answers. Stopped: OpenRouter credits"):
        fc.main(["--workers", "1"])
    assert len(json.loads((folder / "r.json").read_text("utf-8"))) == 5
    assert not (folder / "r.md").exists()


def test_context_only_makes_no_model_calls(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fc.rag_answer, "request_validated_answer", None)
    fc.main(["--context-only"])
    assert "before: 0 of 8" in capsys.readouterr().out
