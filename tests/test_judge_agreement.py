"""Tests for eval/judge_agreement.py, with made-up verdicts and labels."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import judge_agreement as ja
from faithfulness_eval import Verdict

SOURCE = "POL-HR-001 1.1"


def make_records(unfaithful: tuple[str, ...] = ()) -> list[ja.Record]:
    return [
        ja.Record(
            question_id=qid, question=f"Question {qid}?", split="dev", answer=f"Answer {qid}.",
            citations=[SOURCE], judged_by="m",
            verdict=Verdict(
                question_id=qid, faithful=qid not in unfaithful,
                unsupported_claims=["SECRET"] if qid in unfaithful else [], reason="JUDGE-REASON",
            ),
        )
        for qid in ja.SELECTED_IDS
    ]


def label(sheet: str, not_faithful: tuple[str, ...] = ()) -> str:
    """Fill in every label, as a person would."""
    head, *entries = sheet.split("\n## ")
    filled = [
        entry.replace(
            "Human label:**",
            f"Human label:** {'Not faithful' if entry.split()[0] in not_faithful else 'faithful'}",
        )
        for entry in entries
    ]
    return "\n## ".join([head, *filled])


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(ja, "REFERENCE_PATH", tmp_path / "r.json")
    monkeypatch.setattr(ja, "SHEET_PATH", tmp_path / "labels.md")
    monkeypatch.setattr(ja, "REPORT_PATH", tmp_path / "report.md")
    monkeypatch.setattr(ja, "ERROR_RESULTS_PATH", tmp_path / "errors.json")
    monkeypatch.setattr(ja, "ERROR_SHEET_PATH", tmp_path / "error_labels.md")
    monkeypatch.setattr(ja, "DEFAULT_DELAY_SECONDS", 0)
    data = [r.model_dump() for r in make_records(unfaithful=("Q7",))]
    data += [
        {"question_id": q, "question": f"{q}?", "split": "dev", "answer": "x", "context": "ctx"}
        for q in ("Q5", "Q15", "Q10")
    ]
    (tmp_path / "r.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path


def test_sheet_has_10_answers_and_hides_the_verdicts() -> None:
    sheet = ja.build_sheet(make_records(("Q7",)), {SOURCE: "18 days."}, "t")
    assert sheet.count("\n## Q") == len(set(ja.SELECTED_IDS)) == 10
    assert f"**Policy {SOURCE}:** 18 days." in sheet
    assert "SECRET" not in sheet and "JUDGE-REASON" not in sheet


def test_full_flow_reports_agreement(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ja.main(["--create"])
    (folder / "error_labels.md").unlink()  # set 2 is optional
    sheet = folder / "labels.md"
    sheet.write_text(label(sheet.read_text("utf-8"), ("Q7", "Q9")), encoding="utf-8")
    ja.main([])
    report = (folder / "report.md").read_text("utf-8")
    assert "**Agreement on ZenAssist answers:** 9 of 10 (90%)" in report and "kappa:** 0.62" in report
    assert "| **Human: faithful** | 8 | 0 |" in report
    assert "| **Human: not faithful** | 1 | 1 |" in report
    assert "caught 1 of the 2" in report and "answers: 9 of 10" in capsys.readouterr().out


def test_all_faithful_says_what_it_cannot_show() -> None:
    records = make_records()
    items = ja.compare(label(ja.build_sheet(records, {SOURCE: "x"}, "t")), records)
    report = ja.build_report(items, [])
    assert "10 of 10 (100%)" in report and "not defined" in report
    assert "always says faithful would score the same" in report


def test_labels_are_never_overwritten(folder: Path) -> None:
    (folder / "labels.md").write_text("my labels", encoding="utf-8")
    ja.main(["--create"])
    assert (folder / "labels.md").read_text("utf-8") == "my labels"


def test_blank_labels_give_no_result(folder: Path) -> None:
    ja.main(["--create"])
    with pytest.raises(SystemExit) as stop:
        ja.main([])
    assert "Q28: label must be" in str(stop.value) and "run with --judge" in str(stop.value)
    assert not (folder / "report.md").exists()


def test_changed_answer_or_missing_entry_is_rejected() -> None:
    records = make_records()
    sheet = label(ja.build_sheet(records, {SOURCE: "x"}, "t"))
    with pytest.raises(ja.LabelError, match="Q3: the answer changed"):
        ja.compare(sheet.replace("Answer Q3.", "Other."), records)
    with pytest.raises(ja.LabelError, match="Q28: entry missing"):
        ja.compare(sheet.replace("## Q28", "## X"), records)


def test_unfaithful_means_not_faithful() -> None:
    records = make_records()
    sheet = label(ja.build_sheet(records, {SOURCE: "x"}, "t"), ("Q3",))
    items = ja.compare(sheet.replace("Not faithful", "unfaithful"), records)
    assert [i.record.question_id for i in items if not i.human] == ["Q3"]


def test_unjudged_answer_is_rejected(folder: Path) -> None:
    data = json.loads((folder / "r.json").read_text("utf-8"))
    data[0]["verdict"] = None
    (folder / "r.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit, match="No verdict for Q3"):
        ja.main([])


def judge_missing(*missed: str):  # type: ignore[no-untyped-def]
    """A stand-in for judge_record that calls every answer unfaithful except `missed`."""

    def judge(record: ja.Record, template: str, run: ja.EvalRun) -> ja.Record:
        if record.verdict:
            return record
        faithful = record.question_id in missed
        verdict = Verdict(
            question_id=record.question_id, faithful=faithful,
            unsupported_claims=[] if faithful else ["claim"], reason="r",
        )
        return record.model_copy(update={"verdict": verdict, "judged_by": run.primary})

    return judge


def test_altered_answers_use_the_original_context_and_cited_sections() -> None:
    records = ja.load_error_records(ja.REFERENCE_PATH)
    assert len(records) == 5
    for record in records:
        assert record.citations and record.verdict is None
        for source in record.citations:
            assert f"{source} - " in record.context and f"[{source}]" in record.answer


def test_both_sets_are_compared(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ja, "judge_record", judge_missing("A2"))
    ja.main(["--create"])
    ja.main(["--judge"])
    errors = json.loads((folder / "errors.json").read_text("utf-8"))
    assert {r["judged_by"] for r in errors} == {"m"}  # the model that judged set 1

    first, second = folder / "labels.md", folder / "error_labels.md"
    assert "mistake" not in second.read_text("utf-8").casefold()
    first.write_text(label(first.read_text("utf-8"), ("Q7",)), encoding="utf-8")
    ids = ("A1", "A2", "A3", "A4", "A5")
    second.write_text(label(second.read_text("utf-8"), ids), encoding="utf-8")
    ja.main([])
    report = (folder / "report.md").read_text("utf-8")
    assert "ZenAssist answers:** 10 of 10 (100%)" in report
    assert "deliberate mistake:** 4 of 5 (80%)" in report
    assert "on all:** 14 of 15 (93%)" in report and "caught 5 of the 6" in report


def test_judging_again_keeps_saved_verdicts(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ja, "judge_record", judge_missing())
    ja.main(["--judge"])
    saved = (folder / "errors.json").read_text("utf-8")
    monkeypatch.setattr(ja, "judge_record", judge_missing("A1", "A2", "A3", "A4", "A5"))
    ja.main(["--judge"])
    assert (folder / "errors.json").read_text("utf-8") == saved


def test_failed_judging_exits_1(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def offline(record: ja.Record, template: str, run: ja.EvalRun) -> ja.Record:
        calls.append(record.question_id)
        run.stop_reason = "no connection"
        return record.model_copy(update={"error": "judge: offline"})

    monkeypatch.setattr(ja, "judge_record", offline)
    with pytest.raises(SystemExit) as stop:
        ja.main(["--judge"])
    assert stop.value.code == 1 and calls == ["A1"]


def test_saved_human_labels_still_match_their_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real reference: all 10 + 5 labels are filled in and belong to the frozen answers."""
    monkeypatch.setattr(ja, "REPORT_PATH", tmp_path / "report.md")
    ja.main([])
    assert (tmp_path / "report.md").read_text("utf-8") == (
        ja.ROOT / "docs" / "judge_agreement.md"
    ).read_text("utf-8")
