"""Application factory and entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from learning_paths.api import catalog, checks, gap, goals, path, users
from learning_paths.categories import check_categories, load_category_ids
from learning_paths.config import Settings, get_settings
from learning_paths.db import init_db, make_engine
from learning_paths.graph import load_graph
from learning_paths.llm.factory import make_llm
from learning_paths.templates import check_templates, load_templates


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.graph = load_graph(settings.skills_path)
        app.state.templates = load_templates()
        check_templates(app.state.templates, app.state.graph)
        check_categories(app.state.graph)
        app.state.categories = load_category_ids()
        app.state.llm = make_llm(settings)
        engine = make_engine(settings.database_url)
        init_db(engine)
        app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
        yield
        engine.dispose()

    app = FastAPI(title="Learning Paths", version="0.1.0", lifespan=lifespan)
    routers = (catalog.router, users.router, goals.router, gap.router, path.router, checks.router)
    for router in routers:
        app.include_router(router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()


def run() -> None:
    uvicorn.run("learning_paths.main:app")
