"""`LLMClient` backed by the Anthropic API."""

from dataclasses import dataclass
from typing import Self

import anthropic
from pydantic import BaseModel

from learning_paths.config import Settings
from learning_paths.llm.client import (
    LLMAPIError,
    LLMAuthError,
    LLMNoAnswerError,
    LLMTimeoutError,
    LLMUnreachableError,
)

DEFAULT_MODEL = "claude-haiku-5-5"


@dataclass(frozen=True, slots=True)
class ClaudeClient:
    client: anthropic.Anthropic
    model: str
    max_tokens: int = 8192

    @classmethod
    def from_settings(cls, settings: Settings) -> Self | None:
        """None when no API key is configured: callers then answer from the fallback."""
        if settings.anthropic_api_key is None:
            return None
        client = anthropic.Anthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            timeout=settings.llm_timeout_s,
            max_retries=1,  # the SDK retries timeouts, connection errors, 429 and 5xx once
        )
        return cls(client=client, model=settings.llm_model or DEFAULT_MODEL)

    def complete_json(self, *, system: str, prompt: str, schema: type[BaseModel]) -> str:
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
                },
            )
        except anthropic.APITimeoutError as exc:
            raise LLMTimeoutError("request timed out") from exc
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise LLMAuthError(f"status {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnreachableError("could not connect") from exc
        except anthropic.APIStatusError as exc:
            raise LLMAPIError(f"status {exc.status_code}") from exc
        except anthropic.AnthropicError as exc:
            raise LLMAPIError(type(exc).__name__) from exc

        if response.stop_reason != "end_turn":
            raise LLMNoAnswerError(f"stop_reason={response.stop_reason}")
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise LLMNoAnswerError("reply had no text")
        return text
