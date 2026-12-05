from collections.abc import Mapping

from learning_paths.categories import load_category_ids
from learning_paths.gap import compute_gap
from learning_paths.graph import SkillGraph
from learning_paths.path import PREREQUISITE_LEVEL, PlannedStep, plan_path

PYTHON, FASTAPI, DJANGO = 75, 430, 57
API, REST_API = 221, 377
JAVASCRIPT, NODE, NEXT = 7, 33, 113
DEVOPS, AZURE, AZURE_DEVOPS, KUBERNETES = 177, 103, 1491, 88
DOCKER, GIT = 13, 233


def plan(
    graph: SkillGraph, required: Mapping[int, int], profile: Mapping[int, int] | None = None
) -> list[PlannedStep]:
    profile = profile or {}
    return plan_path(compute_gap(required, profile), profile, graph, load_category_ids())


def test_a_parent_shared_by_two_gap_skills_is_one_step_for_the_first_in_path(
    graph: SkillGraph,
) -> None:
    steps = plan(graph, {FASTAPI: 3, DJANGO: 3})

    assert steps == [
        PlannedStep(PYTHON, PREREQUISITE_LEVEL, prerequisite_for=FASTAPI),
        PlannedStep(FASTAPI, 3),
        PlannedStep(DJANGO, 3),
    ]


def test_shared_prerequisite_follows_path_order_not_id_order(graph: SkillGraph) -> None:
    steps = plan(graph, {DJANGO: 3, FASTAPI: 3})

    assert [s.skill_id for s in steps] == [PYTHON, DJANGO, FASTAPI]
    assert steps[0].prerequisite_for == DJANGO


def test_a_parent_already_in_the_gap_comes_first_without_a_second_step(
    graph: SkillGraph,
) -> None:
    steps = plan(graph, {FASTAPI: 3, PYTHON: 4}, profile={PYTHON: 2})

    assert steps == [PlannedStep(PYTHON, 4), PlannedStep(FASTAPI, 3)]


def test_a_parent_moves_up_to_its_most_important_child(graph: SkillGraph) -> None:
    steps = plan(graph, {REST_API: 4, PYTHON: 4, API: 3})

    assert [s.skill_id for s in steps] == [API, REST_API, PYTHON]


def test_a_missing_chain_of_parents_is_added_root_first(graph: SkillGraph) -> None:
    steps = plan(graph, {NEXT: 3})

    assert steps == [
        PlannedStep(JAVASCRIPT, PREREQUISITE_LEVEL, prerequisite_for=NEXT),
        PlannedStep(NODE, PREREQUISITE_LEVEL, prerequisite_for=NEXT),
        PlannedStep(NEXT, 3),
    ]


def test_category_parents_are_never_added(graph: SkillGraph) -> None:
    assert plan(graph, {KUBERNETES: 3}) == [PlannedStep(KUBERNETES, 3)]
    assert [s.skill_id for s in plan(graph, {AZURE_DEVOPS: 3})] == [AZURE, AZURE_DEVOPS]


def test_a_parent_the_profile_has_at_any_level_is_not_added(graph: SkillGraph) -> None:
    assert plan(graph, {FASTAPI: 3}, profile={PYTHON: 1}) == [PlannedStep(FASTAPI, 3)]


def test_independent_skills_keep_their_gap_order(graph: SkillGraph) -> None:
    assert [s.skill_id for s in plan(graph, {GIT: 3, DOCKER: 3})] == [GIT, DOCKER]


def test_every_parent_comes_before_its_child_for_the_whole_graph(graph: SkillGraph) -> None:
    steps = plan(graph, dict.fromkeys(graph.skills, 3))
    position = {s.skill_id: i for i, s in enumerate(steps)}

    assert len(steps) == len(graph)
    for skill_id, i in position.items():
        assert all(position[a] < i for a in graph.ancestors(skill_id))


def test_no_gap_means_an_empty_path(graph: SkillGraph) -> None:
    assert plan(graph, {PYTHON: 3}, profile={PYTHON: 4}) == []
