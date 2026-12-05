"""Runtime settings, read from `LP_*` environment variables and `ANTHROPIC_API_KEY`."""

from functools import cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LP_")

    skills_path: Path = Path("skills.json")
    database_url: str = "sqlite:///learning_paths.db"

    llm_model: str = "claude-haiku-5-5"
    llm_timeout_s: float = Field(default=15.0, gt=0)
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")


@cache
def get_settings() -> Settings:
    return Settings()
