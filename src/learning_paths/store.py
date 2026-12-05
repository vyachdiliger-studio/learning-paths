"""Shared reads and writes: saving a goal, syncing the path, completing a step."""

from sqlalchemy.orm import Session

from learning_paths.gap import GapItem, compute_gap
from learning_paths.goal_mapping import GoalMapping
from learning_paths.graph import SkillGraph
from learning_paths.models import (
    CompletedVia,
    Goal,
    GoalKind,
    GoalRequirement,
    PathStep,
    RequirementOrigin,
    StepStatus,
    User,
    UserSkill,
    utcnow,
)
from learning_paths.path import plan_path
from learning_paths.progress import CurrentStep, PathDiff, reconcile_steps


class StepNotFoundError(LookupError):
    pass


def profile_levels(user: User) -> dict[int, int]:
    return {skill.skill_id: skill.level for skill in user.skills}


def required_levels(goal: Goal | None) -> dict[int, int]:
    """Skill id -> level for requirements the user hasn't excluded, most important first."""
    if goal is None:
        return {}
    return {r.skill_id: r.required_level for r in goal.requirements if not r.excluded}


def current_gap(user: User) -> list[GapItem]:
    return compute_gap(required_levels(user.goal), profile_levels(user))


def ordered_steps(user: User) -> list[PathStep]:
    return sorted(user.steps, key=lambda step: step.position)


def current_steps(user: User) -> list[CurrentStep]:
    return [CurrentStep(s.skill_id, s.status is StepStatus.DONE) for s in ordered_steps(user)]


def save_goal(user: User, kind: GoalKind, text: str, mapping: GoalMapping) -> None:
    """Replace the goal's requirements, keeping the user's own gap edits.

    A skill the user excluded stays excluded if the new mapping asks for it again, and a skill the
    user added stays in the goal, after the mapped ones.
    """
    previous = {r.skill_id: r for r in user.goal.requirements} if user.goal else {}
    if user.goal is None:
        user.goal = Goal(kind=kind, text=text, source=mapping.source)
    goal = user.goal
    goal.kind = kind
    goal.text = text
    goal.source = mapping.source
    goal.source_reason = mapping.reason
    goal.template_id = mapping.template_id

    rows: dict[int, GoalRequirement] = {}
    for requirement in mapping.requirements:
        row = previous.get(requirement.skill_id) or GoalRequirement(
            skill_id=requirement.skill_id, excluded=False
        )
        row.required_level = requirement.required_level
        row.origin = requirement.origin
        row.rationale = requirement.rationale
        rows[requirement.skill_id] = row
    for skill_id, row in previous.items():
        if skill_id not in rows and row.origin is RequirementOrigin.USER and not row.excluded:
            rows[skill_id] = row
    for rank, row in enumerate(rows.values()):
        row.rank = rank
    goal.requirements = list(rows.values())


def sync_path(
    session: Session, user: User, graph: SkillGraph, categories: frozenset[int]
) -> PathDiff:
    """Re-plan the path for the current gap and merge it into the stored steps."""
    profile = profile_levels(user)
    planned = plan_path(current_gap(user), profile, graph, categories)
    result = reconcile_steps(current_steps(user), planned)

    by_skill = {step.skill_id: step for step in user.steps}
    keep = {*result.done, *(step.skill_id for step in result.pending)}
    for dropped in [s for s in user.steps if s.skill_id not in keep]:
        user.steps.remove(dropped)

    for position, skill_id in enumerate(result.done):
        by_skill[skill_id].position = position
    for position, planned_step in enumerate(result.pending, start=len(result.done)):
        step = by_skill.get(planned_step.skill_id)
        if step is None:
            step = PathStep(skill_id=planned_step.skill_id)
            user.steps.append(step)
        step.position = position
        step.target_level = planned_step.target_level
        step.prerequisite_for = planned_step.prerequisite_for
        step.status = StepStatus.PENDING
        step.completed_at = None
        step.completed_via = None
    session.flush()
    return result.diff


def complete_step(
    session: Session,
    user: User,
    skill_id: int,
    graph: SkillGraph,
    categories: frozenset[int],
    via: CompletedVia = CompletedVia.MANUAL,
) -> tuple[PathStep, PathDiff]:
    """Mark a step done and raise the profile to the step's level. Completing twice is a no-op."""
    step = next((s for s in user.steps if s.skill_id == skill_id), None)
    if step is None:
        raise StepNotFoundError(skill_id)
    if step.status is StepStatus.DONE:
        return step, PathDiff()

    step.status, step.completed_at, step.completed_via = StepStatus.DONE, utcnow(), via
    skill = next((s for s in user.skills if s.skill_id == skill_id), None)
    if skill is None:
        user.skills.append(UserSkill(skill_id=skill_id, level=step.target_level, years=0.0))
    else:
        skill.level = max(skill.level, step.target_level)
    return step, sync_path(session, user, graph, categories)
