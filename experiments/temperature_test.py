"""Temperature experiment: same question, no context, at temperature 0 and 0.7.

Runs RUNS_PER_TEMPERATURE requests per temperature through claude_client.ask_model,
prints each response, and writes results to:
    experiments/temperature_results.csv  (raw rows)
    docs/temperature_results.md          (report)

Run from the project root:
    .venv\\Scripts\\python experiments/temperature_test.py
"""

from __future__ import annotations

import csv
import os
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from claude_client import (
    SYSTEM_PROMPT,
    ClaudeClientError,
    ask_model,
)

QUESTION = "How many days of annual leave do I get?"
TEMPERATURES: tuple[float, ...] = (0.0, 0.7)
RUNS_PER_TEMPERATURE = 5

CSV_PATH = ROOT / "experiments" / "temperature_results.csv"
REPORT_PATH = ROOT / "docs" / "temperature_results.md"

STATUS_OK = "ok"
STATUS_UNSUPPORTED = "temperature_unsupported"
STATUS_ERROR = "error"


@dataclass(frozen=True)
class RunResult:
    """One request's outcome."""

    temperature: float
    run: int
    status: str
    answer: str
    input_tokens: int
    output_tokens: int


def is_temperature_unsupported(error: ClaudeClientError) -> bool:
    """True if the API rejected the request because of the temperature value."""
    message = str(error).lower()
    return "temperature" in message and ("http 400" in message or "unsupported" in message)


def run_once(temperature: float, run: int) -> RunResult:
    """Send the fixed question once (no extra context) and capture the result."""
    try:
        response = ask_model(QUESTION, temperature=temperature)
    except ClaudeClientError as error:
        status = STATUS_UNSUPPORTED if is_temperature_unsupported(error) else STATUS_ERROR
        return RunResult(temperature, run, status, str(error), 0, 0)
    return RunResult(
        temperature, run, STATUS_OK, response.answer, response.input_tokens, response.output_tokens
    )


def run_temperature(temperature: float, runs: int) -> list[RunResult]:
    """Run one temperature; stop early if the model rejects that temperature."""
    results: list[RunResult] = []
    for run in range(1, runs + 1):
        result = run_once(temperature, run)
        print_result(result)
        results.append(result)
        if result.status == STATUS_UNSUPPORTED:
            print(f"  -> Model does not support temperature={temperature}; skipping remaining runs.")
            break
    return results


def print_result(result: RunResult) -> None:
    """Print one result to the console."""
    print(f"\n=== temperature={result.temperature} run={result.run} [{result.status}] ===")
    print(result.answer)
    if result.status == STATUS_OK:
        print(f"(input tokens: {result.input_tokens}, output tokens: {result.output_tokens})")


def write_csv(results: list[RunResult], path: Path) -> None:
    """Write raw results as CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(RunResult.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(result) for result in results)


def summarize(results: list[RunResult], temperature: float) -> dict[str, object]:
    """Aggregate stats for one temperature."""
    rows = [r for r in results if r.temperature == temperature]
    ok = [r for r in rows if r.status == STATUS_OK]
    return {
        "temperature": temperature,
        "requested": len(rows),
        "succeeded": len(ok),
        "unsupported": any(r.status == STATUS_UNSUPPORTED for r in rows),
        "distinct_answers": len({r.answer for r in ok}),
        "avg_input": round(sum(r.input_tokens for r in ok) / len(ok), 1) if ok else 0,
        "avg_output": round(sum(r.output_tokens for r in ok) / len(ok), 1) if ok else 0,
    }


def build_report(results: list[RunResult], model: str) -> str:
    """Render the Markdown report."""
    lines = [
        "# Temperature Experiment Results",
        "",
        f"- **Date:** {date.today().isoformat()}",
        f"- **Model:** `{model}` (via OpenRouter)",
        f"- **Runs per temperature:** {RUNS_PER_TEMPERATURE}",
        "- **Context:** none (no policy documents passed)",
        f"- **System prompt:** {SYSTEM_PROMPT}",
        f"- **Question:** {QUESTION}",
        "",
        "## Summary",
        "",
        "| Temperature | Succeeded | Distinct answers | Avg input tokens | Avg output tokens | Note |",
        "|---|---|---|---|---|---|",
    ]
    for temperature in TEMPERATURES:
        s = summarize(results, temperature)
        note = "Temperature not supported by model" if s["unsupported"] else ""
        lines.append(
            f"| {temperature} | {s['succeeded']}/{s['requested']} | {s['distinct_answers']} "
            f"| {s['avg_input']} | {s['avg_output']} | {note} |"
        )

    lines += ["", "## Responses", ""]
    for result in results:
        lines += [
            f"### temperature={result.temperature}, run {result.run} — {result.status}",
            "",
            f"Tokens: input {result.input_tokens}, output {result.output_tokens}",
            "",
            *(f"> {line}" if line else ">" for line in result.answer.splitlines()),
            "",
        ]
    return "\n".join(lines)


def write_report(results: list[RunResult], path: Path) -> None:
    """Write the Markdown report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    model = os.getenv("CLAUDE_MODEL", "unknown")
    path.write_text(build_report(results, model), encoding="utf-8")


def main() -> int:
    """Run the experiment and save outputs. Returns a process exit code."""
    results: list[RunResult] = []
    for temperature in TEMPERATURES:
        results.extend(run_temperature(temperature, RUNS_PER_TEMPERATURE))

    write_csv(results, CSV_PATH)
    write_report(results, REPORT_PATH)
    print(f"\nSaved {CSV_PATH.relative_to(ROOT)} and {REPORT_PATH.relative_to(ROOT)}")
    return 0 if any(r.status == STATUS_OK for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
