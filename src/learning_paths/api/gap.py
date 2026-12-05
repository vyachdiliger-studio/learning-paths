"""Gap analysis, and editing which skills the goal requires."""

from fastapi import APIRouter, HTTPException, status

from learning_paths.api.deps import CategoriesDep, GraphDep, SessionDep, SkillIdDep, UserDep
from learning_paths.api.views import diff_out, gap_out
from learning_paths.models import Goal, GoalRequirement, RequirementOrigin, User
from learning_paths.schemas import GapChangeOut, GapOut, GapSkillIn
from learning_paths.store import current_gap, sync_path

router = APIRouter(prefix="/users/{user_id}/gap", tags=["gap"])


@router.get("")
def get_gap(user: UserDep, graph: GraphDep) -> GapOut:
    """Skills the goal needs that the profile lacks or holds below the required level."""
    return gap_out(current_gap(user), graph)


@router.post("/skills")
def add_gap_skill(
    user: UserDep,
    body: GapSkillIn,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
) -> GapChangeOut:
    """Add a skill to the goal (or bring back an excluded one); the path is recomputed."""
    goal = _goal_of(user)
    if body.skill_id not in graph:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no skill {body.skill_id} in the graph")
    if body.skill_id in categories:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{graph[body.skill_id].name} is a category, not a learnable skill",
        )

    row = next((r for r in goal.requirements if r.skill_id == body.skill_id), None)
    if row is None:
        goal.requirements.append(
            GoalRequirement(
                skill_id=body.skill_id,
                rank=len(goal.requirements),
                required_level=body.required_level,
                origin=RequirementOrigin.USER,
                excluded=False,
                rationale="added by you",
            )
        )
    else:
        row.excluded, row.required_level = False, body.required_level
    return _changed(session, user, graph, categories)


@router.delete("/skills/{skill_id}")
def remove_gap_skill(
    user: UserDep,
    skill_id: SkillIdDep,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
) -> GapChangeOut:
    """Exclude a skill from the goal; it stays excluded if the goal is mapped again."""
    goal = _goal_of(user)
    row = next((r for r in goal.requirements if r.skill_id == skill_id and not r.excluded), None)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"skill {skill_id} is not in the goal")
    row.excluded = True
    return _changed(session, user, graph, categories)


def _goal_of(user: User) -> Goal:
    if user.goal is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "set a goal first")
    return user.goal


def _changed(
    session: SessionDep, user: User, graph: GraphDep, categories: CategoriesDep
) -> GapChangeOut:
    diff = sync_path(session, user, graph, categories)
    return GapChangeOut(gap=gap_out(current_gap(user), graph), path_diff=diff_out(diff, graph))
