# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A work item attachment is confirmed by its uploader or a project admin, on the web and the v1 routes.

It is the rule attachment delete and the generic asset routes follow. For anyone else the attachment stays pending
and no activity is recorded.
"""

from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

import pytest

from plane.db.models import FileAsset, Issue, Project, ProjectMember, WorkspaceMember
from plane.tests.factories import UserFactory

ADMIN, MEMBER, GUEST = 20, 15, 5
ROUTES = {
    "web": (
        "session_client",
        "plane.app.views.issue.attachment",
        "/api/assets/v2/workspaces/{slug}/projects/{project}/issues/{issue}/attachments/",
    ),
    "v1": (
        "api_key_client",
        "plane.api.views.issue",
        "/api/v1/workspaces/{slug}/projects/{project}/work-items/{issue}/attachments/",
    ),
}


@pytest.fixture(params=ROUTES)
def confirm(request, workspace, create_user):
    """Create a pending asset on a work item and confirm it as create_user, who has the given project role."""
    client, view, url = ROUTES[request.param]
    project = Project.objects.create(name="Uploads", identifier="UP", workspace=workspace, guest_view_all_features=True)
    issue = Issue.objects.create(name="issue", project=project, workspace=workspace)

    def _confirm(role, uploader=None, entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT):
        """Without an uploader, create_user requests the upload slot through the route itself."""
        # A workspace admin acts as an admin in their projects, so the workspace role follows the project role
        WorkspaceMember.objects.update_or_create(workspace=workspace, member=create_user, defaults={"role": role})
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=role)
        caller = request.getfixturevalue(client)
        path = url.format(slug=workspace.slug, project=project.id, issue=issue.id)
        with (
            mock.patch(f"{view}.S3Storage") as storage,
            mock.patch(f"{view}.issue_activity") as activity,
            mock.patch(f"{view}.get_asset_object_metadata"),
            mock.patch(f"{view}.base_host", return_value="http://testserver"),
        ):
            if uploader:
                asset = FileAsset(
                    attributes={"name": "a.png"},
                    asset=f"{workspace.id}/{uuid4().hex}-a.png",
                    workspace=workspace,
                    project=project,
                    issue=issue,
                    entity_type=entity_type,
                )
                asset.save(created_by_id=uploader.id)
            else:
                storage.return_value.generate_presigned_post.return_value = {}
                slot = caller.post(path, {"name": "a.png", "type": "image/png", "size": 10}, format="json")
                asset = FileAsset.objects.get(pk=slot.data["asset_id"])
                assert asset.created_by == create_user
            response = caller.patch(f"{path}{asset.id}/", {}, format="json")
        asset.refresh_from_db()
        return SimpleNamespace(
            status=response.status_code, is_uploaded=asset.is_uploaded, activities=activity.delay.call_count
        )

    return _confirm


@pytest.mark.contract
@pytest.mark.django_db
class TestAttachmentConfirmOwner:
    @pytest.mark.parametrize("role", [MEMBER, GUEST])
    def test_attachment_of_another_user_stays_pending(self, confirm, role):
        assert confirm(role, UserFactory()) == SimpleNamespace(status=403, is_uploaded=False, activities=0)

    @pytest.mark.parametrize("role", [ADMIN, MEMBER, GUEST])
    def test_uploader_confirms_own_attachment(self, confirm, role):
        assert confirm(role) == SimpleNamespace(status=204, is_uploaded=True, activities=1)

    def test_admin_confirms_attachment_of_another_user(self, confirm):
        assert confirm(ADMIN, UserFactory()) == SimpleNamespace(status=204, is_uploaded=True, activities=1)

    def test_description_image_is_not_an_attachment(self, confirm):
        result = confirm(MEMBER, UserFactory(), FileAsset.EntityTypeContext.ISSUE_DESCRIPTION)

        assert result == SimpleNamespace(status=404, is_uploaded=False, activities=0)
