"""Tests for the Claude Code hook scripts. The real test suite is not run from here."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".claude" / "hooks"

# Stands in for Python: notes each call, and fails for the module named in FAIL.
FAKE_PYTHON = """#!/usr/bin/env bash
echo "$2" >> "$CALLS"
if [ "$2" = "$FAIL" ]; then echo "$2 problem"; exit 1; fi
"""


def find_bash() -> str:
    """Git Bash on Windows, where a plain "bash" can mean WSL. Claude Code uses Git Bash too."""
    if sys.platform == "win32":
        for folder in Path(shutil.which("git") or "").parents:
            if (folder / "bin" / "bash.exe").is_file():
                return str(folder / "bin" / "bash.exe")
    return shutil.which("bash") or pytest.skip("bash is not installed")


class Project:
    """A small git project in which the stop hook can be run."""

    def __init__(self, folder: Path) -> None:
        self.root = folder / "project"
        self.calls = folder / "calls.txt"
        self.python = folder / "fake_python"
        self.python.write_text(FAKE_PYTHON, encoding="utf-8", newline="\n")
        self.python.chmod(0o755)
        (self.root / "tests").mkdir(parents=True)
        (self.root / ".claude" / "hooks").mkdir(parents=True)
        (self.root / ".gitignore").write_text(".last_checked\n", encoding="utf-8")
        (self.root / "tests" / "test_a.py").write_text("", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def stop(self, fail: str = "", continuing: bool = False) -> tuple[int, str]:
        """Run the stop hook. Returns its exit code and what it reported."""
        result = subprocess.run(
            [find_bash(), (HOOKS / "check_project.sh").as_posix()],
            input=json.dumps({"stop_hook_active": continuing}),
            env={**os.environ, "CLAUDE_PROJECT_DIR": self.root.as_posix(), "FAIL": fail,
                 "HOOK_PYTHON": self.python.as_posix(), "CALLS": self.calls.as_posix()},
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        return result.returncode, result.stderr

    def checks_run(self) -> list[str]:
        return sorted(self.calls.read_text(encoding="utf-8").split())


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path)


def run_edit_hook(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOKS / "check_edited_file.py")],
        input=json.dumps({"tool_input": {"file_path": str(path)}}),
        capture_output=True, text=True, encoding="utf-8", check=False,
    )


def test_edit_passes_clean_file() -> None:
    assert run_edit_hook(Path(__file__)).returncode == 0


def test_edit_reports_ruff_problems_to_claude(tmp_path: Path) -> None:
    hook_folder = tmp_path / ".claude" / "hooks"
    hook_folder.mkdir(parents=True)
    script = shutil.copy(HOOKS / "check_edited_file.py", hook_folder)
    bad = tmp_path / "bad.py"
    bad.write_text("import os\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps({"tool_input": {"file_path": str(bad)}}),
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert result.returncode == 2 and "F401" in result.stderr


@pytest.mark.parametrize("name", ["outside.py", "notes.md", "missing.py"])
def test_edit_skips_other_files(tmp_path: Path, name: str) -> None:
    if name != "missing.py":
        (tmp_path / name).write_text("import os\n", encoding="utf-8")
    assert run_edit_hook(tmp_path / name).returncode == 0


def test_stop_runs_both_checks_once_until_a_file_changes(project: Project) -> None:
    assert project.stop() == (0, "")
    assert project.stop() == (0, "")
    assert project.checks_run() == ["pytest", "ruff"]
    (project.root / "new.py").write_text("x = 1\n", encoding="utf-8")
    project.stop()
    assert project.checks_run() == ["pytest", "pytest", "ruff", "ruff"]


@pytest.mark.parametrize("fail", ["ruff", "pytest"])
def test_stop_failure_goes_to_claude_then_to_the_user(project: Project, fail: str) -> None:
    code, message = project.stop(fail)
    assert code == 2 and f"{fail} problem" in message
    assert project.stop(fail, continuing=True)[0] == 1  # checked again, then given up


def test_stop_checks_again_after_a_failure_even_if_nothing_changed(project: Project) -> None:
    assert project.stop("pytest")[0] == 2
    assert project.stop(continuing=True) == (0, "")
    assert project.checks_run() == ["pytest", "pytest", "ruff", "ruff"]
