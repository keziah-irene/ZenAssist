"""Claude Code PostToolUse hook: run Ruff on the Python file that Claude just edited.

Exit code 2 sends the problem to Claude, so it can fix it. Set up in .claude/settings.json.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TELL_CLAUDE = 2


def find_problems(event: dict[str, Any]) -> str:
    """Ruff's output if it found problems. Skips non-Python files and other projects."""
    path = Path(event.get("tool_input", {}).get("file_path", ""))
    if path.suffix != ".py" or not path.is_file():
        return ""
    if not path.resolve().is_relative_to(PROJECT_ROOT):
        return ""
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", str(path)], cwd=PROJECT_ROOT,
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    return result.stdout + result.stderr if result.returncode else ""


def main() -> int:
    problems = find_problems(json.load(sys.stdin))
    if not problems:
        return 0
    sys.stderr.buffer.write(f"Ruff found problems:\n{problems}".encode())
    return TELL_CLAUDE


if __name__ == "__main__":
    sys.exit(main())
