"""Turning a goal into required skills: the LLM when it can, templates when it can't."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from learning_paths.graph import SkillGraph
from learning_paths.llm.client import LLMClient, LLMError, ask, load_prompt
from learning_paths.models import GoalKind, RequirementOrigin, Source
from learning_paths.templates import GoalTemplate, match_template, skills_named_in

logger = logging.getLogger(__name__)

NAMED_SKILL_LEVEL = 3
"""Required level for a skill the goal names outright, when no template says otherwise."""


class MappedSkill(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: int
    required_level: int = Field(ge=1, le=5)
    why: str = Field(max_length=200)


class GoalMappingReply(BaseModel):
    """The shape the LLM must reply with."""

    model_config = ConfigDict(extra="forbid")

    skills: list[MappedSkill] = Field(min_length=1, max_length=15)


class LLMNoUsableSkillsError(LLMError):
    """The reply was well-formed but every skill was unknown to the graph or a category."""

    reason = "llm_no_usable_skills"


@dataclass(frozen=True, slots=True)
class Requirement:
    skill_id: int
    required_level: int
    origin: RequirementOrigin
    rationale: str | None = None


@dataclass(frozen=True, slots=True)
class GoalMapping:
    requirements: tuple[Requirement, ...]
    source: Source
    reason: str | None = None
    template_id: str | None = None


def map_goal(
    kind: GoalKind,
    text: str,
    *,
    graph: SkillGraph,
    categories: frozenset[int],
    templates: Iterable[GoalTemplate],
    llm: LLMClient | None,
) -> GoalMapping:
    if llm is None:
        return fallback_mapping(text, graph, categories, templates, reason="llm_disabled")
    try:
        return _map_with_llm(kind, text, graph, categories, llm)
    except LLMError as exc:
        logger.warning("goal mapping fell back to templates: %s", exc.reason)
        return fallback_mapping(text, graph, categories, templates, reason=exc.reason)


def from_template(template: GoalTemplate) -> GoalMapping:
    """A goal the user built from a template explicitly: no LLM involved."""
    requirements = tuple(
        Requirement(s.skill_id, s.level, RequirementOrigin.TEMPLATE, f"part of {template.name}")
        for s in template.skills
    )
    return GoalMapping(requirements, Source.TEMPLATE, template_id=template.id)


def fallback_mapping(
    text: str,
    graph: SkillGraph,
    categories: frozenset[int],
    templates: Iterable[GoalTemplate],
    *,
    reason: str,
) -> GoalMapping:
    """The best template for the text, plus any learnable skill the text names outright."""
    template = match_template(text, templates)
    requirements = list(from_template(template).requirements) if template else []
    covered = {r.skill_id for r in requirements} | categories
    requirements += [
        Requirement(skill_id, NAMED_SKILL_LEVEL, RequirementOrigin.GOAL_TEXT, "named in your goal")
        for skill_id in skills_named_in(text, graph)
        if skill_id not in covered
    ]
    return GoalMapping(
        tuple(requirements),
        Source.FALLBACK,
        reason=reason,
        template_id=template.id if template else None,
    )


def skill_catalog(graph: SkillGraph, categories: frozenset[int]) -> str:
    """One line per skill: id | name | parent | kind, where kind is 'skill' or 'category'."""
    return "\n".join(
        " | ".join(
            (
                str(skill.id),
                skill.name,
                graph[skill.parent_id].name if skill.parent_id else "-",
                "category" if skill.id in categories else "skill",
            )
        )
        for skill in graph.skills.values()
    )


def _map_with_llm(
    kind: GoalKind, text: str, graph: SkillGraph, categories: frozenset[int], llm: LLMClient
) -> GoalMapping:
    reply = ask(
        llm,
        system=load_prompt("map_goal_system"),
        prompt=load_prompt("map_goal").format(
            kind=kind, goal=text, catalog=skill_catalog(graph, categories)
        ),
        schema=GoalMappingReply,
    )
    # Drop unknown ids and category nodes; for a repeated skill keep the higher level.
    best: dict[int, MappedSkill] = {}
    for skill in reply.skills:
        if skill.skill_id not in graph or skill.skill_id in categories:
            continue
        if skill.skill_id not in best or skill.required_level > best[skill.skill_id].required_level:
            best[skill.skill_id] = skill
    if not best:
        picked = [s.skill_id for s in reply.skills]
        raise LLMNoUsableSkillsError(f"no learnable graph skill among {picked}")

    requirements = tuple(
        Requirement(s.skill_id, s.required_level, RequirementOrigin.LLM, s.why)
        for s in best.values()
    )
    return GoalMapping(requirements, Source.LLM)
