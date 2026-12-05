import pytest
from sqlalchemy.orm import Session

from learning_paths.categories import load_category_ids
from learning_paths.goal_mapping import GoalMapping, Requirement
from learning_paths.graph import SkillGraph
from learning_paths.models import (
    CompletedVia,
    GoalKind,
    GoalRequirement,
    RequirementOrigin,
    Source,
    StepStatus,
    User,
    UserSkill,
)
from learning_paths.progress import PathDiff
from learning_paths.store import (
    StepNotFoundError,
    complete_step,
    ordered_steps,
    profile_levels,
    save_goal,
    sync_path,
)

PYTHON, FASTAPI, DOCKER, REDIS = 75, 430, 13, 19
CATEGORIES = load_category_ids()


def mapping(*levels: tuple[int, int]) -> GoalMapping:
    return GoalMapping(
        tuple(Requirement(skill, level, RequirementOrigin.LLM) for skill, level in levels),
        Source.LLM,
    )


@pytest.fixture
def user(session: Session) -> User:
    user = User(name="Ada", skills=[UserSkill(skill_id=DOCKER, level=1, years=1)])
    session.add(user)
    session.flush()
    return user


def path_of(user: User) -> list[tuple[int, StepStatus]]:
    return [(s.skill_id, s.status) for s in ordered_steps(user)]


def test_goal_and_sync_build_a_parent_first_path(
    session: Session, user: User, graph: SkillGraph
) -> None:
    save_goal(user, GoalKind.ROLE, "backend", mapping((FASTAPI, 3), (DOCKER, 3)))

    diff = sync_path(session, user, graph, CATEGORIES)

    assert path_of(user) == [
        (PYTHON, StepStatus.PENDING),
        (FASTAPI, StepStatus.PENDING),
        (DOCKER, StepStatus.PENDING),
    ]
    assert diff == PathDiff(added=(PYTHON, FASTAPI, DOCKER))


def test_completing_a_step_raises_the_profile_and_keeps_the_step(
    session: Session, user: User, graph: SkillGraph
) -> None:
    save_goal(user, GoalKind.ROLE, "backend", mapping((FASTAPI, 3), (DOCKER, 3)))
    sync_path(session, user, graph, CATEGORIES)

    step, diff = complete_step(session, user, DOCKER, graph, CATEGORIES)

    assert (step.status, step.completed_via) == (StepStatus.DONE, CompletedVia.MANUAL)
    assert profile_levels(user)[DOCKER] == 3
    assert path_of(user)[0] == (DOCKER, StepStatus.DONE)  # completed steps lead the path
    assert diff == PathDiff(kept_done=(DOCKER,))
    assert complete_step(session, user, DOCKER, graph, CATEGORIES) == (step, PathDiff())


def test_completing_a_prerequisite_adds_the_skill_to_the_profile(
    session: Session, user: User, graph: SkillGraph
) -> None:
    save_goal(
        user,
        GoalKind.ROLE,
        "backend",
        mapping(
            (FASTAPI, 3),
        ),
    )
    sync_path(session, user, graph, CATEGORIES)

    complete_step(session, user, PYTHON, graph, CATEGORIES)

    assert profile_levels(user)[PYTHON] == 2


def test_completing_a_skill_not_on_the_path_fails(
    session: Session, user: User, graph: SkillGraph
) -> None:
    with pytest.raises(StepNotFoundError):
        complete_step(session, user, REDIS, graph, CATEGORIES)


def test_a_new_goal_keeps_completed_steps(session: Session, user: User, graph: SkillGraph) -> None:
    save_goal(user, GoalKind.ROLE, "backend", mapping((FASTAPI, 3), (DOCKER, 3)))
    sync_path(session, user, graph, CATEGORIES)
    complete_step(session, user, DOCKER, graph, CATEGORIES)

    save_goal(user, GoalKind.ROLE, "caching", mapping((REDIS, 3)))
    diff = sync_path(session, user, graph, CATEGORIES)

    assert path_of(user) == [(DOCKER, StepStatus.DONE), (REDIS, StepStatus.PENDING)]
    assert diff == PathDiff(added=(REDIS,), removed=(PYTHON, FASTAPI), kept_done=(DOCKER,))


def test_a_new_goal_keeps_the_users_gap_edits(user: User) -> None:
    save_goal(user, GoalKind.ROLE, "backend", mapping((FASTAPI, 3), (DOCKER, 3)))
    assert user.goal is not None
    user.goal.requirements[1].excluded = True  # the user removed Docker
    save_goal(user, GoalKind.ROLE, "backend", mapping((FASTAPI, 3)))
    user.goal.requirements.append(  # the user added Redis
        GoalRequirement(
            skill_id=REDIS, required_level=3, origin=RequirementOrigin.USER, excluded=False
        )
    )

    save_goal(user, GoalKind.ROLE, "backend again", mapping((DOCKER, 2), (FASTAPI, 4)))

    rows = [(r.skill_id, r.rank, r.excluded, r.origin) for r in user.goal.requirements]
    assert rows == [
        (DOCKER, 0, False, RequirementOrigin.LLM),  # Docker's exclusion was dropped with it
        (FASTAPI, 1, False, RequirementOrigin.LLM),
        (REDIS, 2, False, RequirementOrigin.USER),
    ]


def test_an_exclusion_survives_remapping(user: User) -> None:
    save_goal(user, GoalKind.ROLE, "backend", mapping((FASTAPI, 3), (DOCKER, 3)))
    assert user.goal is not None
    user.goal.requirements[1].excluded = True

    save_goal(user, GoalKind.ROLE, "backend", mapping((DOCKER, 3), (FASTAPI, 3)))

    assert {r.skill_id: r.excluded for r in user.goal.requirements} == {
        DOCKER: True,
        FASTAPI: False,
    }
