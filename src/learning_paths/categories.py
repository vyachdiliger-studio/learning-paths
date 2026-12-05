"""Graph nodes that group skills but are not learnable on their own, such as DevOps."""

from functools import cache
from importlib.resources import files

from pydantic import BaseModel, TypeAdapter

from learning_paths.graph import SkillGraph


class CategoryRef(BaseModel):
    id: int
    name: str  # kept next to the id so a wrong id is caught against the graph


_category_list = TypeAdapter(list[CategoryRef])


@cache
def _load_refs() -> tuple[CategoryRef, ...]:
    raw = files("learning_paths").joinpath("data", "category_skills.json").read_bytes()
    return tuple(_category_list.validate_json(raw))


def load_category_ids() -> frozenset[int]:
    return frozenset(ref.id for ref in _load_refs())


def check_categories(graph: SkillGraph) -> None:
    """Fail at startup if an id is missing from the graph or names a different skill."""
    wrong = [ref for ref in _load_refs() if ref.id not in graph or graph[ref.id].name != ref.name]
    if wrong:
        raise ValueError(f"category_skills.json does not match the graph: {wrong}")
