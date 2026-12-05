"""What the app needs from an LLM, the ways a call can fail, and output validation."""

from functools import cache
from importlib.resources import files
from typing import Protocol

from pydantic import BaseModel, ValidationError


class LLMError(Exception):
    """An LLM call gave no usable answer. `reason` is short and safe to show to users."""

    reason = "llm_error"


class LLMTimeoutError(LLMError):
    reason = "llm_timeout"


class LLMAuthError(LLMError):
    reason = "llm_auth_error"


class LLMUnreachableError(LLMError):
    reason = "llm_unreachable"


class LLMAPIError(LLMError):
    reason = "llm_api_error"


class LLMNoAnswerError(LLMError):
    """The model stopped without a complete reply: a refusal, or it ran out of tokens."""

    reason = "llm_no_answer"


class LLMInvalidJSONError(LLMError):
    reason = "llm_invalid_json"


class LLMSchemaMismatchError(LLMError):
    reason = "llm_schema_mismatch"


class LLMClient(Protocol):
    def complete_json(self, *, system: str, prompt: str, schema: type[BaseModel]) -> str:
        """The model's reply as JSON text meant to match `schema`. Raises `LLMError`."""
        ...


def ask[T: BaseModel](llm: LLMClient, *, system: str, prompt: str, schema: type[T]) -> T:
    """Call the LLM and validate its reply ourselves, telling bad JSON from a wrong shape."""
    raw = llm.complete_json(system=system, prompt=prompt, schema=schema)
    try:
        return schema.model_validate_json(raw)
    except ValidationError as exc:
        if any(error["type"] == "json_invalid" for error in exc.errors()):
            raise LLMInvalidJSONError(str(exc)) from exc
        raise LLMSchemaMismatchError(str(exc)) from exc


@cache
def load_prompt(name: str) -> str:
    return files("learning_paths").joinpath("prompts", f"{name}.txt").read_text(encoding="utf-8")
