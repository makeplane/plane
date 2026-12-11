# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project cover or workspace logo can only point at its own asset.

Before the fix, ``cover_image_asset`` / ``logo_asset`` were writable to any
asset id, and replacing the cover then soft-deleted whatever asset the field
pointed at, including one in another workspace.
"""

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import FileAsset, Project, ProjectMember, User, Workspace


def make_asset(workspace, entity_type, project=None):
    return FileAsset.objects.create(
        attributes={"name": "img.png", "type": "image/png", "size": 10},
        asset=f"{workspace.id}/{uuid4().hex}.png",
        size=10,
        workspace=workspace,
        project=project,
        entity_type=entity_type,
        is_uploaded=True,
        storage_metadata={"size": 10},
    )


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Cover", identifier="CVR", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def foreign_workspace(db):
    owner = User.objects.create(email=f"victim-{uuid4().hex[:8]}@plane.so", username=uuid4().hex[:12])
    return Workspace.objects.create(name="Victim", owner=owner, slug=f"victim-{uuid4().hex[:8]}")


@pytest.fixture
def foreign_cover(foreign_workspace):
    """A project cover of a project in another workspace: right type, wrong owner."""
    other = Project.objects.create(name="Victim", identifier="VIC", workspace=foreign_workspace)
    return make_asset(foreign_workspace, FileAsset.EntityTypeContext.PROJECT_COVER, other)


@pytest.fixture
def foreign_logo(foreign_workspace):
    return make_asset(foreign_workspace, FileAsset.EntityTypeContext.WORKSPACE_LOGO)


def project_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/"


@pytest.mark.contract
@pytest.mark.django_db
class TestEntityAssetLinkScope:
    def test_project_cover_rejects_foreign_asset(self, session_client, workspace, project, foreign_cover):
        response = session_client.patch(
            project_url(workspace, project), {"cover_image_asset": str(foreign_cover.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project.refresh_from_db()
        assert project.cover_image_asset_id is None

    def test_project_cover_rejects_other_project_cover(self, session_client, workspace, project):
        sibling = Project.objects.create(name="Sibling", identifier="SIB", workspace=workspace)
        sibling_cover = make_asset(workspace, FileAsset.EntityTypeContext.PROJECT_COVER, sibling)
        response = session_client.patch(
            project_url(workspace, project), {"cover_image_asset": str(sibling_cover.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_project_cover_accepts_own_asset_and_null(self, session_client, workspace, project, mock_celery):
        own = make_asset(workspace, FileAsset.EntityTypeContext.PROJECT_COVER, project)
        url = project_url(workspace, project)
        assert session_client.patch(url, {"cover_image_asset": str(own.id)}, format="json").status_code == 200
        project.refresh_from_db()
        assert project.cover_image_asset_id == own.id
        assert session_client.patch(url, {"cover_image_asset": None}, format="json").status_code == 200
        project.refresh_from_db()
        assert project.cover_image_asset_id is None

    def test_workspace_logo_rejects_foreign_asset(self, session_client, workspace, foreign_logo):
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/", {"logo_asset": str(foreign_logo.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        workspace.refresh_from_db()
        assert workspace.logo_asset_id is None

    def test_replacing_cover_does_not_delete_foreign_asset(self, session_client, workspace, project, foreign_cover):
        # A link the serializer would now refuse (e.g. stored before the fix)
        Project.objects.filter(id=project.id).update(cover_image_asset=foreign_cover)
        new_cover = make_asset(workspace, FileAsset.EntityTypeContext.PROJECT_COVER, project)

        response = session_client.patch(
            f"/api/assets/v2/workspaces/{workspace.slug}/{new_cover.id}/", {}, format="json"
        )

        assert response.status_code == status.HTTP_204_NO_CONTENT
        project.refresh_from_db()
        assert project.cover_image_asset_id == new_cover.id
        assert FileAsset.all_objects.get(id=foreign_cover.id).is_deleted is False
