"""Turning domain objects and rows into response bodies, with skill names from the graph."""

from collections.abc import Iterable
from datetime import UTC, datetime

from learning_paths.gap import GapItem
from learning_paths.graph import SkillGraph
from learning_paths.models import Goal, PathStep, StepStatus, User
from learning_paths.progress import PathDiff
from learning_paths.schemas import (
    GapItemOut,
    GapOut,
    GoalOut,
    PathDiffOut,
    PathOut,
    RequirementOut,
    SkillRef,
    StepOut,
    UserOut,
    UserSkillOut,
)
from learning_paths.store import ordered_steps


def as_utc(moment: datetime | None) -> datetime | None:
    """SQLite drops the offset, but every timestamp is written in UTC: put it back."""
    if moment is None or moment.tzinfo is not None:
        return moment
    return moment.replace(tzinfo=UTC)


def skill_ref(graph: SkillGraph, skill_id: int) -> SkillRef:
    return SkillRef(id=skill_id, name=graph[skill_id].name)


def refs(graph: SkillGraph, skill_ids: Iterable[int]) -> list[SkillRef]:
    return [skill_ref(graph, skill_id) for skill_id in skill_ids]


def goal_out(goal: Goal, graph: SkillGraph) -> GoalOut:
    return GoalOut(
        kind=goal.kind,
        text=goal.text,
        source=goal.source,
        reason=goal.source_reason,
        template_id=goal.template_id,
        requirements=[
            RequirementOut(
                skill=skill_ref(graph, r.skill_id),
                required_level=r.required_level,
                origin=r.origin,
                excluded=r.excluded,
                rationale=r.rationale,
            )
            for r in goal.requirements
        ],
    )


def user_out(user: User, graph: SkillGraph) -> UserOut:
    return UserOut(
        id=user.id,
        name=user.name,
        skills=[
            UserSkillOut(skill=skill_ref(graph, s.skill_id), level=s.level, years=s.years)
            for s in sorted(user.skills, key=lambda s: s.skill_id)
        ],
        goal=goal_out(user.goal, graph) if user.goal else None,
    )


def gap_out(gap: Iterable[GapItem], graph: SkillGraph) -> GapOut:
    return GapOut(
        items=[
            GapItemOut(
                skill=skill_ref(graph, item.skill_id),
                required_level=item.required_level,
                current_level=item.current_level,
                kind=item.kind,
            )
            for item in gap
        ]
    )


def step_out(step: PathStep, graph: SkillGraph) -> StepOut:
    return StepOut(
        position=step.position,
        skill=skill_ref(graph, step.skill_id),
        target_level=step.target_level,
        status=step.status,
        prerequisite_for=(
            skill_ref(graph, step.prerequisite_for) if step.prerequisite_for else None
        ),
        completed_via=step.completed_via,
        completed_at=as_utc(step.completed_at),
    )


def next_out(user: User, graph: SkillGraph) -> StepOut | None:
    step = next((s for s in ordered_steps(user) if s.status is StepStatus.PENDING), None)
    return step_out(step, graph) if step else None


def path_out(user: User, graph: SkillGraph) -> PathOut:
    steps = ordered_steps(user)
    return PathOut(
        steps=[step_out(step, graph) for step in steps],
        next=next_out(user, graph),
        done=sum(step.status is StepStatus.DONE for step in steps),
        total=len(steps),
    )


def diff_out(diff: PathDiff, graph: SkillGraph) -> PathDiffOut:
    return PathDiffOut(
        added=refs(graph, diff.added),
        removed=refs(graph, diff.removed),
        kept_done=refs(graph, diff.kept_done),
        reordered=refs(graph, diff.reordered),
    )
