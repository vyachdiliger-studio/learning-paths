from learning_paths.categories import check_categories, load_category_ids
from learning_paths.graph import SkillGraph


def test_categories_match_the_graph(graph: SkillGraph) -> None:
    check_categories(graph)


def test_loads_the_agreed_category_nodes() -> None:
    assert load_category_ids() == {177, 60, 505, 386, 78, 388, 743, 315, 1336}
