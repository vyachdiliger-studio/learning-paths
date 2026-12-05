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


class LLMUnknownSkillsError(LLMError):
    """The reply was well-formed but named no skill that exists in the graph."""

    reason = "llm_unknown_skills"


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
    templates: Iterable[GoalTemplate],
    llm: LLMClient | None,
) -> GoalMapping:
    if llm is None:
        return fallback_mapping(text, graph, templates, reason="llm_disabled")
    try:
        return _map_with_llm(kind, text, graph, llm)
    except LLMError as exc:
        logger.warning("goal mapping fell back to templates: %s", exc.reason)
        return fallback_mapping(text, graph, templates, reason=exc.reason)


def from_template(template: GoalTemplate) -> GoalMapping:
    """A goal the user built from a template explicitly: no LLM involved."""
    requirements = tuple(
        Requirement(s.skill_id, s.level, RequirementOrigin.TEMPLATE, f"part of {template.name}")
        for s in template.skills
    )
    return GoalMapping(requirements, Source.TEMPLATE, template_id=template.id)


def fallback_mapping(
    text: str, graph: SkillGraph, templates: Iterable[GoalTemplate], *, reason: str
) -> GoalMapping:
    """The best template for the text, plus any graph skill the text names outright."""
    template = match_template(text, templates)
    requirements = list(from_template(template).requirements) if template else []
    covered = {r.skill_id for r in requirements}
    requirements += [
        Requirement(skill_id, NAMED_SKILL_LEVEL, RequirementOrigin.USER, "named in your goal")
        for skill_id in skills_named_in(text, graph)
        if skill_id not in covered
    ]
    return GoalMapping(
        tuple(requirements),
        Source.FALLBACK,
        reason=reason,
        template_id=template.id if template else None,
    )


def skill_catalog(graph: SkillGraph) -> str:
    return "\n".join(
        f"{skill.id} | {skill.name} | {graph[skill.parent_id].name if skill.parent_id else '-'}"
        for skill in graph.skills.values()
    )


def _map_with_llm(kind: GoalKind, text: str, graph: SkillGraph, llm: LLMClient) -> GoalMapping:
    reply = ask(
        llm,
        system=load_prompt("map_goal_system"),
        prompt=load_prompt("map_goal").format(kind=kind, goal=text, catalog=skill_catalog(graph)),
        schema=GoalMappingReply,
    )
    # Drop ids the graph doesn't know; if the model named one skill twice, keep the higher level.
    best: dict[int, MappedSkill] = {}
    for skill in reply.skills:
        if skill.skill_id in graph and (
            skill.skill_id not in best or skill.required_level > best[skill.skill_id].required_level
        ):
            best[skill.skill_id] = skill
    if not best:
        raise LLMUnknownSkillsError(f"none of {[s.skill_id for s in reply.skills]} is in the graph")

    requirements = tuple(
        Requirement(s.skill_id, s.required_level, RequirementOrigin.LLM, s.why)
        for s in best.values()
    )
    return GoalMapping(requirements, Source.LLM)
