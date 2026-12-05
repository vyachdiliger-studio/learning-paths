"""ClaudeClient against a local stand-in for the API, so SDK errors map to our reasons."""

import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest
from pydantic import BaseModel, SecretStr

from learning_paths.config import Settings
from learning_paths.llm.claude import ClaudeClient
from learning_paths.llm.client import (
    LLMAPIError,
    LLMAuthError,
    LLMError,
    LLMNoAnswerError,
    LLMTimeoutError,
)


class Answer(BaseModel):
    value: int


@dataclass
class Reply:
    status: int
    body: dict[str, object]


def message(text: str, stop_reason: str = "end_turn") -> dict[str, object]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def error(kind: str) -> dict[str, object]:
    return {"type": "error", "error": {"type": kind, "message": "test"}}


@pytest.fixture
def api() -> Iterator[tuple[str, list[Reply], list[dict[str, object]]]]:
    """A local server that returns queued replies and records request bodies."""
    replies: list[Reply] = []
    requests: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            answer = replies.pop(0)
            payload = json.dumps(answer.body).encode()
            self.send_response(answer.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", replies, requests
    server.shutdown()


def client(base_url: str, timeout: float = 5.0) -> ClaudeClient:
    sdk = anthropic.Anthropic(api_key="test", base_url=base_url, timeout=timeout, max_retries=0)
    return ClaudeClient(client=sdk, model="claude-haiku-5-5")


def call(llm: ClaudeClient) -> str:
    return llm.complete_json(system="system", prompt="prompt", schema=Answer)


def test_returns_the_reply_text_and_sends_the_schema(api) -> None:  # type: ignore[no-untyped-def]
    url, replies, requests = api
    replies.append(Reply(200, message('{"value": 7}')))

    assert call(client(url)) == '{"value": 7}'

    sent = requests[0]
    assert sent["model"] == "claude-haiku-5-5"
    assert sent["output_config"]["format"]["type"] == "json_schema"  # type: ignore[index]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (Reply(401, error("authentication_error")), LLMAuthError),
        (Reply(529, error("overloaded_error")), LLMAPIError),
        (Reply(400, error("invalid_request_error")), LLMAPIError),
        (Reply(200, message("", stop_reason="refusal")), LLMNoAnswerError),
        (Reply(200, message('{"value": 1', stop_reason="max_tokens")), LLMNoAnswerError),
    ],
)
def test_maps_api_outcomes_to_llm_errors(api, reply: Reply, expected: type[LLMError]) -> None:  # type: ignore[no-untyped-def]
    url, replies, _ = api
    replies.append(reply)

    with pytest.raises(expected):
        call(client(url))


def test_a_server_that_never_answers_is_a_timeout() -> None:
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()  # accepts the connection, never replies
        port = silent.getsockname()[1]

        with pytest.raises(LLMTimeoutError):
            call(client(f"http://127.0.0.1:{port}", timeout=0.3))


def test_no_api_key_means_no_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    assert ClaudeClient.from_settings(Settings()) is None


def test_api_key_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("LP_LLM_TIMEOUT_S", "2.5")

    settings = Settings()
    llm = ClaudeClient.from_settings(settings)

    assert settings.anthropic_api_key == SecretStr("sk-test-not-real")
    assert "sk-test" not in repr(settings)
    assert llm is not None
    assert llm.client.timeout == 2.5
    assert llm.client.max_retries == 1
