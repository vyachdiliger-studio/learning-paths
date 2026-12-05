"""Gap analysis: the skills a goal needs that the profile lacks or holds below the needed level."""

import enum
from collections.abc import Mapping
from dataclasses import dataclass


class GapKind(enum.StrEnum):
    MISSING = "missing"
    BELOW_LEVEL = "below_level"


@dataclass(frozen=True, slots=True)
class GapItem:
    skill_id: int
    required_level: int
    current_level: int  # 0 when the profile lacks the skill

    @property
    def kind(self) -> GapKind:
        return GapKind.MISSING if self.current_level == 0 else GapKind.BELOW_LEVEL


def compute_gap(required: Mapping[int, int], profile: Mapping[int, int]) -> list[GapItem]:
    """Both mappings are skill id -> level. Keeps the order of `required` (most important first)."""
    return [
        GapItem(skill_id, level, profile.get(skill_id, 0))
        for skill_id, level in required.items()
        if profile.get(skill_id, 0) < level
    ]
