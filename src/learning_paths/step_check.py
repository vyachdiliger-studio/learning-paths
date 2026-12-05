"""The step check: the LLM asks a practical question about a step's skill and grades the answer.

Asking falls back to a generic question. Grading never guesses: when the LLM can't grade, there
is no verdict, and the learner completes the step by hand instead.
"""

import logging
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from learning_paths.llm.client import LLMClient, LLMError, ask, load_prompt
from learning_paths.models import CheckVerdict, Source

logger = logging.getLogger(__name__)


class QuestionReply(BaseModel):
    """The shape the LLM must reply with when asking."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=10, max_length=400)


class GradeReply(BaseModel):
    """The shape the LLM must reply with when grading."""

    model_config = ConfigDict(extra="forbid")

    verdict: CheckVerdict
    feedback: str = Field(min_length=5, max_length=600)


@dataclass(frozen=True, slots=True)
class Question:
    text: str
    source: Source
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Grade:
    verdict: CheckVerdict | None  # None when grading fell back
    feedback: str | None
    source: Source
    reason: str | None = None


def ask_question(skill: str, parent: str | None, level: int, llm: LLMClient | None) -> Question:
    if llm is None:
        return _fallback_question(skill, reason="llm_disabled")
    try:
        reply = ask(
            llm,
            system=load_prompt("check_question_system"),
            prompt=load_prompt("check_question").format(
                skill=skill, parent=parent or "-", level=level
            ),
            schema=QuestionReply,
        )
    except LLMError as exc:
        logger.warning("step check question fell back: %s", exc.reason)
        return _fallback_question(skill, reason=exc.reason)
    return Question(reply.question.strip(), Source.LLM)


def grade_answer(
    skill: str, level: int, question: str, answer: str, llm: LLMClient | None
) -> Grade:
    if llm is None:
        return Grade(None, None, Source.FALLBACK, reason="llm_disabled")
    try:
        reply = ask(
            llm,
            system=load_prompt("check_grade_system"),
            prompt=load_prompt("check_grade").format(
                skill=skill, level=level, question=question, answer=answer
            ),
            schema=GradeReply,
        )
    except LLMError as exc:
        logger.warning("step check grading fell back: %s", exc.reason)
        return Grade(None, None, Source.FALLBACK, reason=exc.reason)
    return Grade(reply.verdict, reply.feedback.strip(), Source.LLM)


def _fallback_question(skill: str, *, reason: str) -> Question:
    text = load_prompt("check_fallback_question").strip().format(skill=skill)
    return Question(text, Source.FALLBACK, reason)
