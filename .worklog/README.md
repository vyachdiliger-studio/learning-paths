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

Copy the block below once per decision.

### D1. Title of the decision

- **When:** day 1, 2, 3, 4 or 5
- **Area:** for example architecture, data, testing, tooling, interface, agent setup
- **Context:** what problem or question you faced
- **Options considered:** the alternatives you weighed, at least two
- **Choice:** what you went with
- **Why:** the reasons, including trade-offs you accepted
- **Agent's role:** what you asked your coding agent to do here, and where you steered, corrected or overruled it
- **Commits:** short hashes of the commits tagged `Decision: D1`, filled in as you go
- **Looking back:** would you decide the same way? What would you change with more time?

---

### D1. Pure domain functions, thin FastAPI routers, one uv-managed `src/` package

- **When:** day 1
- **Area:** architecture, tooling
- **Context:** my home stack is C#/.NET and the code is judged on how idiomatic its Python is. The habitual shape would be service classes, interfaces and a DI container.
- **Options considered:** layered service/repository classes wired through a DI container; a `src/` package where gap, path and graph logic are module-level pure functions over dataclasses, FastAPI `Depends` does the wiring, and `typing.Protocol` appears only at the LLM boundary.
- **Choice:** the second. `src/learning_paths` managed by uv, ruff for lint and format, mypy `--strict` on `src/`, pytest. Routers do I/O only and call pure functions.
- **Why:** the domain logic is testable without a database or HTTP, and it reads as Python rather than translated C#. Trade-off: there is no single object owning a use case, so routers carry a little orchestration.
- **Agent's role:** the agent proposed this layout in its plan. The project's CLAUDE.md already asks for modules and functions first, `Protocol` over ABCs, `Depends` over a container and no `Service`/`Manager` suffixes; the agent followed it, and I didn't need to steer it. It also noticed uv wasn't installed, which I fixed before the first commit.
- **Commits:**
- **Looking back:**

## Anything else

Optional: known limitations, shortcuts you took because of the five-day window, or what you'd build next.
