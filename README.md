# Learning Paths

Entry for the Proxify "Go beyond your stack" hackathon.

**Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 on SQLite, Anthropic SDK. Managed with [uv](https://docs.astral.sh/uv/).

## Run locally

```sh
uv sync
uv run learning-paths          # serves on http://127.0.0.1:8000, API docs at /docs
```

## Checks

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```
