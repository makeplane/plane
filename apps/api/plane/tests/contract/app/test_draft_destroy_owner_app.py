# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Drafts are private to their creator, so DELETE is too.

``destroy`` resolved the draft by workspace and pk only, and the decorator admits any workspace
admin, so an admin could soft-delete another member's draft.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import DraftIssue, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    with mock.patch("plane.db.mixins.soft_delete_related_objects"):
        yield


def url(workspace, draft):
    return f"/api/workspaces/{workspace.slug}/draft-issues/{draft.id}/"


def make_draft(workspace, owner):
    draft = DraftIssue(name="Private draft", workspace=workspace)
    draft.save(created_by_id=owner.id)
    return draft


@pytest.mark.contract
@pytest.mark.django_db
class TestDraftDestroyOwner:
    def test_workspace_admin_cannot_delete_another_users_draft(self, session_client, workspace):
        unique = uuid4().hex[:8]
        other = User.objects.create(email=f"o-{unique}@plane.so", username=f"o_{unique}")
        WorkspaceMember.objects.create(workspace=workspace, member=other, role=15)
        draft = make_draft(workspace, other)

        response = session_client.delete(url(workspace, draft))

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert DraftIssue.objects.filter(id=draft.id).exists()

    def test_owner_can_delete_own_draft(self, session_client, workspace, create_user):
        draft = make_draft(workspace, create_user)

        response = session_client.delete(url(workspace, draft))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not DraftIssue.objects.filter(id=draft.id).exists()
