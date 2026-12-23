"""Day 7 prompt comparison: answer_v1 vs answer_v2 on the 10 Day 7 test questions.

For each question, the prompt template is filled with the question's context
snippet and question, then sent as the system prompt (the question is also the
user message). Both versions use the same model (CLAUDE_MODEL) and temperature.

Reads:  prompts/answer_v1.txt, prompts/answer_v2.txt, docs/day7_test_questions.md
        (Question, Context snippet and Source only; expected answers are never read)
Writes: docs/day7_results.md

Run from the project root:
    .venv\\Scripts\\python experiments/day7_prompt_comparison.py
"""

from __future__ import annotations

import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from claude_client import DEFAULT_MAX_TOKENS, ClaudeClientError, ask_model

load_dotenv()

TEMPERATURE = 0.0
PROMPT_VERSIONS = {
    "v1": ROOT / "prompts" / "answer_v1.txt",
    "v2": ROOT / "prompts" / "answer_v2.txt",
}
QUESTIONS_PATH = ROOT / "docs" / "day7_test_questions.md"
REPORT_PATH = ROOT / "docs" / "day7_results.md"

STATUS_OK = "ok"
STATUS_ERROR = "error"

HEADING_RE = re.compile(r"^### (Q\d+)\b")
QUESTION_RE = re.compile(r"^- \*\*Question:\*\* (.+)$")
SNIPPET_RE = re.compile(r"^\s*> (.+)$")
SOURCE_RE = re.compile(r"^- \*\*Source:\*\* (\S+) (\S+)$")


@dataclass(frozen=True)
class TestCase:
    """A question with its context (no expected answer)."""

    qid: str
    question: str
    context: str


@dataclass(frozen=True)
class RunResult:
    """One prompt version's answer to one question."""

    version: str
    qid: str
    question: str
    status: str
    answer: str
    latency_s: float
    input_tokens: int
    output_tokens: int

    @property
    def word_count(self) -> int:
        return len(self.answer.split()) if self.status == STATUS_OK else 0


def format_context(doc_id: str, section: str, snippet: str) -> str:
    """Label a snippet with its source, e.g. 'POL-HR-001 1.1 - Employees receive...'."""
    text = snippet.removeprefix(f"{section} ").strip()
    return f"{doc_id} {section} - {text}"


def load_test_cases(path: Path) -> list[TestCase]:
    """Parse the Details section: question, quoted snippet and source per Q heading."""
    cases: list[TestCase] = []
    current: dict[str, str] = {}

    def flush() -> None:
        if {"qid", "question", "snippet", "doc_id", "section"} <= current.keys():
            context = format_context(current["doc_id"], current["section"], current["snippet"])
            cases.append(TestCase(current["qid"], current["question"], context))

    for line in path.read_text(encoding="utf-8").splitlines():
        if match := HEADING_RE.match(line):
            flush()
            current = {"qid": match.group(1)}
        elif not current:
            continue
        elif match := QUESTION_RE.match(line):
            current["question"] = match.group(1).strip()
        elif (match := SNIPPET_RE.match(line)) and "snippet" not in current:
            current["snippet"] = match.group(1).strip()
        elif match := SOURCE_RE.match(line):
            current["doc_id"], current["section"] = match.group(1), match.group(2)
    flush()

    if not cases:
        raise ValueError(f"No test cases found in {path}")
    return cases


def load_prompts(paths: dict[str, Path]) -> dict[str, str]:
    """Read each prompt template and check it has the required placeholders."""
    prompts: dict[str, str] = {}
    for version, path in paths.items():
        template = path.read_text(encoding="utf-8")
        for placeholder in ("{context}", "{question}"):
            if placeholder not in template:
                raise ValueError(f"{path.name} is missing {placeholder}")
        prompts[version] = template
    return prompts


def render_prompt(template: str, case: TestCase) -> str:
    """Fill the template's placeholders (replace, not format, so braces in text are safe)."""
    return template.replace("{context}", case.context).replace("{question}", case.question)


def run_once(version: str, template: str, case: TestCase) -> RunResult:
    """Send one question with one prompt version. Errors are recorded, not raised."""
    start = time.perf_counter()
    try:
        response = ask_model(
            case.question,
            temperature=TEMPERATURE,
            system_prompt=render_prompt(template, case),
        )
    except ClaudeClientError as error:
        latency = round(time.perf_counter() - start, 2)
        return RunResult(version, case.qid, case.question, STATUS_ERROR, str(error),
                         latency, 0, 0)
    latency = round(time.perf_counter() - start, 2)
    return RunResult(version, case.qid, case.question, STATUS_OK, response.answer,
                     latency, response.input_tokens, response.output_tokens)


def run_experiment(prompts: dict[str, str], cases: list[TestCase]) -> list[RunResult]:
    """Run every question through every prompt version."""
    results: list[RunResult] = []
    for version, template in prompts.items():
        for case in cases:
            result = run_once(version, template, case)
            print_result(result)
            results.append(result)
    return results


def print_result(result: RunResult) -> None:
    """Print one result to the console."""
    print(f"\n=== {result.version} | {result.qid}: {result.question} [{result.status}] ===")
    print(result.answer)
    print(f"({result.word_count} words, {result.latency_s}s, "
          f"input {result.input_tokens}, output {result.output_tokens})")


def quote(text: str) -> list[str]:
    """Render text as a Markdown blockquote."""
    return [f"> {line}" if line else ">" for line in text.splitlines()] or [">"]


def build_report(results: list[RunResult], cases: list[TestCase], model: str) -> str:
    """Render the Markdown report with an empty manual scoring table."""
    versions = list(dict.fromkeys(r.version for r in results))
    lines = [
        "# Day 7 – Prompt Comparison Results (v1 vs v2)",
        "",
        "| Setting | Value |",
        "|---|---|",
        f"| Date | {date.today().isoformat()} |",
        f"| Model | `{model}` (via OpenRouter, same for both versions) |",
        f"| Temperature | {TEMPERATURE} (both versions) |",
        f"| Max tokens | {DEFAULT_MAX_TOKENS} |",
        "| Prompts | `prompts/answer_v1.txt`, `prompts/answer_v2.txt` (unchanged) |",
        "| Questions | [day7_test_questions.md](day7_test_questions.md) |",
        ("| Method | Template filled with each question's context snippet and question, "
        "sent as the system prompt; question also sent as the user message. "
        "Expected answers were not sent. |"),
        "",
        "## Manual scoring",
        "",
        ("Score each cell **0** or **1**. Words is counted automatically to help "
        "with the conciseness score."),
        "",
        ("| ID | Version | Words | Grounded in context (0/1) "
        "| Concise, ≤ 80 words (0/1) | Friendly tone (0/1) |"),
        "|---|---|---|---|---|---|",
    ]
    by_key = {(r.qid, r.version): r for r in results}
    for case in cases:
        for version in versions:
            result = by_key.get((case.qid, version))
            words = result.word_count if result and result.status == STATUS_OK else "error"
            lines.append(f"| {case.qid} | {version} | {words} |  |  |  |")
    lines += [
        "",
        ("**Totals** (fill in): v1 grounded __/10, concise __/10, friendly __/10 · "
        "v2 grounded __/10, concise __/10, friendly __/10"),
        "",
        "## Usage",
        "",
        "| Version | Succeeded | Avg latency (s) | Total input tokens | Total output tokens |",
        "|---|---|---|---|---|",
    ]
    for version in versions:
        rows = [r for r in results if r.version == version]
        ok = [r for r in rows if r.status == STATUS_OK]
        avg = round(sum(r.latency_s for r in ok) / len(ok), 2) if ok else "-"
        lines.append(
            f"| {version} | {len(ok)}/{len(rows)} | {avg} "
            f"| {sum(r.input_tokens for r in ok)} | {sum(r.output_tokens for r in ok)} |"
        )

    lines += ["", "## Answers", ""]
    for case in cases:
        lines += [f"### {case.qid} – {case.question}", "", f"**Context sent:** {case.context}", ""]
        for version in versions:
            result = by_key.get((case.qid, version))
            if result is None:
                continue
            lines += [
                (f"**{version}** – {result.status}, {result.word_count} words, "
                f"{result.latency_s}s, tokens in/out {result.input_tokens}/{result.output_tokens}"),
                "",
                *quote(result.answer),
                "",
            ]
    return "\n".join(lines)


def main() -> int:
    """Run the comparison and save the report. Returns a process exit code."""
    try:
        prompts = load_prompts(PROMPT_VERSIONS)
        cases = load_test_cases(QUESTIONS_PATH)
    except (ValueError, OSError) as error:
        print(f"Error: {error}")
        return 1

    results = run_experiment(prompts, cases)
    model = os.getenv("CLAUDE_MODEL", "unknown")
    REPORT_PATH.write_text(build_report(results, cases, model), encoding="utf-8")
    print(f"\nSaved {REPORT_PATH.relative_to(ROOT)}")
    return 0 if any(r.status == STATUS_OK for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
