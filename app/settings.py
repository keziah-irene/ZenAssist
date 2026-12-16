"""Application settings loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """ZenAssist configuration. Real environment variables override values in .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: SecretStr = Field(min_length=1)
    claude_model: str = Field(default="claude-sonnet-5-5", min_length=1)
    policy_dir: Path = Path("data/policies")


@lru_cache
def get_settings() -> Settings:
    """Return the settings, loaded once and cached."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
