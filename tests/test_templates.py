import pytest

from learning_paths.graph import SkillGraph, load_graph
from learning_paths.templates import (
    check_templates,
    load_templates,
    match_template,
    mentions,
    skills_named_in,
)

from .conftest import SKILLS_JSON


@pytest.fixture
def graph() -> SkillGraph:
    return load_graph(SKILLS_JSON)


def test_every_template_uses_skills_from_the_graph(graph: SkillGraph) -> None:
    check_templates(load_templates(), graph)


def test_template_ids_are_unique() -> None:
    ids = [t.id for t in load_templates()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I want to become a backend developer with FastAPI", "python-backend"),
        ("Move into DevOps and run Kubernetes clusters", "devops"),
        ("Build a RAG chatbot with an LLM", "ai-engineer"),
        ("Switch from Java to C# and ASP.NET", "dotnet-backend"),
    ],
)
def test_matches_the_template_mentioned_most(text: str, expected: str) -> None:
    template = match_template(text, load_templates())

    assert template is not None
    assert template.id == expected


def test_no_template_when_nothing_matches() -> None:
    assert match_template("learn to bake sourdough", load_templates()) is None


def test_finds_skills_named_in_free_text(graph: SkillGraph) -> None:
    named = skills_named_in("I'd like to learn Django and Redis, not Java", graph)

    assert set(named) == {57, 19, 56}


@pytest.mark.parametrize(
    ("text", "term", "expected"),
    [
        ("I know C# well", "C#", True),
        ("moving to .NET Core", ".NET", True),
        ("JavaScript developer", "Java", False),
        ("AWS Lambda functions", "AWS", True),
    ],
)
def test_mentions_matches_whole_words_only(text: str, term: str, expected: bool) -> None:
    assert mentions(text, term) is expected
