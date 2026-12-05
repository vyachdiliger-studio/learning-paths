from pathlib import Path

import pytest

from learning_paths.graph import Skill, SkillGraph, SkillGraphError, load_graph

SKILLS_JSON = Path(__file__).parents[1] / "skills.json"


def skill(skill_id: int, parent_id: int | None = None) -> Skill:
    return Skill(id=skill_id, name=f"skill {skill_id}", parent_id=parent_id)


def test_loads_the_real_skill_graph() -> None:
    graph = load_graph(SKILLS_JSON)

    assert len(graph) == 100
    assert graph[430].name == "FastAPI"
    assert graph.ancestors(1491) == [103, 177]  # Azure DevOps -> Azure -> DevOps
    assert 430 in graph.children[75]  # FastAPI is a child of Python


def test_root_has_no_ancestors() -> None:
    graph = SkillGraph.from_skills([skill(1), skill(2, parent_id=1)])

    assert graph.ancestors(1) == []
    assert graph.ancestors(2) == [1]
    assert 3 not in graph


@pytest.mark.parametrize(
    ("skills", "message"),
    [
        ([skill(1), skill(1)], "duplicate"),
        ([skill(1, parent_id=99)], "unknown parent"),
        ([skill(1, parent_id=2), skill(2, parent_id=1)], "cycle"),
    ],
)
def test_rejects_a_graph_that_is_not_a_forest(skills: list[Skill], message: str) -> None:
    with pytest.raises(SkillGraphError, match=message):
        SkillGraph.from_skills(skills)
