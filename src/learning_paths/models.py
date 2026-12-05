"""Database tables. Skill ids refer to the in-memory skill graph, not to a table."""

from __future__ import annotations

import enum
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    # Store enums by value ("role", not "ROLE") as plain strings, and keep timezones.
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads this as a class attribute
        enum.Enum: Enum(
            enum.Enum, native_enum=False, values_callable=lambda e: [m.value for m in e]
        ),
        datetime: DateTime(timezone=True),
    }


class GoalKind(enum.StrEnum):
    ROLE = "role"
    PROJECT = "project"
    STACK = "stack"


class Source(enum.StrEnum):
    """Who produced an answer: the LLM, a built-in template, or the fallback after LLM failure."""

    LLM = "llm"
    TEMPLATE = "template"
    FALLBACK = "fallback"


class RequirementOrigin(enum.StrEnum):
    TEMPLATE = "template"
    LLM = "llm"
    GOAL_TEXT = "goal_text"  # the fallback found the skill named in the goal
    USER = "user"  # added by the user through gap editing


class StepStatus(enum.StrEnum):
    PENDING = "pending"
    DONE = "done"


class CompletedVia(enum.StrEnum):
    MANUAL = "manual"
    CHECK = "check"
    FALLBACK = "fallback"


class CheckVerdict(enum.StrEnum):
    PASS = "pass"
    NOT_YET = "not_yet"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    skills: Mapped[list[UserSkill]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    goal: Mapped[Goal | None] = relationship(back_populates="user", cascade="all, delete-orphan")
    steps: Mapped[list[PathStep]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="PathStep.position"
    )


class UserSkill(Base):
    __tablename__ = "user_skills"
    __table_args__ = (
        CheckConstraint("level BETWEEN 1 AND 5", name="user_skill_level_range"),
        CheckConstraint("years >= 0", name="user_skill_years_non_negative"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[int]
    years: Mapped[float] = mapped_column(default=0.0)

    user: Mapped[User] = relationship(back_populates="skills")


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    kind: Mapped[GoalKind]
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[Source]
    source_reason: Mapped[str | None] = mapped_column(String(200))
    template_id: Mapped[str | None] = mapped_column(String(50))
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="goal")
    requirements: Mapped[list[GoalRequirement]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalRequirement.rank"
    )


class GoalRequirement(Base):
    __tablename__ = "goal_requirements"
    __table_args__ = (
        CheckConstraint("required_level BETWEEN 1 AND 5", name="requirement_level_range"),
    )

    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[int] = mapped_column(primary_key=True)
    rank: Mapped[int] = mapped_column(default=0)  # 0 is the most important
    required_level: Mapped[int]
    origin: Mapped[RequirementOrigin]
    excluded: Mapped[bool] = mapped_column(default=False)
    rationale: Mapped[str | None] = mapped_column(String(300))  # why the goal needs it

    goal: Mapped[Goal] = relationship(back_populates="requirements")


class PathStep(Base):
    __tablename__ = "path_steps"
    __table_args__ = (
        UniqueConstraint("user_id", "skill_id", name="one_step_per_skill"),
        CheckConstraint("target_level BETWEEN 1 AND 5", name="step_target_level_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    skill_id: Mapped[int]
    position: Mapped[int]
    target_level: Mapped[int]
    prerequisite_for: Mapped[int | None]  # set when the step is a missing parent of a gap skill
    status: Mapped[StepStatus] = mapped_column(default=StepStatus.PENDING)
    completed_at: Mapped[datetime | None]
    completed_via: Mapped[CompletedVia | None]

    user: Mapped[User] = relationship(back_populates="steps")
    checks: Mapped[list[StepCheck]] = relationship(
        back_populates="step", cascade="all, delete-orphan", order_by="StepCheck.created_at"
    )


class StepCheck(Base):
    """One question asked about a step and, once answered, its grade.

    `source` says who wrote the question and `grade_source` who graded the latest answer; they
    differ when one LLM call worked and the other fell back.
    """

    __tablename__ = "step_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    step_id: Mapped[int] = mapped_column(ForeignKey("path_steps.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    source: Mapped[Source]
    source_reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    answer: Mapped[str | None] = mapped_column(Text)
    verdict: Mapped[CheckVerdict | None]  # None until graded, and when grading fell back
    feedback: Mapped[str | None] = mapped_column(String(600))
    grade_source: Mapped[Source | None]
    grade_reason: Mapped[str | None] = mapped_column(String(200))
    answered_at: Mapped[datetime | None]

    step: Mapped[PathStep] = relationship(back_populates="checks")
