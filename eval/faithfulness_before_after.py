"""Compare the faithfulness results before and after the two fixes. No model calls.

Before: the results committed in BEFORE_COMMIT (prompt v2, no policy owner in the context).
After:  docs/faithfulness_results.json (prompt v3, owner in the context).

Writes docs/faithfulness_before_after.md. Run it again after `faithfulness_eval.py --resume`:
    .venv312\\Scripts\\python eval/faithfulness_before_after.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from faithfulness_eval import JSON_PATH, Record, cell

BEFORE_COMMIT = "5e0bf6d"
REPORT_PATH = ROOT / "docs" / "faithfulness_before_after.md"
FAILED_BEFORE = ("Q14", "Q7")  # docs/failure_analysis.md

MEASURES: dict[str, Callable[[Record], bool]] = {
    "Faithful": lambda r: r.status == "faithful",
    "Unfaithful": lambda r: r.status == "unfaithful",
    "Not judged": lambda r: r.status == "not_judged",
    "Answered": lambda r: not r.abstained,
    "Answered and judged faithful": lambda r: not r.abstained and r.status == "faithful",
    'Replied "not found"': lambda r: r.abstained,
}


def parse_records(text: str) -> list[Record]:
    return [Record.model_validate(item) for item in json.loads(text)]


def load_before() -> list[Record]:
    """The results from before the fixes, read from git so no second copy is kept."""
    path = JSON_PATH.relative_to(ROOT).as_posix()
    shown = subprocess.run(
        ["git", "show", f"{BEFORE_COMMIT}:{path}"], cwd=ROOT, capture_output=True, check=True
    )
    return parse_records(shown.stdout.decode("utf-8"))


def judges(records: Sequence[Record]) -> str:
    return ", ".join(sorted({f"`{r.judged_by}`" for r in records if r.judged_by})) or "none"


def build_report(before: Sequence[Record], after: Sequence[Record]) -> str:
    """The comparison. Raises ValueError if the two runs asked different questions."""
    if [(r.question_id, r.question) for r in before] != [(r.question_id, r.question) for r in after]:
        raise ValueError("the two runs do not have the same questions")
    old = {r.question_id: r for r in before}
    lines = [
        "# Faithfulness Before and After the Fixes",
        "",
        f"**Before:** commit `{BEFORE_COMMIT}`, prompt v2, judged by {judges(before)}  ",
        f"**After:** current results, prompt v3 and policy owner, judged by {judges(after)}",
        "",
        f"| Measure (of {len(after)}) | Before | After |",
        "|---|---|---|",
        *(
            f"| {name} | {sum(map(test, before))} | {sum(map(test, after))} |"
            for name, test in MEASURES.items()
        ),
        "",
        "## Questions that failed before",
        "",
        "| ID | Question | Answer before | Verdict | Answer after | Verdict |",
        "|---|---|---|---|---|---|",
        *(
            f"| {r.question_id} | {cell(r.question)} | {cell(old[r.question_id].answer)} | "
            f"{old[r.question_id].status} | {cell(r.answer)} | {r.status} |"
            for r in after
            if r.question_id in FAILED_BEFORE
        ),
        "",
        "## Other changes",
        "",
    ]
    changes = [
        f"- **{r.question_id}:** {old[r.question_id].status} -> {r.status}"
        f"{'; answered or not found changed' if r.abstained != old[r.question_id].abstained else ''}"
        for r in after
        if r.question_id not in FAILED_BEFORE
        and (r.status, r.abstained)
        != (old[r.question_id].status, old[r.question_id].abstained)
    ]
    lines += changes or ["None: every other question kept its verdict and was still answered."]
    lines += [
        "",
        (
            "The judge also passed both failures before the fixes: Q14's \"not found\" makes no "
            "claims, and Q7's answer was a possible reading of the policy. The faithfulness score "
            "therefore cannot show these fixes; the answers and `docs/fix_comparison.md` do."
        ),
    ]
    missing = [r.question_id for r in after if r.verdict is None]
    if missing:
        lines += ["", f"**Incomplete:** {', '.join(missing)} not judged yet."]
    return "\n".join([*lines, ""])


def main() -> None:
    try:
        before = load_before()
        report = build_report(before, parse_records(JSON_PATH.read_text("utf-8")))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Cannot compare the results: {error}")
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
