"""FastAPI dependencies: what the app loaded at startup, the session, and the current user."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from learning_paths.db import get_session
from learning_paths.graph import SkillGraph
from learning_paths.llm.client import LLMClient
from learning_paths.models import User
from learning_paths.templates import GoalTemplate


def get_graph(request: Request) -> SkillGraph:
    graph: SkillGraph = request.app.state.graph
    return graph


def get_categories(request: Request) -> frozenset[int]:
    categories: frozenset[int] = request.app.state.categories
    return categories


def get_templates(request: Request) -> tuple[GoalTemplate, ...]:
    templates: tuple[GoalTemplate, ...] = request.app.state.templates
    return templates


def get_llm(request: Request) -> LLMClient | None:
    llm: LLMClient | None = request.app.state.llm
    return llm


SessionDep = Annotated[Session, Depends(get_session)]
GraphDep = Annotated[SkillGraph, Depends(get_graph)]
CategoriesDep = Annotated[frozenset[int], Depends(get_categories)]
TemplatesDep = Annotated[tuple[GoalTemplate, ...], Depends(get_templates)]
LLMDep = Annotated[LLMClient | None, Depends(get_llm)]


def get_user(user_id: int, session: SessionDep) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no user {user_id}")
    return user


def known_skill(skill_id: int, graph: GraphDep) -> int:
    if skill_id not in graph:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no skill {skill_id} in the skill graph")
    return skill_id


UserDep = Annotated[User, Depends(get_user)]
SkillIdDep = Annotated[int, Depends(known_skill)]
