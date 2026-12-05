"""Request and response bodies of the REST API."""

from datetime import datetime

from pydantic import BaseModel, Field

from learning_paths.gap import GapKind
from learning_paths.models import (
    CheckVerdict,
    CompletedVia,
    GoalKind,
    RequirementOrigin,
    Source,
    StepStatus,
)


class SkillRef(BaseModel):
    id: int
    name: str


class CatalogSkill(SkillRef):
    parent_id: int | None
    is_category: bool


class TemplateSkill(BaseModel):
    skill: SkillRef
    level: int


class TemplateOut(BaseModel):
    id: str
    name: str
    skills: list[TemplateSkill]


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class SkillLevelIn(BaseModel):
    level: int = Field(ge=1, le=5)
    years: float = Field(default=0.0, ge=0, le=60)


class UserSkillOut(BaseModel):
    skill: SkillRef
    level: int
    years: float


class RequirementOut(BaseModel):
    skill: SkillRef
    required_level: int
    origin: RequirementOrigin
    excluded: bool
    rationale: str | None


class GoalIn(BaseModel):
    kind: GoalKind
    text: str = Field(min_length=3, max_length=500)
    template_id: str | None = Field(
        default=None, description="Build the goal from this template and skip the LLM."
    )


class GoalOut(BaseModel):
    kind: GoalKind
    text: str
    source: Source
    reason: str | None = Field(description="Why the fallback answered, when source is fallback.")
    template_id: str | None
    requirements: list[RequirementOut]


class UserOut(BaseModel):
    id: int
    name: str
    skills: list[UserSkillOut]
    goal: GoalOut | None


class PathDiffOut(BaseModel):
    added: list[SkillRef]
    removed: list[SkillRef]
    kept_done: list[SkillRef]
    reordered: list[SkillRef]


class GapItemOut(BaseModel):
    skill: SkillRef
    required_level: int
    current_level: int
    kind: GapKind


class GapOut(BaseModel):
    items: list[GapItemOut]


class GapSkillIn(BaseModel):
    skill_id: int
    required_level: int = Field(default=3, ge=1, le=5)


class StepOut(BaseModel):
    position: int
    skill: SkillRef
    target_level: int
    status: StepStatus
    prerequisite_for: SkillRef | None
    completed_via: CompletedVia | None
    completed_at: datetime | None


class PathOut(BaseModel):
    steps: list[StepOut]
    next: StepOut | None
    done: int
    total: int


class SkillChangeOut(BaseModel):
    user: UserOut
    path_diff: PathDiffOut


class GoalChangeOut(BaseModel):
    goal: GoalOut
    path_diff: PathDiffOut


class GapChangeOut(BaseModel):
    gap: GapOut
    path_diff: PathDiffOut


class CompletionOut(BaseModel):
    completed: StepOut
    next: StepOut | None
    path_diff: PathDiffOut


class CheckOut(BaseModel):
    check_id: int
    skill: SkillRef
    target_level: int
    question: str
    source: Source
    reason: str | None = Field(
        description="Why the generic question was used, when source is fallback."
    )


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)


class CheckResultOut(BaseModel):
    check_id: int
    verdict: CheckVerdict | None = Field(description="null when the answer could not be graded.")
    feedback: str | None
    source: Source
    reason: str | None = Field(description="Why grading fell back, when source is fallback.")
    message: str
    completed: StepOut | None = None
    next: StepOut | None = None
    path_diff: PathDiffOut | None = None
