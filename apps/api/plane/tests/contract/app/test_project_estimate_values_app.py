# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""A project's work item values in its non primary estimates, read by the Analytic attribute insights."""

import pytest
from rest_framework import status

from plane.db.models import Estimate, EstimatePoint, Issue, IssueEstimateValue, Project, ProjectMember, User


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Attributes", identifier="ATR", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def systems(project):
    """A primary points estimate, and a categories estimate that work items carry beside it."""
    points = Estimate.objects.create(name="points", type="points", project=project, last_used=True)
    categories = Estimate.objects.create(name="categories", type="categories", project=project, last_used=True)
    Project.objects.filter(pk=project.pk).update(estimate=points)
    return {
        "points": points,
        "categories": categories,
        "bug": EstimatePoint.objects.create(estimate=categories, project=project, key=1, value="Bug"),
    }


def _issue_by(project, name, author):
    """A work item whose creator is kept as given (saving outside a request would reset it)."""
    issue = Issue(name=name, project=project, created_by=author)
    issue.save(disable_auto_set_user=True)
    return issue


def _url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/estimate-values/"


@pytest.mark.django_db
def test_lists_values_beside_the_primary_estimate(session_client, project, systems):
    issue = Issue.objects.create(name="tagged", project=project)
    IssueEstimateValue.objects.create(
        issue=issue, estimate=systems["categories"], estimate_point=systems["bug"], project=project
    )

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data == [
        {"issue_id": issue.id, "estimate_id": systems["categories"].id, "estimate_point_id": systems["bug"].id}
    ]


@pytest.mark.django_db
def test_guest_sees_only_work_items_they_created(session_client, create_user, project, systems):
    other = User.objects.create(
        username="other-member", email="other@example.com", first_name="Other", last_name="Member"
    )
    mine = _issue_by(project, "mine", create_user)
    theirs = _issue_by(project, "theirs", other)
    for issue in (mine, theirs):
        IssueEstimateValue.objects.create(
            issue=issue, estimate=systems["categories"], estimate_point=systems["bug"], project=project
        )
    ProjectMember.objects.filter(project=project, member=create_user).update(role=5)

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert [row["issue_id"] for row in response.data] == [mine.id]
