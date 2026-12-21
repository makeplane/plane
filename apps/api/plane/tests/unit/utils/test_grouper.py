import pytest

from plane.utils.grouper import issue_group_values


@pytest.mark.unit
def test_issue_group_values_requires_project_or_user():
    with pytest.raises(ValueError):
        issue_group_values(field="state_id", slug="workspace")
