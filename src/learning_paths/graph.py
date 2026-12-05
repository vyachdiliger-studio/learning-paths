"""The skill graph: loaded once from skills.json, read-only afterwards."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Self

from pydantic import BaseModel, ConfigDict, TypeAdapter


class Skill(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    parent_id: int | None


class SkillGraphError(ValueError):
    """The skill list does not form a forest: duplicate ids, unknown parents or a cycle."""


@dataclass(frozen=True, slots=True)
class SkillGraph:
    skills: Mapping[int, Skill]
    children: Mapping[int, tuple[int, ...]]

    @classmethod
    def from_skills(cls, skills: Iterable[Skill]) -> Self:
        by_id: dict[int, Skill] = {}
        for skill in skills:
            if skill.id in by_id:
                raise SkillGraphError(f"duplicate skill id {skill.id}")
            by_id[skill.id] = skill

        children: defaultdict[int, list[int]] = defaultdict(list)
        for skill in by_id.values():
            if skill.parent_id is None:
                continue
            if skill.parent_id not in by_id:
                raise SkillGraphError(f"skill {skill.id} has unknown parent {skill.parent_id}")
            children[skill.parent_id].append(skill.id)

        for start in by_id:
            seen = {start}
            parent_id = by_id[start].parent_id
            while parent_id is not None:
                if parent_id in seen:
                    raise SkillGraphError(f"cycle through skill {start}")
                seen.add(parent_id)
                parent_id = by_id[parent_id].parent_id

        return cls(
            skills=MappingProxyType(by_id),
            children=MappingProxyType({p: tuple(sorted(ids)) for p, ids in children.items()}),
        )

    def __contains__(self, skill_id: object) -> bool:
        return skill_id in self.skills

    def __getitem__(self, skill_id: int) -> Skill:
        return self.skills[skill_id]

    def __len__(self) -> int:
        return len(self.skills)

    def ancestors(self, skill_id: int) -> list[int]:
        """Ids from the direct parent up to the root."""
        chain: list[int] = []
        parent_id = self.skills[skill_id].parent_id
        while parent_id is not None:
            chain.append(parent_id)
            parent_id = self.skills[parent_id].parent_id
        return chain


_skill_list = TypeAdapter(list[Skill])


@cache
def load_graph(path: Path) -> SkillGraph:
    return SkillGraph.from_skills(_skill_list.validate_json(path.read_bytes()))
