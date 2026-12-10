# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Script-capable types (SVG, XML, JS, CSS) are not accepted as attachments, while the
text types allowed for attachments still are."""

from unittest.mock import patch

import pytest
from rest_framework import status

from plane.db.models import FileAsset, Issue, ProjectMember
from plane.tests.factories import ProjectFactory


@pytest.fixture
def issue(workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="SCR")
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return Issue.objects.create(name="issue", project=project, workspace=workspace)


def _post(client, workspace, issue, content_type):
    url = f"/api/assets/v2/workspaces/{workspace.slug}/projects/{issue.project_id}/issues/{issue.id}/attachments/"
    with patch("plane.app.views.issue.attachment.S3Storage") as storage:
        storage.return_value.generate_presigned_post.return_value = {}
        return client.post(url, {"name": "f", "type": content_type, "size": 10}, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestAttachmentScriptTypes:
    @pytest.mark.parametrize(
        "content_type", ["image/svg+xml", "text/xml", "application/xml", "text/javascript", "text/css"]
    )
    def test_script_capable_type_rejected(self, session_client, workspace, issue, content_type):
        response = _post(session_client, workspace, issue, content_type)
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert not FileAsset.objects.exists()

    @pytest.mark.parametrize("content_type", ["text/plain", "text/csv", "application/json", "text/markdown"])
    def test_text_types_still_accepted(self, session_client, workspace, issue, content_type):
        response = _post(session_client, workspace, issue, content_type)
        assert response.status_code == status.HTTP_200_OK, response.data
