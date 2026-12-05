from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from pydantic import BaseModel
from sqlalchemy.orm import Session

from learning_paths.config import Settings
from learning_paths.db import init_db, make_engine
from learning_paths.graph import SkillGraph, load_graph
from learning_paths.llm.client import LLMError

SKILLS_JSON = Path(__file__).parents[1] / "skills.json"


@dataclass
class FakeLLM:
    """Replies with fixed text, or raises a fixed error, and records every prompt."""

    reply: str | LLMError
    prompts: list[str] = field(default_factory=list)

    def complete_json(self, *, system: str, prompt: str, schema: type[BaseModel]) -> str:
        self.prompts.append(prompt)
        if isinstance(self.reply, LLMError):
            raise self.reply
        return self.reply


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    # Never let a key from the developer's shell reach the tests.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return Settings(skills_path=SKILLS_JSON, database_url="sqlite://")


@pytest.fixture
def graph() -> SkillGraph:
    return load_graph(SKILLS_JSON)


@pytest.fixture
def session(settings: Settings) -> Iterator[Session]:
    engine = make_engine(settings.database_url)
    init_db(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
