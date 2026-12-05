"""Built-in goal templates and the keyword matching the fallback relies on."""

import re
from collections.abc import Iterable
from functools import cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from learning_paths.graph import SkillGraph


class TemplateSkill(BaseModel):
    model_config = ConfigDict(frozen=True)

    skill_id: int
    level: int = Field(ge=1, le=5)


class GoalTemplate(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    aliases: tuple[str, ...]
    skills: tuple[TemplateSkill, ...]


_template_list = TypeAdapter(tuple[GoalTemplate, ...])


@cache
def load_templates() -> tuple[GoalTemplate, ...]:
    raw = files("learning_paths").joinpath("data", "templates.json").read_bytes()
    return _template_list.validate_json(raw)


def check_templates(templates: Iterable[GoalTemplate], graph: SkillGraph) -> None:
    """Fail at startup, not at request time, if a template names a skill the graph lacks."""
    unknown = {
        (template.id, skill.skill_id)
        for template in templates
        for skill in template.skills
        if skill.skill_id not in graph
    }
    if unknown:
        raise ValueError(f"templates reference unknown skills: {sorted(unknown)}")


def mentions(text: str, term: str) -> bool:
    """Whole-word, case-insensitive match that also works for terms like 'C#' and '.NET'."""
    return re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", text.lower()) is not None


def match_template(text: str, templates: Iterable[GoalTemplate]) -> GoalTemplate | None:
    """The template whose name and aliases the text mentions most; ties go to the earlier one."""
    best, best_score = None, 0
    for template in templates:
        score = sum(mentions(text, term) for term in (template.name, *template.aliases))
        if score > best_score:
            best, best_score = template, score
    return best


def skills_named_in(text: str, graph: SkillGraph) -> list[int]:
    return [skill.id for skill in graph.skills.values() if mentions(text, skill.name)]
