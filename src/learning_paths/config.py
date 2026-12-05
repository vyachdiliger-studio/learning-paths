"""Runtime settings, read from `LP_*` environment variables."""

from functools import cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LP_")

    skills_path: Path = Path("skills.json")
    database_url: str = "sqlite:///learning_paths.db"


@cache
def get_settings() -> Settings:
    return Settings()
