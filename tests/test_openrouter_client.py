"""OpenRouterClient against a local stand-in for the OpenRouter API."""

import httpx
import pytest
from pydantic import BaseModel

from learning_paths.config import Settings
from learning_paths.llm.client import (
    LLMAPIError,
    LLMAuthError,
    LLMError,
    LLMNoAnswerError,
    LLMTimeoutError,
    LLMUnreachableError,
)
from learning_paths.llm.openrouter import OpenRouterClient

from .conftest import FakeAPI, Reply


class Answer(BaseModel):
    value: int


def completion(content: str | None, finish_reason: str = "stop") -> dict[str, object]:
    return {
        "id": "gen-test",
        "object": "chat.completion",
        "model": "anthropic/claude-haiku-5.5",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
            }
        ],
    }


def error(code: int) -> dict[str, object]:
    return {"error": {"code": code, "message": "test"}}


def client(base_url: str, timeout: float = 5.0) -> OpenRouterClient:
    http = httpx.Client(
        base_url=base_url, timeout=timeout, headers={"Authorization": "Bearer test"}
    )
    return OpenRouterClient(http=http, model="anthropic/claude-haiku-5.5")


def call(llm: OpenRouterClient) -> str:
    return llm.complete_json(system="system", prompt="prompt", schema=Answer)


def test_returns_the_reply_text_and_asks_for_strict_json(fake_api: FakeAPI) -> None:
    fake_api.replies.append(Reply(200, completion('{"value": 7}')))

    assert call(client(fake_api.url)) == '{"value": 7}'

    request = fake_api.received[0]
    assert request.path == "/chat/completions"
    assert request.headers["Authorization"] == "Bearer test"
    body = request.body
    assert body["model"] == "anthropic/claude-haiku-5.5"
    assert body["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "prompt"},
    ]
    assert body["response_format"]["type"] == "json_schema"  # type: ignore[index]
    assert body["response_format"]["json_schema"]["strict"] is True  # type: ignore[index]
    assert body["provider"] == {"require_parameters": True}


@pytest.mark.parametrize(
    ("replies", "expected"),
    [
        ([Reply(401, error(401))], LLMAuthError),
        ([Reply(402, error(402))], LLMAPIError),  # out of credits
        ([Reply(403, error(403))], LLMNoAnswerError),  # moderation
        ([Reply(400, error(400))], LLMAPIError),
        ([Reply(408, error(408)), Reply(408, error(408))], LLMTimeoutError),
        ([Reply(503, error(503)), Reply(503, error(503))], LLMAPIError),
        ([Reply(200, error(502))], LLMAPIError),  # error reported inside a 200
        ([Reply(200, "<html>not json</html>")], LLMAPIError),
        ([Reply(200, {"choices": []})], LLMNoAnswerError),
        ([Reply(200, completion('{"value": 1', finish_reason="length"))], LLMNoAnswerError),
        ([Reply(200, completion(None, finish_reason="content_filter"))], LLMNoAnswerError),
        ([Reply(200, completion(""))], LLMNoAnswerError),
    ],
)
def test_maps_api_outcomes_to_llm_errors(
    fake_api: FakeAPI, replies: list[Reply], expected: type[LLMError]
) -> None:
    fake_api.replies.extend(replies)

    with pytest.raises(expected):
        call(client(fake_api.url))

    assert len(fake_api.received) == len(replies)


def test_retries_once_after_a_transient_error(fake_api: FakeAPI) -> None:
    fake_api.replies += [Reply(429, error(429)), Reply(200, completion('{"value": 3}'))]

    assert call(client(fake_api.url)) == '{"value": 3}'
    assert len(fake_api.received) == 2


def test_does_not_retry_a_permanent_error(fake_api: FakeAPI) -> None:
    fake_api.replies.append(Reply(401, error(401)))

    with pytest.raises(LLMAuthError):
        call(client(fake_api.url))

    assert len(fake_api.received) == 1


def test_a_server_that_never_answers_is_a_timeout(silent_server_url: str) -> None:
    with pytest.raises(LLMTimeoutError):
        call(client(silent_server_url, timeout=0.2))


def test_a_failed_connection_is_unreachable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    http = httpx.Client(base_url="http://test", transport=httpx.MockTransport(refuse))
    llm = OpenRouterClient(http=http, model="anthropic/claude-haiku-5.5")

    with pytest.raises(LLMUnreachableError):
        call(llm)


def test_no_api_key_means_no_client() -> None:
    assert OpenRouterClient.from_settings(Settings()) is None


def test_settings_build_an_authorised_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-real")
    monkeypatch.setenv("LP_LLM_TIMEOUT_S", "2.5")

    settings = Settings()
    llm = OpenRouterClient.from_settings(settings)

    assert "sk-or-test" not in repr(settings)
    assert llm is not None
    assert llm.model == "anthropic/claude-haiku-5.5"
    assert llm.http.headers["Authorization"] == "Bearer sk-or-test-not-real"
    assert llm.http.timeout.read == 2.5
