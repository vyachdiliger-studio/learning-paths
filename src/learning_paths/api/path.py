"""The learning path and progress along it."""

from fastapi import APIRouter, HTTPException, status

from learning_paths.api.deps import CategoriesDep, GraphDep, SessionDep, SkillIdDep, UserDep
from learning_paths.api.views import diff_out, next_out, path_out, step_out
from learning_paths.schemas import CompletionOut, PathOut, StepOut
from learning_paths.store import StepNotFoundError, complete_step

router = APIRouter(prefix="/users/{user_id}/path", tags=["path"])


@router.get("")
def get_path(user: UserDep, graph: GraphDep) -> PathOut:
    """The ordered steps, parents before children, completed steps first."""
    return path_out(user, graph)


@router.get("/next")
def get_next(user: UserDep, graph: GraphDep) -> StepOut | None:
    """The first step not done yet, or null when the path is finished."""
    return next_out(user, graph)


@router.post("/steps/{skill_id}/complete")
def complete(
    user: UserDep,
    skill_id: SkillIdDep,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
) -> CompletionOut:
    """Mark a step done; the profile level rises to the step's target. Repeating it is harmless."""
    try:
        step, diff = complete_step(session, user, skill_id, graph, categories)
    except StepNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"skill {skill_id} is not on the path"
        ) from exc
    return CompletionOut(
        completed=step_out(step, graph), next=next_out(user, graph), path_diff=diff_out(diff, graph)
    )
