"""Ordering a gap into a learning path: parents first, missing parents added as prerequisites."""

import heapq
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from graphlib import TopologicalSorter

from learning_paths.gap import GapItem
from learning_paths.graph import SkillGraph

type SortKey = tuple[float, str, int]

PREREQUISITE_LEVEL = 2
"""Target level for a parent added only because a gap skill builds on it."""


@dataclass(frozen=True, slots=True)
class PlannedStep:
    skill_id: int
    target_level: int
    prerequisite_for: int | None = None  # the gap skill this parent was added for


def plan_path(
    gap: Sequence[GapItem],
    profile: Mapping[int, int],
    graph: SkillGraph,
    categories: frozenset[int],
) -> list[PlannedStep]:
    """Order the gap so every parent comes before its children.

    A parent the profile lacks entirely becomes a prerequisite step, unless it is a category.
    Among skills whose parents are done, the most important goes first: a skill's importance is
    its position in the gap, and a parent inherits the importance of its most important child.
    """
    targets = {item.skill_id: item.required_level for item in gap}
    served_by: dict[int, list[int]] = {}  # prerequisite -> gap skills that need it
    for item in gap:
        for ancestor in graph.ancestors(item.skill_id):
            if ancestor not in targets and ancestor not in categories and ancestor not in profile:
                served_by.setdefault(ancestor, []).append(item.skill_id)

    nodes = targets.keys() | served_by.keys()
    parent_of = {
        node: next((a for a in graph.ancestors(node) if a in nodes), None) for node in nodes
    }

    importance = dict.fromkeys(nodes, math.inf)
    for index, item in enumerate(gap):
        for node in (item.skill_id, *graph.ancestors(item.skill_id)):
            if node in nodes:
                importance[node] = min(importance[node], index)

    order = _topological(parent_of, key=lambda n: (importance[n], graph[n].name, n))
    position = {node: i for i, node in enumerate(order)}
    return [
        PlannedStep(node, targets[node])
        if node in targets
        else PlannedStep(node, PREREQUISITE_LEVEL, min(served_by[node], key=position.__getitem__))
        for node in order
    ]


def _topological(parent_of: Mapping[int, int | None], key: Callable[[int], SortKey]) -> list[int]:
    """Kahn's algorithm with a priority queue, so ties resolve the same way every time."""
    sorter = TopologicalSorter({node: [] if p is None else [p] for node, p in parent_of.items()})
    sorter.prepare()
    ready = [(key(node), node) for node in sorter.get_ready()]
    heapq.heapify(ready)
    order: list[int] = []
    while ready:
        _, node = heapq.heappop(ready)
        order.append(node)
        sorter.done(node)
        for unlocked in sorter.get_ready():
            heapq.heappush(ready, (key(unlocked), unlocked))
    return order
