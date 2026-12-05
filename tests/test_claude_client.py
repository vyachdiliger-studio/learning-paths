"""ClaudeClient against a local stand-in for the Anthropic API."""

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

from .conftest import FakeAPI, Reply


class Answer(BaseModel):
    value: int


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


def client(base_url: str, timeout: float = 5.0) -> ClaudeClient:
    sdk = anthropic.Anthropic(api_key="test", base_url=base_url, timeout=timeout, max_retries=0)
    return ClaudeClient(client=sdk, model="claude-haiku-5-5")


def call(llm: ClaudeClient) -> str:
    return llm.complete_json(system="system", prompt="prompt", schema=Answer)


def test_returns_the_reply_text_and_sends_the_schema(fake_api: FakeAPI) -> None:
    fake_api.replies.append(Reply(200, message('{"value": 7}')))

    assert call(client(fake_api.url)) == '{"value": 7}'

    sent = fake_api.received[0].body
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
def test_maps_api_outcomes_to_llm_errors(
    fake_api: FakeAPI, reply: Reply, expected: type[LLMError]
) -> None:
    fake_api.replies.append(reply)

    with pytest.raises(expected):
        call(client(fake_api.url))


def test_a_server_that_never_answers_is_a_timeout(silent_server_url: str) -> None:
    with pytest.raises(LLMTimeoutError):
        call(client(silent_server_url, timeout=0.3))


def test_no_api_key_means_no_client() -> None:
    assert ClaudeClient.from_settings(Settings()) is None


def test_api_key_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("LP_LLM_TIMEOUT_S", "2.5")

    settings = Settings()
    llm = ClaudeClient.from_settings(settings)

    assert settings.anthropic_api_key == SecretStr("sk-test-not-real")
    assert "sk-test" not in repr(settings)
    assert llm is not None
    assert llm.model == "claude-haiku-5-5"
    assert llm.client.timeout == 2.5
    assert llm.client.max_retries == 1
