import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from learning_paths.models import (
    CheckVerdict,
    Goal,
    GoalKind,
    GoalRequirement,
    PathStep,
    RequirementOrigin,
    Source,
    StepCheck,
    StepStatus,
    User,
    UserSkill,
)


def make_user(session: Session) -> User:
    user = User(name="Ada", skills=[UserSkill(skill_id=75, level=3, years=2)])
    user.goal = Goal(
        kind=GoalKind.ROLE,
        text="Python backend developer",
        source=Source.TEMPLATE,
        requirements=[
            GoalRequirement(skill_id=430, required_level=3, origin=RequirementOrigin.TEMPLATE)
        ],
    )
    user.steps = [PathStep(skill_id=430, position=0, target_level=3)]
    session.add(user)
    session.flush()
    return user


def test_stores_a_full_profile(session: Session) -> None:
    user = make_user(session)
    session.expire_all()

    loaded = session.get_one(User, user.id)

    assert [(s.skill_id, s.level) for s in loaded.skills] == [(75, 3)]
    assert loaded.goal is not None
    assert loaded.goal.requirements[0].excluded is False
    assert loaded.steps[0].status is StepStatus.PENDING


def test_enums_are_stored_by_value(session: Session) -> None:
    make_user(session)

    stored = session.execute(text("SELECT kind, source FROM goals")).one()

    assert tuple(stored) == ("role", "template")


def test_a_step_keeps_its_checks(session: Session) -> None:
    step = make_user(session).steps[0]
    step.checks.append(
        StepCheck(
            question="What does Depends do?",
            answer="Injects dependencies",
            verdict=CheckVerdict.PASS,
            source=Source.LLM,
        )
    )
    session.flush()

    assert session.scalars(select(StepCheck.verdict)).one() is CheckVerdict.PASS


def test_rejects_a_level_outside_1_to_5(session: Session) -> None:
    user = make_user(session)
    session.add(UserSkill(user_id=user.id, skill_id=7, level=6))

    with pytest.raises(IntegrityError, match="user_skill_level_range"):
        session.flush()


def test_allows_one_step_per_skill(session: Session) -> None:
    user = make_user(session)
    session.add(PathStep(user_id=user.id, skill_id=430, position=1, target_level=4))

    with pytest.raises(IntegrityError, match="UNIQUE"):
        session.flush()


def test_deleting_a_user_removes_everything_they_own(session: Session) -> None:
    user = make_user(session)

    session.delete(user)
    session.flush()

    for table in (UserSkill, Goal, GoalRequirement, PathStep):
        assert session.scalars(select(table)).first() is None
