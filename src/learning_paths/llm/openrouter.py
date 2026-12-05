"""`LLMClient` backed by OpenRouter's OpenAI-compatible chat completions API."""

from dataclasses import dataclass
from typing import Any, Self

import anthropic
import httpx
from pydantic import BaseModel, ValidationError

from learning_paths.config import Settings
from learning_paths.llm.client import (
    LLMAPIError,
    LLMAuthError,
    LLMNoAnswerError,
    LLMTimeoutError,
    LLMUnreachableError,
)

BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "anthropic/claude-haiku-5.5"
RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})


class _Message(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    message: _Message
    finish_reason: str | None = None


class _Completion(BaseModel):
    choices: list[_Choice] = []
    error: dict[str, Any] | None = None  # OpenRouter may report errors inside a 200 response


@dataclass(frozen=True, slots=True)
class OpenRouterClient:
    http: httpx.Client
    model: str
    max_tokens: int = 8192

    @classmethod
    def from_settings(cls, settings: Settings) -> Self | None:
        """None when no API key is configured: callers then answer from the fallback."""
        if settings.openrouter_api_key is None:
            return None
        http = httpx.Client(
            base_url=BASE_URL,
            timeout=settings.llm_timeout_s,
            headers={
                "Authorization": f"Bearer {settings.openrouter_api_key.get_secret_value()}",
                "X-Title": "Learning Paths",
            },
        )
        return cls(http=http, model=settings.llm_model or DEFAULT_MODEL)

    def complete_json(self, *, system: str, prompt: str, schema: type[BaseModel]) -> str:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": True,
                    # The model behind this is Claude, so reuse the SDK's rules for strict schemas.
                    "schema": anthropic.transform_schema(schema),
                },
            },
            # Only route to providers that honour response_format, instead of silently ignoring it.
            "provider": {"require_parameters": True},
            "reasoning": {"effort": "low"},
        }
        return _reply_text(self._post(body))

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        """POST with at most one retry, for timeouts, connection errors, 408, 429 and 5xx."""
        last_attempt = 2
        for attempt in range(1, last_attempt + 1):
            try:
                response = self.http.post("/chat/completions", json=body)
            except httpx.TimeoutException as exc:
                if attempt == last_attempt:
                    raise LLMTimeoutError("request timed out") from exc
            except httpx.TransportError as exc:
                if attempt == last_attempt:
                    raise LLMUnreachableError("could not connect") from exc
            else:
                if response.status_code not in RETRYABLE_STATUS or attempt == last_attempt:
                    return response
        raise AssertionError("the loop always returns or raises on its last attempt")


def _reply_text(response: httpx.Response) -> str:
    status = response.status_code
    if status == 401:
        raise LLMAuthError("status 401")
    if status == 403:  # moderation or guardrail block
        raise LLMNoAnswerError("status 403")
    if status == 408:
        raise LLMTimeoutError("status 408")
    if status >= 400:
        raise LLMAPIError(f"status {status}")

    try:
        completion = _Completion.model_validate_json(response.content)
    except ValidationError as exc:
        raise LLMAPIError("unreadable response body") from exc
    if completion.error is not None:
        raise LLMAPIError(f"error in body: {completion.error.get('code')}")
    if not completion.choices:
        raise LLMNoAnswerError("no choices")

    choice = completion.choices[0]
    if choice.finish_reason != "stop":
        raise LLMNoAnswerError(f"finish_reason={choice.finish_reason}")
    if not choice.message.content:
        raise LLMNoAnswerError("reply had no text")
    return choice.message.content
