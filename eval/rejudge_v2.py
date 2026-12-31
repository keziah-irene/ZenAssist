"""Judge the old and new answers again with prompts/judge_faithfulness_v2.txt.

v2 is v1 plus one rule: how to check "the policy does not mention ..." statements.
Three sets are judged, all by the same model (CAPABLE_MODEL, no fallback):
    controls  10 answers with a known verdict, first, to check that v2 still finds mistakes
    after     the current 30 answers (docs/faithfulness_results.json)
    before    the 30 answers from before the fixes (from git)

The v1 results are not changed. Progress is saved to docs/judge_v2_results.json; run again to
continue. That is 70 requests, and free models allow 50 a day on accounts under 10 credits.

Run from the project root:
    .venv312\\Scripts\\python eval/rejudge_v2.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from faithfulness_before_after import load_before, parse_records
from faithfulness_eval import (
    JSON_PATH,
    JUDGE_MODEL_ENV,
    EvalRun,
    Record,
    cell,
    judge_record,
)
from judge_agreement import ERROR_ANSWERS_PATH, ERROR_RESULTS_PATH

PROMPT_PATH = ROOT / "prompts" / "judge_faithfulness_v2.txt"
CONTROLS_PATH = ROOT / "eval" / "judge_absence_controls.json"
RESULTS_PATH = ROOT / "docs" / "judge_v2_results.json"
REPORT_PATH = ROOT / "docs" / "judge_v2_comparison.md"

Sets = dict[str, list[Record]]


def unjudged(record: Record) -> Record:
    return record.model_copy(
        update={
            "claim_check": "", "verdict": None, "judged_by": "", "primary_judge": "", "error": None
        }
    )


def load_controls(answers: Sequence[Record]) -> tuple[list[Record], dict[str, bool]]:
    """The planted-mistake answers and the 'does not mention' controls, with known verdicts."""
    originals = {record.question_id: record for record in answers}
    items = [
        *json.loads(ERROR_ANSWERS_PATH.read_text("utf-8")),
        *json.loads(CONTROLS_PATH.read_text("utf-8")),
    ]
    records = [
        unjudged(originals[item["based_on"]]).model_copy(
            update={
                "question_id": item["id"], "split": "control", "answer": item["answer"],
                "citations": item["citations"], "abstained": False,
            }
        )
        for item in items
    ]
    return records, {item["id"]: item.get("faithful", False) for item in items}


def run_key(record: Record, model: str, template: str) -> str:
    """Changes if the judge, the prompt or anything the judge sees changes."""
    parts = [
        model, template, record.question_id, record.question, record.context, record.answer,
        *record.citations,
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


def judge_sets(sets: Sets, template: str, run: EvalRun) -> Sets:
    """Judge every record, reusing saved verdicts and saving after each new one."""
    saved: dict[str, dict[str, object]] = {}
    if RESULTS_PATH.exists():
        saved = json.loads(RESULTS_PATH.read_text("utf-8"))
    judged: Sets = {}
    for name, records in sets.items():
        judged[name] = []
        for record in records:
            key = f"{name}:{run_key(record, run.primary, template)}"
            if key in saved:
                judged[name].append(Record.model_validate(saved[key]))
                continue
            if run.stop_reason is None:
                record = judge_record(unjudged(record), template, run)
                if record.verdict:
                    saved[key] = record.model_dump()
                    text = json.dumps(saved, indent=2, ensure_ascii=False) + "\n"
                    RESULTS_PATH.write_text(text, encoding="utf-8")
                elif record.error:
                    print(f"{name} {record.question_id}: {record.error}")
            else:
                record = unjudged(record)
            judged[name].append(record)
        done = sum(record.verdict is not None for record in judged[name])
        print(f"{name}: {done} of {len(records)} judged")
    return judged


def score(records: Sequence[Record]) -> str:
    """'faithful | unfaithful' cells."""
    statuses = [record.status for record in records]
    return f"{statuses.count('faithful')} | {statuses.count('unfaithful')}"


def rejected(record: Record) -> str:
    claims = record.verdict.unsupported_claims if record.verdict else []
    return cell("; ".join(claims)) or "none"


def build_report(v1: Sets, v2: Sets, expected: dict[str, bool], model: str) -> str:
    """v1 and v2 verdicts side by side. All v2 records must be judged."""
    old_controls = {record.question_id: record.status for record in v1["controls"]}
    correct = {
        r.question_id: r.verdict is not None and r.verdict.faithful == expected[r.question_id]
        for r in v2["controls"]
    }
    changes = [
        f"| {name} | {new.question_id} | {old.status} | {new.status} | {cell(new.answer)} | "
        f"{rejected(old)} | {rejected(new)} |"
        for name in ("before", "after")
        for old, new in zip(v1[name], v2[name], strict=True)
        if old.status != new.status
    ]
    return "\n".join(
        [
            "# Judge Prompt v1 and v2",
            "",
            f"**Judge:** `{model}`, one run per answer  ",
            "**Change in v2:** one rule for \"the policy does not mention ...\" statements",
            "",
            "| Answers | v1 faithful | v1 unfaithful | v2 faithful | v2 unfaithful |",
            "|---|---|---|---|---|",
            f"| Before the fixes (30) | {score(v1['before'])} | {score(v2['before'])} |",
            f"| After the fixes (30) | {score(v1['after'])} | {score(v2['after'])} |",
            "",
            f"## Controls: {sum(correct.values())} of {len(correct)} correct with v2",
            "",
            "| ID | Correct verdict | v1 | v2 | v2 correct |",
            "|---|---|---|---|---|",
            *(
                f"| {r.question_id} | {'faithful' if expected[r.question_id] else 'unfaithful'} | "
                f"{old_controls.get(r.question_id, 'not run')} | {r.status} | "
                f"{'yes' if correct[r.question_id] else '**NO**'} |"
                for r in v2["controls"]
            ),
            "",
            "## Verdicts that changed",
            "",
            "| Set | ID | v1 | v2 | Answer | Rejected by v1 | Rejected by v2 |",
            "|---|---|---|---|---|---|---|",
            *(changes or ["| none | - | - | - | - | - | - |"]),
            "",
            (
                "Each answer was judged once per prompt and the judge is not fully consistent, so a "
                "single changed verdict can also be chance. Read the claims, not only the counts."
            ),
            "",
        ]
    )


def main() -> None:
    model = os.getenv(JUDGE_MODEL_ENV, "").strip()
    if not model:
        sys.exit(f"Set {JUDGE_MODEL_ENV} in .env: it is the judge model.")
    after = parse_records(JSON_PATH.read_text("utf-8"))
    controls, expected = load_controls(after)
    v1: Sets = {
        "controls": parse_records(ERROR_RESULTS_PATH.read_text("utf-8")),
        "after": after,
        "before": load_before(),
    }
    run = EvalRun(model)
    template = PROMPT_PATH.read_text("utf-8")
    v2 = judge_sets({**v1, "controls": controls}, template, run)
    missing = sum(record.verdict is None for records in v2.values() for record in records)
    if missing:
        reason = f" Stopped: {run.stop_reason}." if run.stop_reason else ""
        sys.exit(f"{missing} not judged yet.{reason} Run again to continue; no report yet.")
    REPORT_PATH.write_text(build_report(v1, v2, expected, model), encoding="utf-8")
    for name in ("before", "after"):
        print(f"{name}: v1 {score(v1[name])}, v2 {score(v2[name])} (faithful | unfaithful)")
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
