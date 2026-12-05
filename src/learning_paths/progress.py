"""Progress: merging a freshly planned path into the steps a user already has."""

from collections.abc import Sequence
from dataclasses import dataclass

from learning_paths.path import PlannedStep


@dataclass(frozen=True, slots=True)
class CurrentStep:
    skill_id: int
    done: bool


@dataclass(frozen=True, slots=True)
class PathDiff:
    added: tuple[int, ...] = ()
    removed: tuple[int, ...] = ()
    kept_done: tuple[int, ...] = ()
    reordered: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Reconciled:
    done: tuple[int, ...]  # completed steps, kept at the head of the path in their old order
    pending: tuple[PlannedStep, ...]  # the new plan, in order
    diff: PathDiff


def reconcile_steps(current: Sequence[CurrentStep], planned: Sequence[PlannedStep]) -> Reconciled:
    """`current` is the user's path in order; `planned` is the plan for the current gap.

    Completed steps are kept. A completed skill that shows up in the plan again (the goal now
    asks for a higher level, or the profile level went down) is reopened and counts as added.
    A kept pending step is reordered when its place among the other kept steps changes.
    """
    planned_ids = [step.skill_id for step in planned]
    in_plan = set(planned_ids)
    done = tuple(s.skill_id for s in current if s.done and s.skill_id not in in_plan)
    still_pending = {s.skill_id for s in current if not s.done}

    old_order = [s.skill_id for s in current if not s.done and s.skill_id in in_plan]
    new_order = [skill_id for skill_id in planned_ids if skill_id in still_pending]
    diff = PathDiff(
        added=tuple(skill_id for skill_id in planned_ids if skill_id not in still_pending),
        removed=tuple(s.skill_id for s in current if not s.done and s.skill_id not in in_plan),
        kept_done=done,
        reordered=tuple(old for old, new in zip(old_order, new_order, strict=True) if old != new),
    )
    return Reconciled(done, tuple(planned), diff)


def next_step(current: Sequence[CurrentStep]) -> int | None:
    """The first step not yet done, or None when the path is finished."""
    return next((s.skill_id for s in current if not s.done), None)
