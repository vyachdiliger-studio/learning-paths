"""The LLM step check: answer a practical question to complete a step."""

from fastapi import APIRouter, HTTPException, status

from learning_paths.api.deps import (
    CategoriesDep,
    GraphDep,
    LLMDep,
    SessionDep,
    SkillIdDep,
    UserDep,
)
from learning_paths.api.views import diff_out, next_out, skill_ref, step_out
from learning_paths.models import (
    CheckVerdict,
    CompletedVia,
    PathStep,
    StepCheck,
    StepStatus,
    User,
    utcnow,
)
from learning_paths.schemas import AnswerIn, CheckOut, CheckResultOut
from learning_paths.step_check import ask_question, grade_answer
from learning_paths.store import complete_step

router = APIRouter(prefix="/users/{user_id}/path/steps/{skill_id}/check", tags=["path"])


@router.post("", status_code=status.HTTP_201_CREATED)
def start_check(
    user: UserDep, skill_id: SkillIdDep, session: SessionDep, graph: GraphDep, llm: LLMDep
) -> CheckOut:
    """Ask a short practical question about the step's skill at its target level.

    If the LLM can't write one, a generic question is used and the response says why.
    """
    step = _pending_step(user, skill_id)
    skill = graph[skill_id]
    parent = graph[skill.parent_id].name if skill.parent_id else None
    question = ask_question(skill.name, parent, step.target_level, llm)

    check = StepCheck(question=question.text, source=question.source, source_reason=question.reason)
    step.checks.append(check)
    session.flush()
    return CheckOut(
        check_id=check.id,
        skill=skill_ref(graph, skill_id),
        target_level=step.target_level,
        question=check.question,
        source=check.source,
        reason=check.source_reason,
    )


@router.post("/{check_id}/answer")
def answer_check(
    user: UserDep,
    skill_id: SkillIdDep,
    check_id: int,
    body: AnswerIn,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
    llm: LLMDep,
) -> CheckResultOut:
    """Grade the answer. A pass completes the step; not_yet leaves it open to answer again.

    If the LLM can't grade, no verdict is guessed: the step stays open to complete by hand.
    """
    step = _pending_step(user, skill_id)
    check = next((c for c in step.checks if c.id == check_id), None)
    if check is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no check {check_id} for this step")

    grade = grade_answer(graph[skill_id].name, step.target_level, check.question, body.answer, llm)
    check.answer, check.answered_at = body.answer, utcnow()
    check.verdict, check.feedback = grade.verdict, grade.feedback
    check.grade_source, check.grade_reason = grade.source, grade.reason
    result = CheckResultOut(
        check_id=check.id,
        verdict=grade.verdict,
        feedback=grade.feedback,
        source=grade.source,
        reason=grade.reason,
        message=_message(grade.verdict, user.id, skill_id),
    )

    if grade.verdict is CheckVerdict.PASS:
        done, diff = complete_step(
            session, user, skill_id, graph, categories, via=CompletedVia.CHECK
        )
        result.completed = step_out(done, graph)
        result.next = next_out(user, graph)
        result.path_diff = diff_out(diff, graph)
    session.flush()
    return result


def _pending_step(user: User, skill_id: int) -> PathStep:
    step = next((s for s in user.steps if s.skill_id == skill_id), None)
    if step is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"skill {skill_id} is not on the path")
    if step.status is StepStatus.DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "this step is already completed")
    return step


def _message(verdict: CheckVerdict | None, user_id: int, skill_id: int) -> str:
    match verdict:
        case CheckVerdict.PASS:
            return "Passed: the step is complete."
        case CheckVerdict.NOT_YET:
            return "Not yet: the step stays open. Answer again, or ask for a new question."
        case None:
            return (
                "The answer could not be graded right now, so no verdict was given. "
                f"Complete the step manually: POST /users/{user_id}/path/steps/{skill_id}/complete"
            )
