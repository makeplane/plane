# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Only a project admin deletes an intake."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Intake, Project, ProjectMember, User, WorkspaceMember


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("path", ["intakes", "inboxes"])
def test_only_project_admin_deletes_an_intake(workspace, create_user, path):
    project = Project.objects.create(name="Deals", identifier="DEAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    unique = uuid4().hex[:8]
    member = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=15)
    intake = Intake.objects.create(name="Extra", project=project, workspace=workspace)
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/{path}/{intake.id}/"

    client = APIClient()
    client.force_authenticate(user=member)
    assert client.delete(url).status_code == 403
    assert Intake.objects.filter(id=intake.id).exists()

    client.force_authenticate(user=create_user)
    assert client.delete(url).status_code == 204
