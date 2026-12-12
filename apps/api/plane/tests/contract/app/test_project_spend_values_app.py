# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""A project's actual spend per work item and estimate system, read by the Analytic attribute insights."""

from decimal import Decimal

import pytest
from rest_framework import status

from plane.db.models import Estimate, EstimatePoint, Issue, IssueSpendValue, IssueWorklog, Project, ProjectMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Spending", identifier="SPN", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def systems(project):
    categories = Estimate.objects.create(name="categories", type="categories", project=project, last_used=True)
    time = Estimate.objects.create(name="time", type="time", time_unit="hour", project=project, last_used=True)
    return {
        "categories": categories,
        "bug": EstimatePoint.objects.create(estimate=categories, project=project, key=1, value="Bug"),
        "time": time,
    }


def _url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/spend-values/"


@pytest.mark.django_db
def test_lists_stored_spend_and_time_spend_per_work_item(session_client, create_user, project, systems):
    issue = Issue.objects.create(name="done", project=project)
    IssueSpendValue.objects.create(
        issue=issue, estimate=systems["categories"], estimate_point=systems["bug"], project=project
    )
    IssueWorklog.objects.create(
        issue=issue, project=project, workspace=project.workspace, user=create_user, duration_seconds=5400
    )

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    by_estimate = {row["estimate_id"]: row for row in response.data}
    assert by_estimate[systems["categories"].id]["estimate_point_id"] == systems["bug"].id
    assert by_estimate[systems["time"].id]["issue_id"] == issue.id
    assert by_estimate[systems["time"].id]["amount"] == Decimal("1.50")
