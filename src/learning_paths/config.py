"""Runtime settings, read from `LP_*` environment variables and the providers' API keys."""

from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LP_")

    skills_path: Path = Path("skills.json")
    database_url: str = "sqlite:///learning_paths.db"

    llm_provider: Literal["openrouter", "anthropic"] = "openrouter"
    llm_model: str | None = None  # None: the provider's default Claude Haiku id
    llm_timeout_s: float = Field(default=15.0, gt=0)
    openrouter_api_key: SecretStr | None = Field(
        default=None, validation_alias="OPENROUTER_API_KEY"
    )
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")


@cache
def get_settings() -> Settings:
    return Settings()
