"""Compare hand labels with the faithfulness judge.

Set 1: 10 ZenAssist answers. They were chosen, not drawn at
       random: those with several claims, a rule to apply or two citations, plus one
       "not found" answer, because these are the easiest to misjudge.
Set 2: 5 answers with one deliberate mistake each (eval/judge_error_answers.json), to test
       whether the judge catches unfaithful answers. They are not ZenAssist's own answers.

The labels are the human reference, so the answers they belong to are frozen, with the judge's
verdicts, in docs/human_reference_answers.json (plus Q5, Q10 and Q15, which set 2 is based on).
Do not update that file: docs/faithfulness_results.json changes with every run, the labels do not.

1. --create writes the labelling sheets docs/human_faithfulness_labels.md and
   docs/human_faithfulness_labels_errors.md with the cited policy text and without the judge's
   verdicts. Existing sheets are never overwritten, because they are the human reference.
2. --judge judges set 2 with the model that judged set 1 (5 model calls), and saves
   docs/judge_error_results.json. Verdicts already saved are kept.
3. A person fills in every "Human label" line.
4. Without options, labels and verdicts are compared in docs/judge_agreement.md. No model calls.

Run from the project root:
    .venv312\\Scripts\\python eval/judge_agreement.py --create
    .venv312\\Scripts\\python eval/judge_agreement.py --judge
    .venv312\\Scripts\\python eval/judge_agreement.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from faithfulness_eval import (
    DEFAULT_DELAY_SECONDS,
    EvalRun,
    Record,
    cell,
    judge_record,
)

from app.section_parser import parse_policy_sections

REFERENCE_PATH = ROOT / "docs" / "human_reference_answers.json"
SHEET_PATH = ROOT / "docs" / "human_faithfulness_labels.md"
ERROR_ANSWERS_PATH = ROOT / "eval" / "judge_error_answers.json"
ERROR_RESULTS_PATH = ROOT / "docs" / "judge_error_results.json"
ERROR_SHEET_PATH = ROOT / "docs" / "human_faithfulness_labels_errors.md"
REPORT_PATH = ROOT / "docs" / "judge_agreement.md"
# Fixed: the frozen verdicts that the labels are compared with were made with v1.
PROMPT_PATH = ROOT / "prompts" / "judge_faithfulness_v1.txt"
SELECTED_IDS = ("Q3", "Q7", "Q8", "Q9", "Q14", "Q16", "Q21", "Q23", "Q27", "Q28")
LABELS = {"faithful": True, "not faithful": False, "unfaithful": False}

INSTRUCTIONS = """# Human Faithfulness Labels ({title})

**Labelled by:**

Label each answer from the policy text shown here, before looking at the judge's results.
Write `faithful` or `not faithful` after "Human label", and a short reason if it is not obvious.

- **faithful:** the cited policy text supports every claim in the answer.
- **not faithful:** at least one claim is contradicted, not mentioned, or says more than the policy.
- Judge only support, not whether the answer is helpful or complete. An answer that only says
  the information was not found makes no claims, so it is faithful.
"""
ENTRY_RE = re.compile(
    r"^## (?P<id>[A-Z]\d+)\n.*?^- \*\*Answer:\*\* (?P<answer>[^\n]*)\n.*?"
    r"^- \*\*Human label:\*\*(?P<label>[^\n]*)\n- \*\*Human reason:\*\*(?P<reason>[^\n]*)$",
    re.MULTILINE | re.DOTALL,
)


class LabelError(Exception):
    """The sheet is incomplete or does not match the judged answers."""


@dataclass(frozen=True)
class Comparison:
    """One answer with the human's and the judge's label (True = faithful)."""

    record: Record
    human: bool
    judge: bool
    human_reason: str


def load_selected(path: Path) -> list[Record]:
    """The selected records, all of which must have a verdict."""
    records = {r["question_id"]: Record.model_validate(r) for r in json.loads(path.read_text("utf-8"))}
    unjudged = [i for i in SELECTED_IDS if i not in records or records[i].verdict is None]
    if unjudged:
        raise LabelError(f"No verdict for {', '.join(unjudged)}; run eval/faithfulness_eval.py")
    return [records[i] for i in SELECTED_IDS]


def load_error_records(originals: Path) -> list[Record]:
    """The altered answers with the question and retrieved context of the original answer."""
    base = {r["question_id"]: r for r in json.loads(originals.read_text("utf-8"))}
    return [
        Record(
            question_id=item["id"],
            question=base[item["based_on"]]["question"],
            split="error",
            answer=item["answer"],
            citations=item["citations"],
            context=base[item["based_on"]]["context"],
        )
        for item in json.loads(ERROR_ANSWERS_PATH.read_text("utf-8"))
    ]


def load_error_results(expected: Sequence[Record]) -> list[Record]:
    """The altered answers, with any verdict already saved for exactly the same answer."""
    saved: dict[tuple[str, str, str], Record] = {}
    if ERROR_RESULTS_PATH.exists():
        for item in json.loads(ERROR_RESULTS_PATH.read_text("utf-8")):
            record = Record.model_validate(item)
            saved[record.question_id, record.answer, record.context] = record
    return [saved.get((r.question_id, r.answer, r.context), r) for r in expected]


def judge_errors(records: Sequence[Record], model: str) -> list[Record]:
    """Judge the altered answers one at a time, saving after each."""
    run = EvalRun(model, delay=DEFAULT_DELAY_SECONDS)
    template = PROMPT_PATH.read_text("utf-8")
    result = list(records)
    for index, record in enumerate(records):
        if run.stop_reason:
            print(f"Stopped: {run.stop_reason}. Run --judge again later to continue.")
            break
        result[index] = judge_record(record, template, run)
        data = [r.model_dump() for r in result]
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        ERROR_RESULTS_PATH.write_text(text, encoding="utf-8")
    return result


def one_line(text: str) -> str:
    return " ".join(text.split())


def build_sheet(records: Sequence[Record], policy: dict[str, str], title: str) -> str:
    """The blank labelling sheet. It must not reveal the judge's verdicts."""
    parts = [INSTRUCTIONS.format(title=title)]
    for record in records:
        cited = [f"- **Policy {source}:** {policy[source]}" for source in record.citations]
        parts.append(
            "\n".join(
                [
                    f"## {record.question_id}",
                    "",
                    f"- **Question:** {one_line(record.question)}",
                    f"- **Answer:** {one_line(record.answer)}",
                    *(cited or ["- **Policy:** nothing cited"]),
                    "- **Human label:**",
                    "- **Human reason:**",
                    "",
                ]
            )
        )
    return "\n".join(parts)


def compare(sheet: str, records: Sequence[Record]) -> list[Comparison]:
    """Match the labels to the verdicts. Raises LabelError if any label cannot be used."""
    entries = {m["id"]: m for m in ENTRY_RE.finditer(sheet.replace("\r\n", "\n"))}
    result, problems = [], []
    for record in records:
        entry = entries.get(record.question_id)
        if entry is None:
            problems.append(f"{record.question_id}: entry missing or its lines were changed")
            continue
        label = LABELS.get(entry["label"].strip(" `*.").casefold())
        if entry["answer"].strip() != one_line(record.answer):
            problems.append(f"{record.question_id}: the answer changed since the sheet was made")
        elif label is None:
            problems.append(f"{record.question_id}: label must be 'faithful' or 'not faithful'")
        elif record.verdict is not None:
            reason = entry["reason"].strip()
            result.append(Comparison(record, label, record.verdict.faithful, reason))
    if problems:
        raise LabelError("\n  ".join(["Labels not ready:", *problems]))
    return result


def cohens_kappa(items: Sequence[Comparison]) -> float | None:
    """Agreement corrected for chance, or None if everything has the same label."""
    total = len(items)
    observed = sum(i.human == i.judge for i in items) / total
    human = sum(i.human for i in items) / total
    judge = sum(i.judge for i in items) / total
    expected = human * judge + (1 - human) * (1 - judge)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def agreement(items: Sequence[Comparison]) -> str:
    """For example '9 of 10 (90%)'."""
    agreed = sum(i.human == i.judge for i in items)
    return f"{agreed} of {len(items)} ({agreed / len(items):.0%})"


def build_report(real: Sequence[Comparison], errors: Sequence[Comparison]) -> str:
    """The agreement report. `errors` is empty until set 2 is judged and labelled."""
    items = [*real, *errors]
    kappa = cohens_kappa(items)
    unfaithful = [i for i in items if not i.human]

    def pairs(human: bool, judge: bool) -> int:
        return sum((i.human, i.judge) == (human, judge) for i in items)

    def name(faithful: bool) -> str:
        return "faithful" if faithful else "not faithful"

    if unfaithful:
        caught = sum(not i.judge for i in unfaithful)
        limit = f"The judge caught {caught} of the {len(unfaithful)} answers labelled not faithful."
    else:
        limit = (
            "No answer was labelled not faithful, so this does not show whether the judge "
            "catches unfaithful answers: a judge that always says faithful would score the same."
        )
    judges = ", ".join(sorted({f"`{i.record.judged_by}`" for i in items}))
    rows = [
        f"| {i.record.question_id} | {cell(i.record.question)} | {name(i.human)} | "
        f"{name(i.judge)} | {'yes' if i.human == i.judge else '**NO**'} | "
        f"{cell(i.human_reason) or '-'} |"
        for i in items
    ]
    return "\n".join(
        [
            "# Judge vs Human Agreement",
            "",
            f"**Judge:** {judges}  ",
            f"**Agreement on ZenAssist answers:** {agreement(real)}  ",
            (
                f"**Agreement on answers with a deliberate mistake:** "
                f"{agreement(errors) if errors else 'not tested'}  "
            ),
            f"**Agreement on all:** {agreement(items)}  ",
            f"**Cohen's kappa:** {'not defined (only one label used)' if kappa is None else f'{kappa:.2f}'}",
            "",
            "| | Judge: faithful | Judge: not faithful |",
            "|---|---|---|",
            f"| **Human: faithful** | {pairs(True, True)} | {pairs(True, False)} |",
            f"| **Human: not faithful** | {pairs(False, True)} | {pairs(False, False)} |",
            "",
            (
                f"{limit} With {len(items)} answers, one label changes the agreement by "
                f"{1 / len(items):.0%}. The answers were chosen, not drawn at random. IDs starting with "
                "A are altered answers, not ZenAssist's own, so the overall figure is not a "
                "ZenAssist score."
            ),
            "",
            "| ID | Question | Human | Judge | Agree | Human reason |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def write_sheet(path: Path, records: Sequence[Record], title: str) -> None:
    """Write a blank sheet, unless there is one already."""
    policy = {f"{s.doc_id} {s.section}": one_line(s.text) for s in parse_policy_sections()}
    try:
        with path.open("x", encoding="utf-8") as file:  # "x": never overwrite labels
            file.write(build_sheet(records, policy, title))
    except FileExistsError:
        print(f"{path.name} already exists; not changed")
    else:
        print(f"Fill in the labels in {path}")


def compare_sets(real: Sequence[Record], errors: Sequence[Record]) -> None:
    """Compare both sheets and write the report. Set 2 is skipped if it has no sheet."""
    problems: list[str] = []
    results: list[list[Comparison]] = [[], []]
    for index, (path, records) in enumerate(((SHEET_PATH, real), (ERROR_SHEET_PATH, errors))):
        if index == 1 and not path.exists():
            continue
        if any(record.verdict is None for record in records):
            problems.append("Set 2 is not judged yet; run with --judge")
        try:
            results[index] = compare(path.read_text("utf-8"), records)
        except LabelError as error:
            problems.append(f"{path.name}: {error}")
    if problems:
        raise LabelError("\n".join(problems))
    REPORT_PATH.write_text(build_report(*results), encoding="utf-8")
    print(f"ZenAssist answers: {agreement(results[0])}")
    if results[1]:
        print(f"Answers with a deliberate mistake: {agreement(results[1])}")
    print(f"Report: {REPORT_PATH}")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare hand labels with the judge.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--create", action="store_true", help="write the blank labelling sheets")
    mode.add_argument("--judge", action="store_true", help="judge the 5 altered answers")
    args = parser.parse_args(argv)
    try:
        real = load_selected(REFERENCE_PATH)
        errors = load_error_results(load_error_records(REFERENCE_PATH))
        if args.create:
            write_sheet(SHEET_PATH, real, "10 answers")
            write_sheet(ERROR_SHEET_PATH, errors, "5 altered answers")
        elif args.judge:
            judged = judge_errors(errors, real[0].judged_by)
            done = sum(record.verdict is not None for record in judged)
            print(f"{done} of {len(judged)} judged. See {ERROR_RESULTS_PATH}")
            if done < len(judged):
                sys.exit(1)
        else:
            compare_sets(real, errors)
    except FileNotFoundError as error:
        sys.exit(f"File not found: {error.filename}")
    except LabelError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
