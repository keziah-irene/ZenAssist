"""Tests for app/settings.py: regression tests for code review findings F6 and F8.

Every test passes _env_file=None so the real .env file is never read.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.settings import (
    BLANK_VALUE_MESSAGE,
    DEFAULT_POLICY_DIR,
    ENV_FILE,
    PROJECT_ROOT,
    Settings,
)

FAKE_KEY = "test-key-not-real"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start each test with only a synthetic key set."""
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_MODEL", "POLICY_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)


def load() -> Settings:
    """Load settings from environment variables only."""
    return Settings(_env_file=None)  # type: ignore[call-arg]


def field_errors(error: ValidationError) -> list[tuple[tuple[int | str, ...], str]]:
    return [(e["loc"], e["msg"]) for e in error.errors()]


# ---------- valid settings ----------


def test_valid_settings_load() -> None:
    settings = load()

    assert settings.anthropic_api_key.get_secret_value() == FAKE_KEY
    assert settings.claude_model == "claude-sonnet-5-5"
    assert settings.policy_dir == DEFAULT_POLICY_DIR


def test_key_and_model_are_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", f"  {FAKE_KEY}  ")
    monkeypatch.setenv("CLAUDE_MODEL", "  some-model  ")

    settings = load()

    assert settings.anthropic_api_key.get_secret_value() == FAKE_KEY
    assert settings.claude_model == "some-model"


def test_api_key_is_hidden_in_repr() -> None:
    assert FAKE_KEY not in repr(load())


# ---------- F6: paths do not depend on the current folder ----------


def test_f6_env_file_and_policy_dir_are_absolute() -> None:
    assert Path(str(Settings.model_config["env_file"])).is_absolute()
    assert ENV_FILE == PROJECT_ROOT / ".env"
    assert load().policy_dir.is_absolute()


def test_f6_same_policy_dir_from_another_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)

    assert load().policy_dir == PROJECT_ROOT / "data" / "policies"


def test_f6_relative_policy_dir_resolved_against_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POLICY_DIR", "data/policies")

    assert load().policy_dir == PROJECT_ROOT / "data" / "policies"


def test_f6_absolute_policy_dir_kept(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("POLICY_DIR", str(tmp_path))

    assert load().policy_dir == tmp_path


def test_f6_env_file_found_from_another_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A key that exists only in the .env file is still found when run from another folder."""
    env_file = tmp_path / "project" / ".env"
    env_file.parent.mkdir()
    env_file.write_text(f"ANTHROPIC_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.chdir(tmp_path)

    settings = Settings(_env_file=env_file)  # type: ignore[call-arg]

    assert settings.anthropic_api_key.get_secret_value() == FAKE_KEY


# ---------- F8: blank key or model rejected at startup ----------


@pytest.mark.parametrize("value", ["", "   "])
def test_f8_blank_api_key_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", value)

    with pytest.raises(ValidationError) as exc_info:
        load()

    assert field_errors(exc_info.value) == [
        (("anthropic_api_key",), f"Value error, {BLANK_VALUE_MESSAGE}")
    ]


@pytest.mark.parametrize("value", ["", "   "])
def test_f8_blank_model_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("CLAUDE_MODEL", value)

    with pytest.raises(ValidationError) as exc_info:
        load()

    assert field_errors(exc_info.value) == [(("claude_model",), f"Value error, {BLANK_VALUE_MESSAGE}")]


def test_f8_missing_api_key_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    with pytest.raises(ValidationError) as exc_info:
        load()

    assert field_errors(exc_info.value) == [(("anthropic_api_key",), "Field required")]


def test_f8_key_value_not_in_error_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """A valid key must not appear in errors raised for other fields."""
    monkeypatch.setenv("CLAUDE_MODEL", "  ")

    with pytest.raises(ValidationError) as exc_info:
        load()

    assert FAKE_KEY not in str(exc_info.value)
