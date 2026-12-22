# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The external API applies the configurable capabilities the app API applies (role-access-control, Task 6)."""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import InstanceAccessPolicy, Project, WorkspaceMember
from plane.db.models.api import APIToken
from plane.tests.factories import UserFactory, WorkspaceMemberFactory
from plane.utils import access_policy
from plane.utils.access_policy import Capability

MEMBER = 15


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: True)


@pytest.fixture
def member_client(workspace):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=workspace, member=user, role=MEMBER)
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=APIToken.objects.create(user=user).token)
    return client


@pytest.mark.contract
@pytest.mark.django_db
def test_external_project_create_follows_the_ceiling(workspace, member_client, flag_on):
    InstanceAccessPolicy.objects.create(capability=Capability.PROJECT_CREATE, role=MEMBER, allowed=False)
    url = f"/api/v1/workspaces/{workspace.slug}/projects/"
    response = member_client.post(url, {"name": "External blocked", "identifier": "EXB"}, format="json")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert not Project.objects.filter(name="External blocked").exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_external_project_create_is_unchanged_by_default(workspace, member_client):
    # No rows and the flag off: the baseline lets a member create a project, as before.
    assert WorkspaceMember.objects.filter(workspace=workspace, role=MEMBER).exists()
    url = f"/api/v1/workspaces/{workspace.slug}/projects/"
    response = member_client.post(url, {"name": "External allowed", "identifier": "EXA"}, format="json")
    assert response.status_code == status.HTTP_201_CREATED, response.data
