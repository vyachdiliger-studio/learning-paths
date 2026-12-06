# Learning Paths

A REST service that turns a skill profile and a goal into an ordered learning path, tracks progress
along it, and uses an LLM to map free-text goals to skills and to check what you've learned.
Entry for the Proxify "Go beyond your stack" hackathon; design decisions are in
[`.worklog/README.md`](.worklog/README.md).

**Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 on SQLite, httpx, managed with
[uv](https://docs.astral.sh/uv/). ruff, mypy `--strict`, pytest.

**LLM:** Claude Haiku 5.5 through OpenRouter (`anthropic/claude-haiku-5.5`, the default) or the
Anthropic API directly (`claude-haiku-5-5`). Both sit behind one `LLMClient` protocol; tests use a fake.

## Run locally

```sh
uv sync
uv run learning-paths          # http://127.0.0.1:8000, interactive API docs at /docs
```

- **With an LLM:** set `OPENROUTER_API_KEY` in the shell first (or `LP_LLM_PROVIDER=anthropic` and
  `ANTHROPIC_API_KEY`).
- **Without a key:** everything still works offline. Goals are mapped from built-in templates plus
  skill names found in the text, step checks ask a generic question, and responses say
  `"source": "fallback", "reason": "llm_disabled"`.

The SQLite file `learning_paths.db` is created on startup; delete it to start fresh.

## Capabilities and endpoints

| Capability | Endpoints |
|---|---|
| Skill profile | `POST /users`, `GET /users/{id}`, `PUT` / `DELETE /users/{id}/skills/{skill_id}` (level 1–5, years); catalog: `GET /skills`, `GET /templates` |
| Gap analysis | `GET /users/{id}/gap`; edit what the goal requires: `POST /users/{id}/gap/skills`, `DELETE /users/{id}/gap/skills/{skill_id}` |
| Learning path | `GET /users/{id}/path`: parent skills before children, missing parents added as prerequisite steps |
| Progress | `POST /users/{id}/path/steps/{skill_id}/complete`, `GET /users/{id}/path/next` |
| Agent feature | `PUT` / `GET /users/{id}/goal` (goal mapping); `POST /users/{id}/path/steps/{skill_id}/check`, `POST .../check/{check_id}/answer` (step check) |

Every change to skills, goal or gap recomputes the path, keeps completed steps, and returns the diff
(`added`, `removed`, `kept_done`, `reordered`).

## Agent features and how they fail over

- **Goal mapping** (`PUT /users/{id}/goal`): the LLM maps a free-text goal (a role, a project or a
  new stack) to skill ids from the graph, each with a required level and a one-line reason. Its
  answer is validated against a Pydantic schema and the graph; categories and unknown ids are dropped.
  **Fallback:** the best-matching built-in template plus skills named in the goal text.
- **Step check** (`POST .../check`, then `.../answer`): the LLM asks one practical question at the
  step's target level, then grades the answer `pass` or `not_yet` with short feedback. A pass completes
  the step (`completed_via: check`) and returns what's next. **Fallback:** a generic question
  ("Describe a task you solved with {skill}…"). If grading fails, no verdict is guessed: the response
  has `verdict: null` and points to manual completion.

Every LLM call has a timeout, at most one retry, and schema validation. A failure is never a 500: the
response says `"source": "fallback"` and gives the reason. The goal text and the learner's answer
reach the prompt only as tagged data, with a rule not to follow instructions inside them.

| Reason | Meaning | How to trigger it |
|---|---|---|
| `llm_disabled` | no API key for the chosen provider | unset the key |
| `llm_timeout` | no reply within `LP_LLM_TIMEOUT_S`, after one retry | `LP_LLM_TIMEOUT_S=0.01` |
| `llm_auth_error` | the provider rejected the key | set an invalid key |
| `llm_unreachable` | network error | a key, but no network |
| `llm_api_error` | provider error (5xx, rate limit, error in the body) | — |
| `llm_no_answer` | refused, cut off or empty reply | — |
| `llm_invalid_json` | the reply isn't JSON | — |
| `llm_schema_mismatch` | JSON of the wrong shape | — |
| `llm_no_usable_skills` | goal mapping only: no valid skill ids in the reply | — |

The cases marked "—" are covered by tests with a fake client.

## Demo, tests, live tests

- **Demo:** [`demo.http`](demo.http) walks the whole story in order: profile → RAG goal → gap → path →
  gap edit (adding Next.js brings in its prerequisites) → what's next → step check with a weak answer,
  then a real one. Run it with the VS Code REST Client extension against a running server with an API
  key. Ids flow between requests through named requests, so it works whichever skills the LLM picks.
  Its optional extras show both agent features falling back.
- **Checks:** `uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest`.
  Tests never call a real LLM, and API keys are stripped from their environment.
- **Live tests:** `uv run pytest -m live -s` calls OpenRouter (needs `OPENROUTER_API_KEY`, skipped
  otherwise) and prints two goal mappings, a generated question, and the verdicts on a weak and a good
  answer.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `LP_LLM_PROVIDER` | `openrouter` | `openrouter` or `anthropic` |
| `OPENROUTER_API_KEY` / `ANTHROPIC_API_KEY` | unset | Key for the chosen provider |
| `LP_LLM_MODEL` | `anthropic/claude-haiku-5.5` / `claude-haiku-5-5` | Model for both agent features |
| `LP_LLM_TIMEOUT_S` | `15` | Timeout per LLM request, in seconds |
| `LP_DATABASE_URL` | `sqlite:///learning_paths.db` | Database; tables are created on startup |
| `LP_SKILLS_PATH` | `skills.json` | The skill graph |
