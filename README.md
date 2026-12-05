# Learning Paths

Entry for the Proxify "Go beyond your stack" hackathon.

**Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 on SQLite, httpx; Claude Haiku through OpenRouter (or the Anthropic SDK directly). Managed with [uv](https://docs.astral.sh/uv/).

## Run locally

```sh
uv sync
uv run learning-paths          # serves on http://127.0.0.1:8000, API docs at /docs
```

## API

| Capability | Endpoints |
|---|---|
| Skill profile | `POST /users`, `GET /users/{id}`, `PUT` / `DELETE /users/{id}/skills/{skill_id}`, `GET /skills` |
| Goal (agent feature) | `PUT /users/{id}/goal`, `GET /users/{id}/goal`, `GET /templates` |
| Gap analysis | `GET /users/{id}/gap`, `POST /users/{id}/gap/skills`, `DELETE /users/{id}/gap/skills/{skill_id}` |
| Learning path | `GET /users/{id}/path` |
| Progress | `POST /users/{id}/path/steps/{skill_id}/complete`, `GET /users/{id}/path/next` |
| Step check (agent feature) | `POST /users/{id}/path/steps/{skill_id}/check`, `POST /users/{id}/path/steps/{skill_id}/check/{check_id}/answer` |

Every change to skills, goal or gap recomputes the path, keeps completed steps, and returns the
diff (`added`, `removed`, `kept_done`, `reordered`). [`demo.http`](demo.http) walks through the whole
story in order.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `LP_LLM_PROVIDER` | `openrouter` | `openrouter` or `anthropic`. |
| `OPENROUTER_API_KEY` | unset | Enables the LLM with the `openrouter` provider. |
| `ANTHROPIC_API_KEY` | unset | Enables the LLM with the `anthropic` provider. |
| `LP_LLM_MODEL` | `anthropic/claude-haiku-5.5` (OpenRouter), `claude-haiku-5-5` (Anthropic) | Model used for goal mapping. |
| `LP_LLM_TIMEOUT_S` | `15` | Timeout per LLM request, in seconds. Each call retries at most once. |
| `LP_DATABASE_URL` | `sqlite:///learning_paths.db` | Database. Tables are created on startup; delete the file after a schema change. |
| `LP_SKILLS_PATH` | `skills.json` | The skill graph. |

Without the chosen provider's key, goals are mapped from built-in templates and responses say `"source": "fallback"`, `"reason": "llm_disabled"`. To see the fallback with a key configured, set `LP_LLM_TIMEOUT_S=0.01` (reason `llm_timeout`) or an invalid key (reason `llm_auth_error`).

## Checks

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```
