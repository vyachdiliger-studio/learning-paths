import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from pydantic import BaseModel
from sqlalchemy.orm import Session

from learning_paths.config import Settings
from learning_paths.db import init_db, make_engine
from learning_paths.graph import SkillGraph, load_graph
from learning_paths.llm.client import LLMError

SKILLS_JSON = Path(__file__).parents[1] / "skills.json"
API_KEY_VARIABLES = ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY")


@pytest.fixture(autouse=True)
def no_real_api_keys(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Keys from the developer's shell must never reach a test, except the live smoke tests."""
    if request.node.get_closest_marker("live") is None:
        for name in API_KEY_VARIABLES:
            monkeypatch.delenv(name, raising=False)


@dataclass
class FakeLLM:
    """Replies with fixed text, or raises a fixed error, and records every prompt.

    Replies in `queue` are used first, one per call; after that, `reply` answers every call.
    """

    reply: str | LLMError
    queue: list[str | LLMError] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)
    systems: list[str] = field(default_factory=list)

    def complete_json(self, *, system: str, prompt: str, schema: type[BaseModel]) -> str:
        self.prompts.append(prompt)
        self.systems.append(system)
        reply = self.queue.pop(0) if self.queue else self.reply
        if isinstance(reply, LLMError):
            raise reply
        return reply


@dataclass
class Reply:
    status: int
    body: object  # sent as JSON, or as-is when it is a str


@dataclass
class Received:
    path: str
    headers: dict[str, str]
    body: dict[str, object]


@dataclass
class FakeAPI:
    """A local HTTP server standing in for an LLM provider: queued replies, recorded requests."""

    url: str
    replies: list[Reply] = field(default_factory=list)
    received: list[Received] = field(default_factory=list)


@pytest.fixture
def fake_api() -> Iterator[FakeAPI]:
    api = FakeAPI(url="")

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            api.received.append(Received(self.path, dict(self.headers), json.loads(raw)))
            reply = api.replies.pop(0)
            payload = (
                reply.body if isinstance(reply.body, str) else json.dumps(reply.body)
            ).encode()
            self.send_response(reply.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    api.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield api
    server.shutdown()


@pytest.fixture
def silent_server_url() -> Iterator[str]:
    """Accepts connections and never replies: every request to it times out."""
    import socket

    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        yield f"http://127.0.0.1:{silent.getsockname()[1]}"


@pytest.fixture
def settings() -> Settings:
    return Settings(skills_path=SKILLS_JSON, database_url="sqlite://")


@pytest.fixture
def graph() -> SkillGraph:
    return load_graph(SKILLS_JSON)


@pytest.fixture
def session(settings: Settings) -> Iterator[Session]:
    engine = make_engine(settings.database_url)
    init_db(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
