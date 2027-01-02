# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The public archived cycle list sums estimate point values over the work items still in the cycle.

GET /api/v1/workspaces/<slug>/projects/<project_id>/archived-cycles/
"""

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Cycle, CycleIssue, Estimate, EstimatePoint, Issue, Project, ProjectMember, State


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Launch", identifier="LNCH", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def cycle(project, create_user):
    return Cycle.objects.create(
        name="Old sprint",
        owned_by=create_user,
        project=project,
        workspace=project.workspace,
        archived_at=timezone.now(),
    )


@pytest.fixture
def add_issue(project, cycle):
    """Add a work item to the cycle whose estimate point has ``value`` at position ``key``."""
    common = {"project": project, "workspace": project.workspace}
    estimate = Estimate.objects.create(name="Points", type="points", **common)

    def add(key, value, group, **issue_fields):
        state, _ = State.objects.get_or_create(name=group, group=group, **common)
        point = EstimatePoint.objects.create(estimate=estimate, key=key, value=value, **common)
        issue = Issue.objects.create(name=value, state=state, estimate_point=point, **issue_fields, **common)
        return CycleIssue.objects.create(cycle=cycle, issue=issue, **common)

    return add


def archived_cycle(api_key_client, project):
    url = f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/archived-cycles/"
    response = api_key_client.get(url)
    assert response.status_code == status.HTTP_200_OK, response.data
    (result,) = response.data["results"]
    return result


@pytest.mark.contract
@pytest.mark.django_db
class TestExternalApiArchivedCycleEstimateTotals:
    def test_sums_point_values_rather_than_their_positions(self, api_key_client, project, add_issue):
        add_issue(1, "5", "completed")
        add_issue(2, "8", "started")

        result = archived_cycle(api_key_client, project)

        assert result["total_estimates"] == 13
        assert result["completed_estimates"] == 5
        assert result["started_estimates"] == 8

    def test_total_skips_work_items_no_longer_counted(self, api_key_client, project, add_issue):
        add_issue(1, "5", "completed")
        removed = add_issue(2, "8", "started")
        # Removing a work item from a cycle soft-deletes its bridge row
        CycleIssue.objects.filter(id=removed.id).update(deleted_at=timezone.now())
        add_issue(3, "13", "backlog", is_draft=True)
        add_issue(4, "21", "backlog", archived_at=timezone.now().date())

        assert archived_cycle(api_key_client, project)["total_estimates"] == 5
