import pytest

from plane.utils.state_rollup import issue_target, module_target


@pytest.mark.unit
@pytest.mark.parametrize(
    "children, current, expected",
    [
        (["completed", "completed"], "started", "completed"),
        (["completed", "started"], "unstarted", "started"),
        (["completed", "cancelled"], "started", "completed"),
        (["cancelled", "cancelled"], "started", None),
        (["completed", "completed"], "completed", None),
        (["completed", "backlog"], "completed", "unstarted"),
        (["unstarted"], "backlog", "unstarted"),
        (["backlog"], "started", None),
        (["triage"], "started", None),
        ([], "started", None),
        (["completed"], "cancelled", None),
    ],
)
def test_issue_target(children, current, expected):
    assert issue_target(children, current) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "child_done, current, expected",
    [
        ([True, True], "planned", "completed"),
        ([True, False], "completed", "in-progress"),
        ([True, False], "planned", None),
        ([], "completed", None),
    ],
)
def test_module_target(child_done, current, expected):
    assert module_target(child_done, current) == expected
