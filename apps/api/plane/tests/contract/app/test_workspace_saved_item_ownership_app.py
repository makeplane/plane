# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Saved analytic views and workspace themes are changed by their creator or a workspace admin."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import AnalyticView, User, WorkspaceMember, WorkspaceTheme


def member_of(workspace):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("path", ["analytic-view", "workspace-themes"])
def test_only_creator_or_admin_updates_and_deletes(workspace, create_user, path):
    creator, other = member_of(workspace), member_of(workspace)

    def saved_item():
        if path == "analytic-view":
            item = AnalyticView.objects.create(name=uuid4().hex, workspace=workspace, query={})
        else:
            item = WorkspaceTheme.objects.create(name=uuid4().hex, workspace=workspace, actor=creator)
        # save() sets created_by from the request user, and there is none here
        type(item).objects.filter(id=item.id).update(created_by=creator)
        return f"/api/workspaces/{workspace.slug}/{path}/{item.id}/"

    url = saved_item()
    assert client_for(other).patch(url, {"name": "other"}, format="json").status_code == 403
    assert client_for(other).delete(url).status_code == 403
    assert client_for(creator).patch(url, {"name": "creator"}, format="json").status_code == 200
    assert client_for(creator).delete(url).status_code == 204

    url = saved_item()
    assert client_for(create_user).patch(url, {"name": "admin"}, format="json").status_code == 200
    assert client_for(create_user).delete(url).status_code == 204
