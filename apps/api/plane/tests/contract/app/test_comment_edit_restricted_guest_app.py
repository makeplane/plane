# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A restricted guest cannot edit or delete their comment on an issue hidden from them."""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueComment, Project, ProjectMember, User, WorkspaceMember

URL = "/api/workspaces/{slug}/projects/{pid}/issues/{iid}/comments/{pk}/"


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="P", identifier="CG", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    u = uuid4().hex[:8]
    guest = User.objects.create(email=f"g-{u}@plane.so", username=f"g_{u}")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, workspace=workspace, role=5)
    issue = Issue(name="secret", project=project, workspace=workspace)
    issue.save(created_by_id=create_user.id)
    comment = IssueComment.objects.create(issue=issue, project=project, workspace=workspace, comment_html="<p>c</p>")
    IssueComment.objects.filter(pk=comment.pk).update(created_by=guest)
    client = APIClient()
    client.force_authenticate(user=guest)
    return client, workspace, project, issue, comment


@pytest.mark.contract
@pytest.mark.django_db
class TestCommentEditRestrictedGuest:
    def test_patch_denied(self, setup):
        client, ws, project, issue, comment = setup
        r = client.patch(URL.format(slug=ws.slug, pid=project.id, iid=issue.id, pk=comment.id), {}, format="json")
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert "secret" not in str(r.data)

    def test_delete_denied(self, setup):
        client, ws, project, issue, comment = setup
        r = client.delete(URL.format(slug=ws.slug, pid=project.id, iid=issue.id, pk=comment.id))
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert IssueComment.objects.filter(pk=comment.pk).exists()
