# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone

from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    Project,
)
from plane.utils.issue_filters import filter_intake_status, filter_updated_at, issue_filters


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
class TestFilterIntakeStatus:
    """Regression test for the "intake_status" filter on non-GET requests — the
    POST/PATCH branch read the legacy `inbox_status` key instead of
    `intake_status`, so saved views and analytics persisted
    `issue_intake__status__in = None` and dropped the selected statuses."""

    def test_get_method_with_csv_filters_by_status(self):
        issue_filter = {}
        params = {"intake_status": "-2,0"}
        filter_intake_status(params, issue_filter, method="GET")
        assert issue_filter == {"issue_intake__status__in": ["-2", "0"]}

    def test_post_method_reads_intake_status_key(self):
        issue_filter = {}
        params = {"intake_status": [-2, 0]}
        filter_intake_status(params, issue_filter, method="POST")
        assert issue_filter == {"issue_intake__status__in": [-2, 0]}

    def test_post_method_with_prefix_reads_intake_status_key(self):
        issue_filter = {}
        params = {"intake_status": [1]}
        filter_intake_status(params, issue_filter, method="POST", prefix="issue__")
        assert issue_filter == {"issue__issue_intake__status__in": [1]}

    def test_post_method_with_null_is_noop(self):
        issue_filter = {}
        params = {"intake_status": "null"}
        filter_intake_status(params, issue_filter, method="POST")
        assert issue_filter == {}

    @pytest.mark.parametrize("method", ["POST", "PATCH"])
    def test_issue_filters_persists_intake_status(self, method):
        assert issue_filters({"intake_status": [1, 2]}, method) == {"issue_intake__status__in": [1, 2]}


@pytest.mark.unit
@pytest.mark.django_db
class TestNoneFilterWithRemovedLinks:
    """Regression test for the "None" value of the labels, assignees, cycle and module
    filters, which the web app sends to load more of a "None" group. Removing a link soft
    deletes its row, and a work item left with only such rows was not matched."""

    @pytest.fixture
    def project(self, workspace):
        return Project.objects.create(name="Filter Project", identifier="FP", workspace=workspace)

    @pytest.fixture
    def links(self, project, create_user):
        """Filter param -> (link model, the fields that link a work item to something)."""
        common = {"project": project, "workspace": project.workspace}
        return {
            "labels": (IssueLabel, {"label": Label.objects.create(name="Bug", **common)}),
            "assignees": (IssueAssignee, {"assignee": create_user}),
            "cycle": (CycleIssue, {"cycle": Cycle.objects.create(name="Cycle", owned_by=create_user, **common)}),
            "module": (ModuleIssue, {"module": Module.objects.create(name="Module", **common)}),
        }

    def _create_issue(self, project, name, *links, deleted_at=None):
        common = {"project": project, "workspace": project.workspace}
        issue = Issue.objects.create(name=name, **common)
        for link_model, fields in links:
            link_model.objects.create(issue=issue, deleted_at=deleted_at, **fields, **common)
        return issue

    def _names(self, params):
        return set(Issue.issue_objects.filter(**issue_filters(params, "GET")).values_list("name", flat=True))

    @pytest.mark.parametrize("param", ["labels", "assignees", "cycle", "module"])
    def test_none_matches_issues_without_a_live_link(self, project, links, param):
        link_model, fields = links[param]
        self._create_issue(project, "never linked")
        self._create_issue(project, "link removed", links[param], deleted_at=timezone.now())
        self._create_issue(project, "linked", links[param])
        relinked = self._create_issue(project, "linked again", links[param], deleted_at=timezone.now())
        link_model.objects.create(issue=relinked, project=project, workspace=project.workspace, **fields)

        assert self._names({param: "None"}) == {"never linked", "link removed"}

    def test_none_for_two_filters_matches_issues_without_either(self, project, links):
        self._create_issue(project, "neither")
        self._create_issue(project, "both removed", links["labels"], links["assignees"], deleted_at=timezone.now())
        self._create_issue(project, "label only", links["labels"])
        self._create_issue(project, "assignee only", links["assignees"])

        assert self._names({"labels": "None", "assignees": "None"}) == {"neither", "both removed"}

    def test_none_keeps_the_prefix(self):
        assert list(issue_filters({"assignees": "None"}, "GET", "issue__")) == ["issue__id__in"]
