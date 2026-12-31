"""Tests for eval/rejudge_v2.py and the v2 judge prompt. The judge is replaced; no network."""

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import faithfulness_eval as fe
import rejudge_v2 as rj

from claude_client import ClaudeClientError, ModelResponse


def test_v2_is_v1_plus_one_rule() -> None:
    v1 = fe.PROMPT_PATH.with_name("judge_faithfulness_v1.txt").read_text("utf-8").splitlines()
    v2 = rj.PROMPT_PATH.read_text("utf-8").splitlines()
    added = [line for line in v2 if line not in v1]
    assert len(added) == 1 and "does not mention, say or specify" in added[0]
    assert [line for line in v2 if line in v1] == v1


def test_controls_fit_the_sections_the_judge_sees() -> None:
    controls, expected = rj.load_controls(rj.parse_records(fe.JSON_PATH.read_text("utf-8")))
    assert len(controls) == 10
    assert [i for i, faithful in expected.items() if faithful] == ["N1", "N2"]
    for record in controls:
        assert record.verdict is None
        assert all(f"{citation} - " in record.context for citation in record.citations)
    n4 = next(record for record in controls if record.question_id == "N4")
    assert "POL-HR-001 4.1 - " in n4.context  # the section that makes its claim false


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A judge that rejects the controls it should reject and accepts everything else."""
    asked: list[str] = []
    _, expected = rj.load_controls(rj.parse_records(fe.JSON_PATH.read_text("utf-8")))

    def ask(prompt: str, **_: Any) -> ModelResponse:
        question_id = re.findall(r"<question_id>(.*?)</question_id>", prompt)[-1]
        asked.append(question_id)
        good = expected.get(question_id, True)
        verdict = {
            "question_id": question_id, "faithful": good,
            "unsupported_claims": [] if good else ["x"], "reason": "r",
        }
        status = "SUPPORTED" if good else "UNSUPPORTED"
        text = (
            f'<claim_check>\n1. "x" | S | {status} | "y"\n</claim_check>\n'
            f"<verdict>{json.dumps(verdict)}</verdict>"
        )
        return ModelResponse(text, 1, 1, finish_reason="stop", model="judge")

    monkeypatch.setenv("CAPABLE_MODEL", "judge")
    monkeypatch.setattr(fe, "ask_model", ask)
    monkeypatch.setattr(fe.EvalRun, "wait", lambda self: None)
    monkeypatch.setattr(rj, "RESULTS_PATH", tmp_path / "r.json")
    monkeypatch.setattr(rj, "REPORT_PATH", tmp_path / "r.md")
    return asked


def test_all_sets_are_judged_once_and_reused(calls: list[str], tmp_path: Path) -> None:
    v1_results = fe.JSON_PATH.read_bytes()
    rj.main()
    report = (tmp_path / "r.md").read_text("utf-8")
    assert len(calls) == 70
    assert "Controls: 10 of 10 correct" in report
    assert "| Before the fixes (30) | 30 | 0 | 30 | 0 |" in report
    assert fe.JSON_PATH.read_bytes() == v1_results
    rj.main()
    assert len(calls) == 70


def test_missed_mistake_is_reported(calls: list[str]) -> None:
    controls, expected = rj.load_controls(rj.parse_records(fe.JSON_PATH.read_text("utf-8")))
    good = fe.Verdict(question_id="A1", faithful=True, unsupported_claims=[], reason="r")
    wrong = [controls[0].model_copy(update={"verdict": good})]
    report = rj.build_report(
        {"controls": [], "before": [], "after": []},
        {"controls": wrong, "before": [], "after": []}, expected, "judge",
    )
    assert "0 of 1 correct" in report and "| A1 | unfaithful | not run | faithful | **NO** |" in report


def test_daily_limit_keeps_progress(
    calls: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ask = fe.ask_model

    def limited(prompt: str, **kwargs: Any) -> ModelResponse:
        if len(calls) == 12:
            raise ClaudeClientError("quota", status_code=429, daily_quota=True)
        return ask(prompt, **kwargs)

    monkeypatch.setattr(fe, "ask_model", limited)
    with pytest.raises(SystemExit, match="58 not judged yet. Stopped: daily free-model quota"):
        rj.main()
    assert len(json.loads((tmp_path / "r.json").read_text("utf-8"))) == 12
    assert not (tmp_path / "r.md").exists()
