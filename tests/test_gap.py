from learning_paths.gap import GapItem, GapKind, compute_gap


def test_lists_missing_and_below_level_skills_in_required_order() -> None:
    required = {430: 3, 75: 4, 233: 2}
    profile = {75: 2, 233: 3}

    gap = compute_gap(required, profile)

    assert gap == [GapItem(430, 3, 0), GapItem(75, 4, 2)]
    assert [item.kind for item in gap] == [GapKind.MISSING, GapKind.BELOW_LEVEL]


def test_a_skill_at_or_above_the_required_level_is_not_a_gap() -> None:
    assert compute_gap({75: 3}, {75: 3}) == []
    assert compute_gap({75: 3}, {75: 5}) == []


def test_no_requirements_means_no_gap() -> None:
    assert compute_gap({}, {75: 3}) == []
