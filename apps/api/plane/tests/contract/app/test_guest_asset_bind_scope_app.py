# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Imported pytest fixtures are requested by parameter name, which F811 misreads as redefinition.
# ruff: noqa: F811

"""A restricted guest (``guest_view_all_features=False``) must not bind an asset to an issue
or comment of an issue they did not create, through the generic asset endpoints. The
dedicated attachment endpoints already refuse it.

Reuses the fixtures of the sibling sub-resource test module.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import FileAsset
from plane.tests.contract.app.test_guest_issue_subresource_scope_app import (  # noqa: F401
    _make_comment,
    foreign_issue,
    guest,
    guest_client,
    own_issue,
    project,
)

ENTITY = FileAsset.EntityTypeContext
S3_STORAGE_PATH = "plane.app.views.asset.v2.S3Storage"


def _own_asset(workspace, project, guest, issue):
    asset = FileAsset(
        attributes={"name": "a.png", "type": "image/png", "size": 1},
        asset=f"{workspace.id}/{uuid4().hex}-a.png",
        size=1,
        workspace=workspace,
        project=project,
        issue_id=issue.id,
        entity_type=ENTITY.ISSUE_ATTACHMENT,
        is_uploaded=True,
    )
    asset.save(created_by_id=guest.id)
    return asset


def _post(client, url, entity_type, entity_id):
    payload = {
        "name": "a.png",
        "type": "image/png",
        "size": 1,
        "entity_type": entity_type,
        "entity_identifier": str(entity_id),
    }
    with mock.patch(S3_STORAGE_PATH) as storage:
        storage.return_value.generate_presigned_post.return_value = {}
        return client.post(url, payload, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestGuestAssetBindScope:
    @pytest.mark.parametrize("route", ["workspace", "project"])
    def test_guest_cannot_upload_to_foreign_issue(self, guest_client, workspace, project, foreign_issue, route):
        base = f"/api/assets/v2/workspaces/{workspace.slug}/"
        url = base if route == "workspace" else f"{base}projects/{project.id}/"
        before = FileAsset.objects.count()
        response = _post(guest_client, url, ENTITY.ISSUE_ATTACHMENT, foreign_issue.id)
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert FileAsset.objects.count() == before

    def test_guest_can_upload_to_own_issue(self, guest_client, workspace, project, own_issue):
        url = f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project.id}/"
        response = _post(guest_client, url, ENTITY.ISSUE_ATTACHMENT, own_issue.id)
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_guest_cannot_duplicate_onto_foreign_issue(
        self, guest_client, guest, workspace, project, foreign_issue, own_issue
    ):
        source = _own_asset(workspace, project, guest, own_issue)
        before = FileAsset.objects.count()
        response = guest_client.post(
            f"/api/assets/v2/workspaces/{workspace.slug}/duplicate-assets/{source.id}/",
            {"entity_type": ENTITY.ISSUE_ATTACHMENT, "entity_id": str(foreign_issue.id), "project_id": str(project.id)},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert FileAsset.objects.count() == before

    def test_guest_cannot_bind_to_comment_of_foreign_issue(
        self, guest_client, workspace, project, foreign_issue, create_user
    ):
        comment = _make_comment(foreign_issue, project, workspace, create_user)
        response = _post(
            guest_client,
            f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project.id}/",
            ENTITY.COMMENT_DESCRIPTION,
            comment.id,
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
