from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from learning_paths.config import Settings
from learning_paths.db import init_db, make_engine

SKILLS_JSON = Path(__file__).parents[1] / "skills.json"


@pytest.fixture
def settings() -> Settings:
    return Settings(skills_path=SKILLS_JSON, database_url="sqlite://")


@pytest.fixture
def session(settings: Settings) -> Iterator[Session]:
    engine = make_engine(settings.database_url)
    init_db(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
