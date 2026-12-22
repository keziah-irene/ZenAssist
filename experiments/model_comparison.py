"""Model comparison: the five Day 6 questions, no context, FAST_MODEL vs CAPABLE_MODEL.

Questions are read from docs/day6_policy_questions.md (Question column only;
answers in that file are never read or sent). Both models get the same system
prompt (from claude_client) and the same temperature.

Outputs:
    experiments/model_comparison.csv  (raw rows)
    docs/model_comparison.md          (report)

Run from the project root:
    .venv\\Scripts\\python experiments/model_comparison.py
"""

from __future__ import annotations

import csv
import os
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from claude_client import (
    DEFAULT_MAX_TOKENS,
    SYSTEM_PROMPT,
    ClaudeClientError,
    ask_model,
)

load_dotenv()

TEMPERATURE = 0.0
MODEL_ENV_VARS = ("FAST_MODEL", "CAPABLE_MODEL")

QUESTIONS_PATH = ROOT / "docs" / "day6_policy_questions.md"
CSV_PATH = ROOT / "experiments" / "model_comparison.csv"
REPORT_PATH = ROOT / "docs" / "model_comparison.md"

STATUS_OK = "ok"
STATUS_ERROR = "error"


@dataclass(frozen=True)
class Question:
    """A test question (no answer attached)."""

    qid: str
    text: str


@dataclass(frozen=True)
class RunResult:
    """One model's response to one question."""

    role: str
    model: str
    qid: str
    question: str
    status: str
    answer: str
    latency_s: float
    input_tokens: int
    output_tokens: int


def load_models() -> dict[str, str]:
    """Read FAST_MODEL and CAPABLE_MODEL from the environment."""
    models = {name: os.getenv(name, "").strip() for name in MODEL_ENV_VARS}
    missing = [name for name, value in models.items() if not value]
    if missing:
        raise ClaudeClientError(
            f"Missing environment variable(s): {', '.join(missing)}. Set them in your .env file."
        )
    return models


def load_questions(path: Path) -> list[Question]:
    """Extract only the ID and Question columns from the questions table."""
    questions: list[Question] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0].startswith("Q") and cells[0][1:].isdigit():
            questions.append(Question(qid=cells[0], text=cells[2]))
    if not questions:
        raise ValueError(f"No questions found in {path}")
    return questions


def run_once(role: str, model: str, question: Question) -> RunResult:
    """Ask one question to one model, timing the call. Errors are recorded, not raised."""
    start = time.perf_counter()
    try:
        response = ask_model(question.text, temperature=TEMPERATURE, model=model)
    except ClaudeClientError as error:
        latency = round(time.perf_counter() - start, 2)
        return RunResult(role, model, question.qid, question.text, STATUS_ERROR, str(error),
                         latency, 0, 0)
    latency = round(time.perf_counter() - start, 2)
    return RunResult(role, model, question.qid, question.text, STATUS_OK, response.answer,
                     latency, response.input_tokens, response.output_tokens)


def run_experiment(models: dict[str, str], questions: list[Question]) -> list[RunResult]:
    """Ask every question to every model, alternating models per question."""
    results: list[RunResult] = []
    for question in questions:
        for role, model in models.items():
            result = run_once(role, model, question)
            print_result(result)
            results.append(result)
    return results


def print_result(result: RunResult) -> None:
    """Print one result to the console."""
    print(f"\n=== {result.qid} | {result.role} ({result.model}) [{result.status}] ===")
    print(result.answer)
    print(f"(latency {result.latency_s}s, input {result.input_tokens}, "
          f"output {result.output_tokens})")


def write_csv(results: list[RunResult], path: Path) -> None:
    """Write raw results as CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(RunResult.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(result) for result in results)


def summarize(results: list[RunResult], role: str) -> dict[str, object]:
    """Aggregate stats for one model."""
    rows = [r for r in results if r.role == role]
    ok = [r for r in rows if r.status == STATUS_OK]
    return {
        "succeeded": f"{len(ok)}/{len(rows)}",
        "avg_latency": round(sum(r.latency_s for r in ok) / len(ok), 2) if ok else "-",
        "total_input": sum(r.input_tokens for r in ok),
        "total_output": sum(r.output_tokens for r in ok),
        "truncated": sum(r.output_tokens >= DEFAULT_MAX_TOKENS for r in ok),
    }


def quote(text: str) -> list[str]:
    """Render text as a Markdown blockquote."""
    return [f"> {line}" if line else ">" for line in text.splitlines()] or [">"]


def build_report(results: list[RunResult], models: dict[str, str]) -> str:
    """Render the Markdown report."""
    lines = [
        "# Model Comparison – No-Context Policy Questions",
        "",
        "| Setting | Value |",
        "|---|---|",
        f"| Date | {date.today().isoformat()} |",
        *(f"| {role} | `{model}` |" for role, model in models.items()),
        f"| Temperature | {TEMPERATURE} (both models) |",
        f"| Max tokens | {DEFAULT_MAX_TOKENS} (both models) |",
        f"| System prompt | {SYSTEM_PROMPT} |",
        "| Context sent | None. No policy documents, citations or answers. |",
        "| Questions | [day6_policy_questions.md](day6_policy_questions.md) |",
        "",
        "Latency is wall-clock time for each request, including the network round trip.",
        "",
        "## Summary",
        "",
        (
            "| Model | Succeeded | Avg latency (s) | Total input tokens "
            "| Total output tokens | Hit max tokens |"
        ),
        "|---|---|---|---|---|---|",
    ]
    for role, model in models.items():
        s = summarize(results, role)
        lines.append(
            f"| {role} (`{model}`) | {s['succeeded']} | {s['avg_latency']} "
            f"| {s['total_input']} | {s['total_output']} | {s['truncated']} |"
        )

    lines += [
        "",
        "## Per question",
        "",
        "| Question | Model | Status | Latency (s) | Input tokens | Output tokens |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.qid} | {r.role} | {r.status} | {r.latency_s} "
            f"| {r.input_tokens} | {r.output_tokens} |"
        )

    lines += ["", "## Responses", ""]
    seen: set[str] = set()
    for r in results:
        if r.qid not in seen:
            seen.add(r.qid)
            lines += [f"### {r.qid} – {r.question}", ""]
        lines += [f"**{r.role}** (`{r.model}`) – {r.status}, {r.latency_s}s", "",
                  *quote(r.answer), ""]
    return "\n".join(lines)


def main() -> int:
    """Run the comparison and save outputs. Returns a process exit code."""
    try:
        models = load_models()
        questions = load_questions(QUESTIONS_PATH)
    except (ClaudeClientError, ValueError, OSError) as error:
        print(f"Error: {error}")
        return 1

    results = run_experiment(models, questions)
    write_csv(results, CSV_PATH)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(build_report(results, models), encoding="utf-8")
    print(f"\nSaved {CSV_PATH.relative_to(ROOT)} and {REPORT_PATH.relative_to(ROOT)}")
    return 0 if any(r.status == STATUS_OK for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
