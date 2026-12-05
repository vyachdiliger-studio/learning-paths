"""The goal: a role, a project or a new stack, mapped to required skills."""

from fastapi import APIRouter, HTTPException, status

from learning_paths.api.deps import (
    CategoriesDep,
    GraphDep,
    LLMDep,
    SessionDep,
    TemplatesDep,
    UserDep,
)
from learning_paths.api.views import diff_out, goal_out
from learning_paths.goal_mapping import from_template, map_goal
from learning_paths.schemas import GoalChangeOut, GoalIn, GoalOut
from learning_paths.store import save_goal, sync_path

router = APIRouter(prefix="/users/{user_id}/goal", tags=["goal"])


@router.put("")
def set_goal(
    user: UserDep,
    body: GoalIn,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
    templates: TemplatesDep,
    llm: LLMDep,
) -> GoalChangeOut:
    """Map the goal to skills (LLM first, templates as fallback) and recompute the path.

    An LLM failure never fails the request: the response then says `"source": "fallback"` and why.
    """
    if body.template_id is not None:
        template = next((t for t in templates if t.id == body.template_id), None)
        if template is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"no template {body.template_id!r}"
            )
        mapping = from_template(template)
    else:
        mapping = map_goal(
            body.kind,
            body.text,
            graph=graph,
            categories=categories,
            templates=templates,
            llm=llm,
        )

    save_goal(user, body.kind, body.text, mapping)
    diff = sync_path(session, user, graph, categories)
    assert user.goal is not None
    return GoalChangeOut(goal=goal_out(user.goal, graph), path_diff=diff_out(diff, graph))


@router.get("")
def get_goal(user: UserDep, graph: GraphDep) -> GoalOut:
    if user.goal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "the user has no goal yet")
    return goal_out(user.goal, graph)
