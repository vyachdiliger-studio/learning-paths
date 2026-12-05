# Learning Paths service — agent guide

Hackathon entry for Proxify "Go beyond your stack". The author's home stack is C#/.NET;
this project is in **Python**. Write code a senior Python developer would call idiomatic,
not C# translated into Python.

## Stack

- Python 3.12, managed with `uv` (`uv add`, `uv run`). No requirements.txt.
- FastAPI + Pydantic v2 for the API and all data shapes.
- SQLite via SQLAlchemy 2.0 (typed `Mapped[...]` models). One file DB, created on startup.
- LLM: Claude Haiku through OpenRouter (plain httpx, the default) or the Anthropic SDK,
  chosen by `LP_LLM_PROVIDER`; both behind our own `LLMClient` protocol, so tests use a fake.
- Tests: pytest (+ `httpx` TestClient). Lint/format: ruff. Types: mypy --strict on `src/`.

## Python idioms to follow

- Modules and functions first; classes only where they hold state or form a protocol.
- `typing.Protocol` for interfaces, not abstract base classes, unless shared behaviour exists.
- Dependency injection through FastAPI `Depends`, not a container.
- `dataclasses` / Pydantic models instead of manual getters/setters.
- Comprehensions and generators over index loops; `pathlib` over `os.path`.
- Raise specific exceptions; never swallow with a bare `except`.
- snake_case everywhere, no `I`-prefixed interfaces, no `Manager`/`Service` suffix soup.

## Domain

- `skills.json` is the skill graph (id, name, parent_id). Load it once, read-only.
- A user profile has skills with level (1–5), years of experience, and one goal
  (a role, a project, or a new stack).
- Gap = skills the goal needs that the profile lacks or holds below the required level.
- A learning path orders the gap so a parent skill comes before its children.
- Progress: a step can be completed; the service says what is next; when the goal or the
  skills change, the path is recomputed and completed steps are kept.

## The LLM feature — rules

- Every LLM call has a timeout, at most one retry, and validates output against a Pydantic schema.
- On failure, the service still answers using the deterministic fallback, and the response says
  so (`"source": "fallback"` plus a short reason). An LLM failure is never a 500.
- Prompts live in `src/<pkg>/prompts/` as plain text files, not inline strings.
- Tests cover: success, timeout, invalid JSON, schema mismatch, and API error — with a fake client.

## Secrets

- API keys come only from the `OPENROUTER_API_KEY` or `ANTHROPIC_API_KEY` environment variables.
- Never write keys, tokens, `.env` contents, personal paths or emails into code, logs, tests or commits.
- `.env` is in `.gitignore`.

## Workflow

- Small commits, one concern each. Never squash, rebase or force-push.
- Every architectural decision gets an entry in `.worklog/README.md` (D1, D2, …) in the same
  commit as its first code, and every commit that implements it ends with `Decision: Dn`.
- Before each commit: `uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest`.
- Ask before adding a new dependency.
