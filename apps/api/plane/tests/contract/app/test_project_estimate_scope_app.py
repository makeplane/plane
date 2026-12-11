# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project can only link its own estimate.

``ProjectSerializer`` accepted any estimate pk, so a member could point their project at a secret
project's estimate and read it (with its points) from ``workspaces/<slug>/estimates/``.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Estimate, EstimatePoint, Project, ProjectMember, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def secret_estimate(db, workspace, create_user):
    project = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, network=0)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    estimate = Estimate.objects.create(name="Hidden", project=project, workspace=workspace)
    EstimatePoint.objects.create(estimate=estimate, key=0, value="42", project=project, workspace=workspace)
    return estimate


@pytest.fixture
def attacker(workspace):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    project = Project.objects.create(name="Mine", identifier="MINE", workspace=workspace)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=20)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, project


@pytest.mark.contract
class TestProjectEstimateScope:
    def test_cannot_link_another_projects_estimate(self, workspace, attacker, secret_estimate):
        client, project = attacker
        response = client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/",
            {"estimate": str(secret_estimate.id)},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project.refresh_from_db()
        assert project.estimate_id is None

    def test_workspace_estimates_hide_foreign_estimate(self, workspace, attacker, secret_estimate):
        client, project = attacker
        # a link made before the serializer check existed
        Project.objects.filter(id=project.id).update(estimate=secret_estimate)
        response = client.get(f"/api/workspaces/{workspace.slug}/estimates/")
        assert response.status_code == status.HTTP_200_OK
        assert str(secret_estimate.id) not in {str(e["id"]) for e in response.data}
