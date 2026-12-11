# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Transferring a cycle's work items to a cycle that isn't in the project is a 400, not a 500,
on both the web app endpoint and the public API endpoint."""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Cycle, CycleIssue, Issue, Project, ProjectMember


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Transfers", identifier="TRF", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def ended_cycle(project, create_user):
    now = timezone.now()
    cycle = Cycle.objects.create(
        name="Ended",
        project=project,
        workspace=project.workspace,
        start_date=now - timedelta(days=14),
        end_date=now - timedelta(days=1),
        owned_by=create_user,
    )
    issue = Issue.objects.create(name="Open item", project=project, workspace=project.workspace)
    CycleIssue.objects.create(cycle=cycle, issue=issue, project=project, workspace=project.workspace)
    return cycle


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("client_fixture, prefix", [("session_client", "/api"), ("api_key_client", "/api/v1")])
@pytest.mark.parametrize("destination", ["random", "other_project"])
def test_transfer_to_cycle_outside_the_project_is_rejected(
    request, workspace, create_user, project, ended_cycle, client_fixture, prefix, destination
):
    if destination == "random":
        new_cycle_id = uuid.uuid4()
    else:
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        other_cycle = Cycle.objects.create(name="Elsewhere", project=other, workspace=workspace, owned_by=create_user)
        new_cycle_id = other_cycle.id
    client = request.getfixturevalue(client_fixture)
    url = f"{prefix}/workspaces/{workspace.slug}/projects/{project.id}/cycles/{ended_cycle.id}/transfer-issues/"

    resp = client.post(url, {"new_cycle_id": str(new_cycle_id)}, format="json")

    assert resp.status_code == status.HTTP_400_BAD_REQUEST, resp.content
    assert resp.data["error"] == "Destination cycle not found"
    assert CycleIssue.objects.filter(cycle=ended_cycle).count() == 1
