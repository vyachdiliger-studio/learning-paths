"""Choosing the LLM provider from settings."""

from learning_paths.config import Settings
from learning_paths.llm.claude import ClaudeClient
from learning_paths.llm.client import LLMClient
from learning_paths.llm.openrouter import OpenRouterClient


def make_llm(settings: Settings) -> LLMClient | None:
    """The configured provider's client, or None when its API key is not set."""
    match settings.llm_provider:
        case "openrouter":
            return OpenRouterClient.from_settings(settings)
        case "anthropic":
            return ClaudeClient.from_settings(settings)
