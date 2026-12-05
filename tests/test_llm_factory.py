import pytest

from learning_paths.config import Settings
from learning_paths.llm.claude import ClaudeClient
from learning_paths.llm.factory import make_llm
from learning_paths.llm.openrouter import OpenRouterClient


def test_defaults_to_openrouter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-real")

    assert isinstance(make_llm(Settings()), OpenRouterClient)


def test_anthropic_provider_uses_the_anthropic_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LP_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-real")

    assert isinstance(make_llm(Settings()), ClaudeClient)


@pytest.mark.parametrize(
    ("provider", "key_variable"),
    [("openrouter", "ANTHROPIC_API_KEY"), ("anthropic", "OPENROUTER_API_KEY")],
)
def test_no_client_without_the_chosen_providers_key(
    monkeypatch: pytest.MonkeyPatch, provider: str, key_variable: str
) -> None:
    monkeypatch.setenv("LP_LLM_PROVIDER", provider)
    monkeypatch.setenv(key_variable, "a key for the other provider")

    assert make_llm(Settings()) is None


def test_model_can_be_overridden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-real")
    monkeypatch.setenv("LP_LLM_MODEL", "anthropic/claude-haiku-4.5")

    llm = make_llm(Settings())

    assert isinstance(llm, OpenRouterClient)
    assert llm.model == "anthropic/claude-haiku-4.5"
