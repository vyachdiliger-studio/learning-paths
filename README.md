# Learning Paths

Entry for the Proxify "Go beyond your stack" hackathon.

**Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 on SQLite, Anthropic SDK. Managed with [uv](https://docs.astral.sh/uv/).

## Run locally

```sh
uv sync
uv run learning-paths          # serves on http://127.0.0.1:8000, API docs at /docs
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | unset | Enables the LLM goal mapping. Without it, goals are mapped from built-in templates and responses say `"source": "fallback"`. |
| `LP_LLM_MODEL` | `claude-haiku-5-5` | Model used for goal mapping. |
| `LP_LLM_TIMEOUT_S` | `15` | Timeout per LLM request, in seconds. The SDK retries once. |
| `LP_DATABASE_URL` | `sqlite:///learning_paths.db` | Database. Tables are created on startup; delete the file after a schema change. |
| `LP_SKILLS_PATH` | `skills.json` | The skill graph. |

To see the fallback with a key configured, set `LP_LLM_TIMEOUT_S=0.01` (reason `llm_timeout`) or an invalid key (reason `llm_auth_error`).

## Checks

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```
