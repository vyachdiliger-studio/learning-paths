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
| LLM used in the agent feature | Claude Haiku 5.5 (`claude-haiku-5-5`), configurable via `LP_LLM_MODEL` |
| Extensions built, if any | |

## Decisions

### D1. Pure domain functions, thin FastAPI routers, one uv-managed `src/` package

- **When:** day 1
- **Area:** architecture, tooling
- **Context:** my home stack is C#/.NET and the code is judged on how idiomatic its Python is. The habitual shape would be service classes, interfaces and a DI container.
- **Options considered:** layered service/repository classes wired through a DI container; a `src/` package where gap, path and graph logic are module-level pure functions over dataclasses, FastAPI `Depends` does the wiring, and `typing.Protocol` appears only at the LLM boundary.
- **Choice:** the second. `src/learning_paths` managed by uv, ruff for lint and format, mypy `--strict` on `src/`, pytest. Routers do I/O only and call pure functions.
- **Why:** the domain logic is testable without a database or HTTP, and it reads as Python rather than translated C#. Trade-off: there is no single object owning a use case, so routers carry a little orchestration.
- **Agent's role:** the agent proposed this layout in its plan. The project's CLAUDE.md already asks for modules and functions first, `Protocol` over ABCs, `Depends` over a container and no `Service`/`Manager` suffixes; the agent followed it, and I didn't need to steer it. It also noticed uv wasn't installed, which I fixed before the first commit.
- **Commits:** `d939815`
- **Looking back:**

### D2. Skill graph in memory, user state in SQLite, path steps keyed by skill

- **When:** day 1
- **Area:** data
- **Context:** the skill graph is fixed reference data. Profiles, goals and progress change, and completed steps must survive when the path is recomputed.
- **Options considered:** import `skills.json` into a `skills` table with foreign keys, or keep the graph as a cached in-memory object and store only skill ids. For steps: new rows on every recompute, or one row per (user, skill).
- **Choice:** the graph is a frozen `SkillGraph`, loaded once from `skills.json` and validated as a forest (unique ids, known parents, no cycles). SQLite through SQLAlchemy 2.0 holds users, user skills, one goal per user, goal requirements with an `excluded` flag, and path steps unique per (user, skill). Completing a step raises the profile level to the step's target. Steps record how they were completed (`manual`, `check`, `fallback`), and a `step_checks` table keeps room for a later LLM step check.
- **Why:** one source of truth for the graph and nothing to sync. Keying steps by skill turns "keep completed steps" into a merge instead of a history problem. An `excluded` requirement stops re-mapping from bringing back a skill the user removed. Trade-off: skill ids are checked in code, not by database foreign keys.
- **Agent's role:** the agent proposed the tables, and that completing a step raises the profile level; I accepted it. I asked to plan now for an LLM step check I'll build later; the agent added `completed_via` and `step_checks` for it.
- **Commits:** `1f14504`, `55fda7e`
- **Looking back:**

## Anything else

Optional: known limitations, shortcuts you took because of the five-day window, or what you'd build next.

- **Timestamps lose their timezone in SQLite.** All timestamps are written in UTC, but SQLite stores no offset, so they read back as naive datetimes. A custom column type would fix it; skipped as not worth it for this scope.
