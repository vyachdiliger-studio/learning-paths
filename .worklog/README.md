# Work log

Record the decisions that shaped your solution, and why you made them. Pick real choices you had to weigh, not every small step. Judges and reviewers read this alongside your code, demo and agent files.

Keep it short: a few lines per field is enough. Don't put your name or other personal details in this file.

## Linking decisions to your git history

Every decision must be traceable in your commits. Follow these three rules:

1. **Give each decision an ID**: `D1`, `D2`, `D3`, and so on, in the order you make them.
2. **Log it when you make it.** Add the entry to this file in the same commit as the first code that carries the decision out, or in an earlier commit. Don't write the log at the end.
3. **Tag every commit that carries the decision out** with a trailer on the last line of the commit message:

   ```
   Add retry wrapper for outbound HTTP calls

   Decision: D4
   ```

   A commit that carries out more than one decision gets one trailer line per decision.

Don't squash, rebase or force-push your history, because that removes the link between this log and your code.

Check your links before you submit:

```
git log --grep="Decision: D4" --oneline
git log --oneline -- .worklog/README.md
```

The first command should list the commits for that decision. The second should show this file growing over the five days, not appearing in one commit at the end.

## About your build

| | |
|---|---|
| Stack you built in | Python 3.12, FastAPI, SQLAlchemy 2.0 + SQLite, managed with uv |
| Interface (API, CLI, UI, other) | REST API (FastAPI, OpenAPI docs at `/docs`) |
| Coding agent(s) and model(s) | Claude Code, Claude Opus 5.5 |
| LLM used in the agent feature | Claude Haiku 5.5 through OpenRouter (`anthropic/claude-haiku-5.5`), or `claude-haiku-5-5` via the Anthropic API; set by `LP_LLM_PROVIDER` and `LP_LLM_MODEL` |
| Extensions built, if any | A second LLM provider: OpenRouter over httpx by default, the Anthropic API as an option, picked by `LP_LLM_PROVIDER` (D5). A second LLM feature, the step check: a generated question and a graded answer that completes the step on a pass (D7). A prompt-injection guard: the goal text and the learner's answer reach the prompt only as tagged data, under a system rule not to follow instructions in them; both are tested with a fake client (D3, D7). |

## Decisions

### D1. Pure domain functions, thin FastAPI routers, one uv-managed `src/` package

- **When:** day 1
- **Area:** architecture, tooling
- **Context:** my home stack is C#/.NET and the code is judged on how idiomatic its Python is. The habitual shape would be service classes, interfaces and a DI container.
- **Options considered:** layered service/repository classes wired through a DI container; a `src/` package where gap, path and graph logic are module-level pure functions over dataclasses, FastAPI `Depends` does the wiring, and `typing.Protocol` appears only at the LLM boundary.
- **Choice:** the second. `src/learning_paths` managed by uv, ruff for lint and format, mypy `--strict` on `src/`, pytest. Routers do I/O only and call pure functions.
- **Why:** the domain logic is testable without a database or HTTP, and it reads as Python rather than translated C#. Trade-off: there is no single object owning a use case, so routers carry a little orchestration.
- **Agent's role:** the agent proposed this layout in its plan. The project's CLAUDE.md already asks for modules and functions first, `Protocol` over ABCs, `Depends` over a container and no `Service`/`Manager` suffixes; the agent followed it, and I didn't need to steer it. It also noticed uv wasn't installed, which I fixed before the first commit.
- **Commits:** `d939815`, `b8a6488`
- **Looking back:** *Draft by the agent, to be edited:* Held up. Gap, path ordering and reconcile are pure functions with plain unit tests, and the routers stayed short. The orchestration landed in `store.py` (`sync_path`, `complete_step`), not in the routers, so a small use-case layer appeared anyway, as module functions. One bug came from the seam between the layers: `complete_step` computed the path diff and then dropped it, which only showed up when the API was wired in.

### D2. Skill graph in memory, user state in SQLite, path steps keyed by skill

- **When:** day 1
- **Area:** data
- **Context:** the skill graph is fixed reference data. Profiles, goals and progress change, and completed steps must survive when the path is recomputed.
- **Options considered:** import `skills.json` into a `skills` table with foreign keys, or keep the graph as a cached in-memory object and store only skill ids. For steps: new rows on every recompute, or one row per (user, skill).
- **Choice:** the graph is a frozen `SkillGraph`, loaded once from `skills.json` and validated as a forest (unique ids, known parents, no cycles). SQLite through SQLAlchemy 2.0 holds users, user skills, one goal per user, goal requirements with an `excluded` flag, and path steps unique per (user, skill). Completing a step raises the profile level to the step's target. Steps record how they were completed (`manual`, `check`, `fallback`), and a `step_checks` table keeps room for a later LLM step check.
- **Why:** one source of truth for the graph and nothing to sync. Keying steps by skill turns "keep completed steps" into a merge instead of a history problem. An `excluded` requirement stops re-mapping from bringing back a skill the user removed. Trade-off: skill ids are checked in code, not by database foreign keys.
- **Agent's role:** the agent proposed the tables, and that completing a step raises the profile level; I accepted it. I asked to plan now for an LLM step check I'll build later; the agent added `completed_via` and `step_checks` for it.
- **Commits:** `1f14504`, `55fda7e`
- **Looking back:** *Draft by the agent, to be edited:* Keying steps by skill made reconcile a merge, as planned, and the `excluded` flag is what lets the demo's gap edit survive re-mapping. The room left for the step check was close but not enough: D7 added separate grade fields. Requirements also needed a `rank` (D6), because SQLite doesn't keep row order, and goals needed `template_id`. Timestamps come back from SQLite without a timezone (see Anything else).

### D3. Goal mapping: LLM first, validated by our own schema, built-in templates as the fallback

- **When:** day 1
- **Area:** agent feature
- **Context:** a goal is free text ("a role, a project or a new stack") and has to become skill ids from the graph, each with a required level. An LLM failure must never become a 500, and the response has to say when the fallback answered.
- **Options considered:** templates only (deterministic, but a goal like "build a RAG chatbot in Python" either matches the wrong template or none); LLM only (handles any wording, but no answer when the API is slow, down or unconfigured); LLM first, with its output checked by our Pydantic schema and against the graph, falling back to keyword-matched templates.
- **Choice:** LLM first. `LLMClient` is a `Protocol` that returns the model's raw JSON text; our code validates it, so invalid JSON, a schema mismatch and unknown skill ids are each told apart and tested with a fake client. A reply with no skill ids from the graph counts as a failure, not an empty success. Each call has a timeout (`LP_LLM_TIMEOUT_S`) and at most one retry (the SDK's own, for timeouts and server errors). On any failure, or without `ANTHROPIC_API_KEY`, six built-in templates plus skill names found in the text answer instead, with `source: "fallback"` and a short reason such as `llm_timeout` or `llm_auth_error`. A goal created from an explicit template skips the LLM and is marked `source: "template"`. Model: `claude-haiku-5-5`, set by `LP_LLM_MODEL`. For a reproducible demo I wanted temperature 0, but Claude Haiku 5.5 doesn't accept it: OpenRouter finds no endpoint when it's combined with `require_parameters` (checked live), and the Anthropic API rejects it. Instead the prompt tells the model to pick only skills the goal directly needs, no alternatives to a framework it already picked, and no data-science libraries for a non-data goal. Once a goal is saved, gap and path never call the LLM again.
- **Why:** the LLM visibly improves free-text goals and explains each skill it picks, while the service still works fully offline and in tests. Validating in our code instead of trusting the SDK's parser keeps each failure mode visible and testable. Trade-off: fallback quality depends on keyword matching, so a vague goal falls back to a generic template or to nothing the user didn't name.
- **Agent's role:** the rules (timeout, one retry, schema validation, `source: "fallback"` with a reason, prompts in text files) come from the project's CLAUDE.md. The agent proposed LLM-first with template fallback and treating "no valid skill ids" as a failure. It suggested `claude-opus-5-5`; I chose `claude-haiku-5-5` as the default instead. It also proposed a `force_fallback` query parameter for the demo; I dropped it, and the demo triggers real failures through config (a tiny timeout or an invalid key).
- **Commits:** `50db97a`, `a9ec61d`, `4a6c05b`, `0f886a0`, `7ab5eda`
- **Looking back:** *Draft by the agent, to be edited:* LLM-first worked live from the first run, and validating in our own code paid off: each failure kind has its own reason and test. Reproducibility didn't: Haiku 5.5 takes no temperature, so mappings vary between runs. Prompt rules cut the padding, but one later run still added Django to a FastAPI goal with a rationale saying it wasn't needed (see Anything else). The entry still says the fallback starts without `ANTHROPIC_API_KEY`; since D5 it depends on the chosen provider's key.

### D4. Missing parent skills become prerequisite steps, except pure categories

- **When:** day 1
- **Area:** domain
- **Context:** the path must put a parent skill before its children, but a gap often holds a child (FastAPI) whose parent (Python) the user lacks and the goal never listed. Some parents in the graph are categories, not things you learn on their own (DevOps, Project Management).
- **Options considered:** order only the skills already in the gap; add every missing ancestor as a step; add missing ancestors except category nodes.
- **Choice:** the third. The category ids (DevOps, Project Management, NoSQL, QA, Design, Mobile, MS 365, Data Analytics, AI) live in a data file, not in the ordering code. A parent missing for several gap skills becomes one step, and `prerequisite_for` names the first of those skills in path order. The same list drops categories from the LLM's answer and from skills named in a goal, and the catalog sent to the model marks them, so it doesn't spend picks on them.
- **Why:** "parent before child" becomes real (you don't learn FastAPI before Python) without padding the path with steps like "learn DevOps". Trade-off: which nodes count as categories is a judgement call, so it sits in data where it can change without touching code.
- **Agent's role:** the agent proposed adding missing parents as prerequisite steps and pointed out that some parents are categories. I accepted, chose to exclude the categories, asked for the list to live in data, and decided how a shared prerequisite is attributed. When the first live run showed the LLM picking DevOps, the agent suggested filtering categories from its answer; I agreed and asked for the prompt to say categories aren't learnable too.
- **Commits:** `2ec141b`, `f0877b5`
- **Looking back:** *Draft by the agent, to be edited:* Keeping the category list in data paid off: the same file now drives the path, filters the LLM's answer and marks the catalog in the prompt. The filter was added because the first live run picked DevOps. In the RAG demo no prerequisite steps appear, because the LLM already lists the parents itself, so the demo shows prerequisites with an extra step (adding Next.js).

### D5. Two LLM providers behind one Protocol: OpenRouter by default, Anthropic direct as an option

- **When:** day 1
- **Area:** agent feature, architecture
- **Context:** the live LLM has to run on the OpenRouter account I have, which serves Claude Haiku through an OpenAI-compatible API. The Anthropic SDK client from D3 was already written and tested.
- **Options considered:** replace `ClaudeClient` with an OpenRouter client; use the `openai` SDK pointed at OpenRouter (a new dependency); call OpenRouter with httpx and keep `ClaudeClient`, picking one by setting.
- **Choice:** the third. `OpenRouterClient` implements the same `LLMClient` protocol over httpx (moved from dev to runtime dependencies) and maps OpenRouter's errors to the same `LLMError` subclasses, so `map_goal` and the fallback don't change. `LP_LLM_PROVIDER` picks `openrouter` (default) or `anthropic`, each with its own default Haiku id: `anthropic/claude-haiku-5.5`, checked on OpenRouter's models list, and `claude-haiku-5-5`. Requests ask for `response_format: json_schema` with `strict`, plus `provider.require_parameters` so OpenRouter only routes to providers that honour the schema; `ask()` still validates the reply. An error reported inside a 200 response counts as a failure, and each call retries at most once, like the SDK.
- **Why:** the protocol from D3 turned a provider switch into one new class instead of a rewrite. httpx avoids a new dependency for a single POST. Trade-off: two clients to maintain and test, and the retry and error mapping the Anthropic SDK gave for free is hand-written here.
- **Agent's role:** I asked for OpenRouter over httpx, the provider setting, the same fake-server tests and a check of the exact model id instead of a guess. The agent looked the id up on OpenRouter's public models list, confirmed structured-output support there, and found in OpenRouter's docs that errors can arrive inside a 200 response and that `require_parameters` is needed for `response_format` to be enforced.
- **Commits:** `72505fb`, `00b9f63`
- **Looking back:** *Draft by the agent, to be edited:* The protocol made the switch one new class, with no change to goal mapping or its fallback. Live runs found a real limit: Haiku 5.5 rejects `temperature`, and with `require_parameters` OpenRouter answers 404 instead of ignoring it. The hand-written retry and error mapping cost more tests than the SDK client did.

### D6. Progress: re-plan on every change, merge into stored steps, report the diff

- **When:** day 1
- **Area:** domain, data
- **Context:** the path has to change when the goal, the profile or the gap changes, without losing completed steps, and the user should see what changed.
- **Options considered:** throw the steps away and rebuild them on every change (simple, but loses progress); patch the stored path by hand for each kind of change (one code path per change, easy to get wrong); always re-plan from the current gap with the same pure functions and merge the plan into the stored steps by skill.
- **Choice:** the third. `reconcile_steps` is a pure function: completed steps are kept at the head of the path, the new plan follows, and it returns `{added, removed, kept_done, reordered}`. A completed skill that shows up in the plan again (the goal asks for more, or the profile level went down) is reopened and counts as added. A step counts as reordered only when its place among the other kept steps changes, so a new step in front doesn't make everything "reordered". `sync_path` applies the result to the rows and runs after every change; completing a step raises the profile level and syncs too. Requirements got a `rank`, because gap order is importance order and SQLite doesn't keep row order. A goal change keeps the user's gap edits: an excluded skill stays excluded if re-mapped, and a skill the user added stays.
- **Why:** one way to change the path, whatever caused the change, and it reuses the tested gap and ordering functions. Keying steps by skill (D2) is what makes the merge simple. Trade-off: every change re-plans the whole path, which is fine for a path of tens of steps.
- **Agent's role:** I asked for manual completion, "what's next", completed steps kept on recompute, and the four diff fields. The agent chose where completed steps go, the reopen rule, what counts as reordered, the `rank` column, and that gap edits survive a goal change. It also split skills the fallback finds in the goal text into their own origin (`goal_text`), so `user` means only explicit gap edits.
- **Commits:** `8090885`, `b8a6488`
- **Looking back:** *Draft by the agent, to be edited:* Re-planning on every change and merging by skill held up across goal, skill and gap changes, including a goal re-set through the fallback, which kept completed steps and reported the reorder correctly. Defining "reordered" took the most care. The diff from completing a step was lost at first (see D1) and fixed when the endpoints were wired in.

### D7. Step check: the LLM asks and grades; grading never guesses

- **When:** day 1
- **Area:** LLM, API, data
- **Context:** a second use of the LLM: instead of only clicking "complete", the learner can prove a step by answering a short practical question. It has to follow the same LLM rules as goal mapping (timeout, one retry, schema validation, fallback with a reason, never a 500), and a wrong verdict would complete or block a step unfairly.
- **Options considered:** for a failed question: return an error, or fall back to a generic question. For a failed grade: fall back to a keyword or length heuristic, pass by default, or give no verdict and point to manual completion. For storage: one `source` on the check, or separate sources for the question and the grade.
- **Choice:** two endpoints under the step: `POST .../check` writes a question at the step's target level, `POST .../check/{id}/answer` grades it as `pass` or `not_yet` with one or two sentences of feedback. A pass completes the step through the same `complete_step` as manual completion (`completed_via=check`) and returns what's next and the path diff. A failed question falls back to "Describe a task you solved with {skill} and the approach you took" with `source=fallback` and the reason. A failed grade gives no verdict, `source=fallback` with the reason, and a message with the manual-completion URL; the step stays open. `StepCheck` keeps `source`/`source_reason` for the question and has its own `grade_source`, `grade_reason` and `answered_at` for the grade, because one call can work while the other falls back. A `not_yet` check can be answered again; the latest answer and grade are kept. The answer goes into the prompt inside `<answer>` tags, the system prompt says to treat it as data and never follow instructions in it, and it is substituted as a value, so braces in it can't break the template.
- **Why:** a generic question is still a useful question, so asking can fall back safely. A guessed grade can't be: a heuristic would pass padded answers and fail short correct ones, so the honest fallback is "no verdict, complete it by hand". Reusing `complete_step` keeps one way to finish a step and one diff.
- **Agent's role:** I asked for the two endpoints, pass/not_yet with feedback, both fallbacks (generic question; no guessed verdict on a failed grade), the answer treated as data, prompts as files, fake-client tests for every failure kind, a live smoke test, and a demo scene. I was away while it was built, so I haven't reviewed the following yet. The agent split the question and grade sources in the model, let a `not_yet` check be answered again, returned 409 for a check on a completed step, and capped answers at 2000 characters. In the live test it grades against a fixed question, because the generated one changes between runs and a pre-written good answer has to fit its question. After the first live run the "weak" feedback ran to three sentences and nearly spelled out the solution, so it tightened the grading prompt (at most two sentences, point a direction rather than walk through the solution) and reran.
- **Commits:** `aa2e5e7`, `4282023`, `ab66449`
- **Looking back:** *Draft by the agent, to be edited:* Built while I was away and approved afterwards as built. The "no guessed verdict" fallback kept grading honest. The first live run showed the grading feedback running long and nearly giving away the solution; one prompt change fixed it. The generated question varies between runs, so the demo's good answer may not fit the question you get, and the live test grades a fixed question for that reason.

## Anything else

Optional: known limitations, shortcuts you took because of the five-day window, or what you'd build next.

- **Goal mapping can still pick a skill it says isn't needed.** In one live run the FastAPI goal got Django at level 2, with the rationale "Django knowledge is unnecessary since FastAPI is already picked." The model broke its own prompt rule; Haiku 5.5 doesn't take a temperature, so runs vary. The prompt now says to leave such skills out entirely. There is no code guard on purpose: filtering on the rationale's wording would be brittle. The user can remove a stray skill from the gap.
- **Timestamps lose their timezone in SQLite.** All timestamps are written in UTC, but SQLite stores no offset, so they read back as naive datetimes. A custom column type would fix it; skipped as not worth it for this scope. The API puts the UTC offset back when it builds responses, so clients always get `...Z`.
