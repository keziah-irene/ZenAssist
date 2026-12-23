"""Application settings loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Paths are based on the project folder, so settings load the same way from any working folder.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_POLICY_DIR = PROJECT_ROOT / "data" / "policies"
BLANK_VALUE_MESSAGE = "must not be empty or whitespace only"


class Settings(BaseSettings):
    """ZenAssist configuration. Real environment variables override values in .env."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: SecretStr
    claude_model: str = Field(default="claude-sonnet-5-5")
    policy_dir: Path = DEFAULT_POLICY_DIR

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def reject_blank_api_key(cls, value: object) -> object:
        """Reject an empty or whitespace-only key. The key's value is never put in the message."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if isinstance(raw, str):
            if not raw.strip():
                raise ValueError(BLANK_VALUE_MESSAGE)
            return raw.strip()
        return value

    @field_validator("claude_model")
    @classmethod
    def reject_blank_model(cls, value: str) -> str:
        """Strip the model ID and reject an empty or whitespace-only value."""
        if not value.strip():
            raise ValueError(BLANK_VALUE_MESSAGE)
        return value.strip()

    @field_validator("policy_dir")
    @classmethod
    def resolve_policy_dir(cls, value: Path) -> Path:
        """Resolve a relative POLICY_DIR against the project folder, not the current folder."""
        return value if value.is_absolute() else PROJECT_ROOT / value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, loaded once and cached."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
