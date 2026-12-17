# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Analytics apply the restricted-guest rule.

A guest of a project without ``guest_view_all_features`` may only see the work items they created.
Analytics used to count every work item of every project the caller belonged to, so such a guest
could recover hidden titles one character at a time (``default-analytics/?name=acqui`` → 1) and read
per-state and per-assignee counts. The CSV export had the same gap.
"""

from unittest.mock import patch
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.bgtasks.analytic_plot_export import analytic_export_task
from plane.db.models import AnalyticView, Issue, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Deals", identifier="DEAL", workspace=workspace, guest_view_all_features=False
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", group="unstarted", project=project, workspace=workspace)
    issue = Issue.objects.create(name="Acquisition plan", project=project, workspace=workspace, state=state)
    # save() sets created_by from the request user, and there is none here
    Issue.objects.filter(id=issue.id).update(created_by=create_user)
    return project


@pytest.fixture
def guest(project):
    """A workspace member who is only a guest of ``project``, with one work item of their own."""
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"guest-{unique}@plane.so", username=f"guest_{unique}")
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, workspace=project.workspace, role=5)
    issue = Issue.objects.create(
        name="Guest note", project=project, workspace=project.workspace, state=State.objects.get(project=project)
    )
    Issue.objects.filter(id=issue.id).update(created_by=user)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def counts(user, slug, project):
    """Work items counted for ``user`` by each analytics endpoint."""
    client = client_for(user)
    base = f"/api/workspaces/{slug}"
    view = AnalyticView.objects.create(
        name=uuid4().hex,
        workspace=project.workspace,
        query={},
        query_dict={"x_axis": "priority", "y_axis": "issue_count"},
    )
    with patch("plane.bgtasks.analytic_plot_export.send_export_email") as send:
        analytic_export_task(
            email=user.email, data={"x_axis": "state_id", "y_axis": "issue_count"}, slug=slug, user_id=str(user.id)
        )
    stats = client.get(f"{base}/project-stats/?fields=total_issues").data
    return {
        "default": client.get(f"{base}/default-analytics/").data["total_issues"],
        "default_name": client.get(f"{base}/default-analytics/?name=acqui").data["total_issues"],
        "analytics": client.get(f"{base}/analytics/?x_axis=state_id&y_axis=issue_count").data["total"],
        "saved": client.get(f"{base}/saved-analytic-view/{view.id}/").data["total"],
        "export": sum(row[1] for row in send.call_args.args[3][1:]),
        "project_stats": next(p["total_issues"] for p in stats if p["id"] == project.id),
        "advance": client.get(f"{base}/advance-analytics/").data["total_work_items"]["count"],
    }


@pytest.mark.contract
@pytest.mark.django_db
class TestAnalyticsRestrictedGuest:
    def test_restricted_guest_counts_only_their_own_work_items(self, workspace, project, guest):
        assert counts(guest, workspace.slug, project) == {
            "default": 1,
            "default_name": 0,
            "analytics": 1,
            "saved": 1,
            "export": 1,
            "project_stats": 1,
            # Advance analytics also count cycles, modules, pages and views, so the project is left out
            "advance": 0,
        }

    def test_unrestricted_guest_and_admin_count_everything(self, workspace, project, guest, create_user):
        Project.objects.filter(id=project.id).update(guest_view_all_features=True)
        expected = {
            "default": 2,
            "default_name": 1,
            "analytics": 2,
            "saved": 2,
            "export": 2,
            "project_stats": 2,
            "advance": 2,
        }
        assert counts(guest, workspace.slug, project) == expected
        assert counts(create_user, workspace.slug, project) == expected

    def test_none_filter_is_combined_with_the_rule(self, workspace, project, guest, create_user):
        url = f"/api/workspaces/{workspace.slug}/default-analytics/?assignees=None"
        assert client_for(guest).get(url).data["total_issues"] == 1
        assert client_for(create_user).get(url).data["total_issues"] == 2
