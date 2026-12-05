from learning_paths.path import PlannedStep
from learning_paths.progress import CurrentStep, PathDiff, next_step, reconcile_steps


def planned(*skill_ids: int) -> list[PlannedStep]:
    return [PlannedStep(skill_id, 3) for skill_id in skill_ids]


def test_a_first_plan_adds_every_step() -> None:
    result = reconcile_steps([], planned(1, 2))

    assert result.done == ()
    assert [s.skill_id for s in result.pending] == [1, 2]
    assert result.diff == PathDiff(added=(1, 2))


def test_completed_steps_are_kept_at_the_head_of_the_path() -> None:
    current = [CurrentStep(1, done=True), CurrentStep(2, done=False), CurrentStep(3, done=True)]

    result = reconcile_steps(current, planned(2))

    assert result.done == (1, 3)
    assert result.diff == PathDiff(kept_done=(1, 3))


def test_pending_steps_out_of_the_plan_are_removed_and_new_ones_added() -> None:
    current = [CurrentStep(1, done=False), CurrentStep(2, done=False)]

    result = reconcile_steps(current, planned(2, 4))

    assert result.diff == PathDiff(added=(4,), removed=(1,))


def test_steps_that_change_place_are_reported_as_reordered() -> None:
    current = [CurrentStep(1, False), CurrentStep(2, False), CurrentStep(3, False)]

    result = reconcile_steps(current, planned(3, 2, 1))

    assert result.diff.reordered == (1, 3)  # 2 stays in the middle


def test_a_new_step_in_front_does_not_count_as_reordering() -> None:
    current = [CurrentStep(1, False), CurrentStep(2, False)]

    assert reconcile_steps(current, planned(9, 1, 2)).diff == PathDiff(added=(9,))


def test_a_completed_skill_back_in_the_plan_is_reopened() -> None:
    current = [CurrentStep(1, done=True), CurrentStep(2, done=False)]

    result = reconcile_steps(current, planned(1, 2))

    assert result.done == ()
    assert result.diff == PathDiff(added=(1,))


def test_next_step_is_the_first_not_done() -> None:
    assert next_step([CurrentStep(1, True), CurrentStep(2, False), CurrentStep(3, False)]) == 2
    assert next_step([CurrentStep(1, True)]) is None
    assert next_step([]) is None
