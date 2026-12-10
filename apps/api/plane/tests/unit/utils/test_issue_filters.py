# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.utils.issue_filters import filter_updated_at


@pytest.mark.unit
class TestFilterUpdatedAt:
    """Regression test for the "Updated At" filter bug — the filter was
    applying to the `created_at` column instead of `updated_at`, so work
    items updated today but created earlier never showed up under
    `Updated At -> is -> today`. See issue #9316."""

    def test_get_method_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET")
        # The filter must key on updated_at, not created_at. A bare date goes through
        # date_filter's single-value branch, which appends a lookup suffix
        # (updated_at__date__contains), so match on the prefix rather than the exact key.
        assert any(key.startswith("updated_at__date") for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_get_method_with_csv_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-25,2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET")
        assert all("updated_at" in key for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_post_method_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": ["2026-06-26"]}
        filter_updated_at(params, issue_filter, method="POST")
        assert all("updated_at" in key for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_get_method_with_prefix_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET", prefix="cycle_issue__")
        keys = list(issue_filter)
        assert any("cycle_issue__updated_at" in k for k in keys)
        assert not any("created_at" in k for k in keys)

    def test_empty_get_filter_is_noop(self):
        issue_filter = {}
        params = {"updated_at": ""}
        filter_updated_at(params, issue_filter, method="GET")
        assert issue_filter == {}


@pytest.mark.unit
def test_unresolved_blocker_filter_uses_one_query(workspace, create_user, rf, django_assert_num_queries):
    from plane.db.models import Issue, IssueRelation, Project, ProjectMember
    from plane.utils.filters.filterset import IssueFilterSet

    project = Project.objects.create(workspace=workspace, name="App", identifier="APP")
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    request = rf.get("/")
    request.user = create_user
    item = Issue.objects.create(project=project, name="Waiting")
    for name in ["First dependency", "Second dependency"]:
        dependency = Issue.objects.create(project=project, name=name)
        IssueRelation.objects.create(project=project, issue=item, related_issue=dependency, relation_type="blocked_by")

    with django_assert_num_queries(1):
        filtered = IssueFilterSet(
            {"has_unresolved_blockers__exact": "true"}, queryset=Issue.objects.filter(project=project), request=request
        )
        assert list(filtered.qs.values_list("pk", flat=True)) == [item.pk]
