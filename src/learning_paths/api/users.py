"""The skill profile: users and their skills."""

from fastapi import APIRouter, HTTPException, status

from learning_paths.api.deps import CategoriesDep, GraphDep, SessionDep, SkillIdDep, UserDep
from learning_paths.api.views import diff_out, user_out
from learning_paths.models import User, UserSkill
from learning_paths.schemas import SkillChangeOut, SkillLevelIn, UserCreate, UserOut
from learning_paths.store import sync_path

router = APIRouter(prefix="/users", tags=["profile"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, session: SessionDep, graph: GraphDep) -> UserOut:
    user = User(name=body.name)
    session.add(user)
    session.flush()
    return user_out(user, graph)


@router.get("/{user_id}")
def get_user(user: UserDep, graph: GraphDep) -> UserOut:
    return user_out(user, graph)


@router.put("/{user_id}/skills/{skill_id}")
def set_skill(
    user: UserDep,
    skill_id: SkillIdDep,
    body: SkillLevelIn,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
) -> SkillChangeOut:
    """Add a skill to the profile or change its level; the path is recomputed."""
    skill = next((s for s in user.skills if s.skill_id == skill_id), None)
    if skill is None:
        user.skills.append(UserSkill(skill_id=skill_id, level=body.level, years=body.years))
    else:
        skill.level, skill.years = body.level, body.years
    diff = sync_path(session, user, graph, categories)
    return SkillChangeOut(user=user_out(user, graph), path_diff=diff_out(diff, graph))


@router.delete("/{user_id}/skills/{skill_id}")
def remove_skill(
    user: UserDep,
    skill_id: SkillIdDep,
    session: SessionDep,
    graph: GraphDep,
    categories: CategoriesDep,
) -> SkillChangeOut:
    """Remove a skill from the profile; the path is recomputed."""
    skill = next((s for s in user.skills if s.skill_id == skill_id), None)
    if skill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"skill {skill_id} is not in the profile")
    user.skills.remove(skill)
    diff = sync_path(session, user, graph, categories)
    return SkillChangeOut(user=user_out(user, graph), path_diff=diff_out(diff, graph))
