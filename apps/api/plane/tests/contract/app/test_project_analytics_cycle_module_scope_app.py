# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project analytics read only the cycles and modules of the project in the URL.

The project analytics endpoints take ``cycle_id`` or ``module_id`` from the query string. The work item
chart looked the cycle or module up across the whole workspace, so the ID of one from another project,
including a project the caller is not a member of, returned one entry per day of its date range. The
stats endpoints counted the work items of a cycle or module from any project the caller belongs to. An
ID from another project now resolves to nothing.
"""

from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    Workspace,
    WorkspaceMember,
)

EMPTY_CHART = {"data": [], "schema": {}}


def _project(workspace, user, member=True):
    project = Project.objects.create(
        name=uuid4().hex, identifier=uuid4().hex[:5].upper(), workspace=workspace, created_by=user
    )
    if member:
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=15)
    return project


def _cycle_and_module(project, user):
    """A cycle and a module dated 2026-01-01 to 2026-01-05, each holding one work item of ``project``."""
    workspace = project.workspace
    state = State.objects.create(name="Todo", group="unstarted", project=project, workspace=workspace)
    issue = Issue.objects.create(name="Work item", project=project, workspace=workspace, state=state)
    cycle = Cycle.objects.create(
        name="Cycle",
        project=project,
        workspace=workspace,
        owned_by=user,
        start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        end_date=datetime(2026, 1, 5, tzinfo=timezone.utc),
    )
    module = Module.objects.create(
        name="Module", project=project, workspace=workspace, start_date=date(2026, 1, 1), target_date=date(2026, 1, 5)
    )
    CycleIssue.objects.create(cycle=cycle, issue=issue, project=project, workspace=workspace)
    ModuleIssue.objects.create(module=module, issue=issue, project=project, workspace=workspace)
    return {"cycle_id": cycle.id, "module_id": module.id}


def _chart(client, project, param, value):
    response = client.get(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/advance-analytics-charts/"
        f"?type=work-items&{param}={value}"
    )
    assert response.status_code == status.HTTP_200_OK
    return response.json()


def _stats(client, project, param, value):
    """The total from advance-analytics and the per-assignee rows from advance-analytics-stats."""
    base = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}"
    totals = client.get(f"{base}/advance-analytics/?{param}={value}")
    rows = client.get(f"{base}/advance-analytics-stats/?type=work-items&{param}={value}")
    assert totals.status_code == rows.status_code == status.HTTP_200_OK
    return totals.json()["total_work_items"]["count"], rows.json()


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("param", ["cycle_id", "module_id"])
class TestProjectAnalyticsCycleModuleScope:
    def test_chart_ignores_another_project(self, session_client, workspace, create_user, param):
        project = _project(workspace, create_user)
        # The caller is not a member of the project the cycle and module belong to
        other = _cycle_and_module(_project(workspace, create_user, member=False), create_user)
        assert _chart(session_client, project, param, other[param]) == EMPTY_CHART

    def test_chart_covers_the_url_project_dates(self, session_client, workspace, create_user, param):
        project = _project(workspace, create_user)
        own = _cycle_and_module(project, create_user)
        keys = [row["key"] for row in _chart(session_client, project, param, own[param])["data"]]
        assert keys == ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05"]

    def test_chart_is_empty_without_an_end_date(self, session_client, workspace, create_user, param):
        project = _project(workspace, create_user)
        own = _cycle_and_module(project, create_user)
        # The dates are optional, so a start date can be stored on its own
        Cycle.objects.filter(id=own["cycle_id"]).update(end_date=None)
        Module.objects.filter(id=own["module_id"]).update(target_date=None)
        assert _chart(session_client, project, param, own[param]) == EMPTY_CHART

    def test_chart_ignores_another_workspace(self, session_client, workspace, create_user, param):
        other_workspace = Workspace.objects.create(name="Other", owner=create_user, slug=f"other-{uuid4().hex[:8]}")
        WorkspaceMember.objects.create(workspace=other_workspace, member=create_user, role=20)
        other = _cycle_and_module(_project(other_workspace, create_user), create_user)
        assert _chart(session_client, _project(workspace, create_user), param, other[param]) == EMPTY_CHART

    def test_stats_ignore_another_project(self, session_client, workspace, create_user, param):
        # The caller is a member of both projects, so only the project in the URL leaves the other one out
        project = _project(workspace, create_user)
        other = _cycle_and_module(_project(workspace, create_user), create_user)
        assert _stats(session_client, project, param, other[param]) == (0, [])

    def test_stats_count_the_url_project(self, session_client, workspace, create_user, param):
        project = _project(workspace, create_user)
        own = _cycle_and_module(project, create_user)
        count, rows = _stats(session_client, project, param, own[param])
        assert count == 1
        assert [row["un_started_work_items"] for row in rows] == [1]
