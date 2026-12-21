from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, Workspace, WorkspaceMember


def make_member(workspace, role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceUrlEditing:
    def test_admin_can_change_workspace_url_and_old_url_stops_working(self, workspace, create_user):
        admin = client_for(create_user)
        response = admin.patch(
            f"/api/workspaces/{workspace.slug}/",
            {"slug": "zrcp-new-url"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["slug"] == "zrcp-new-url"
        workspace.refresh_from_db()
        assert workspace.slug == "zrcp-new-url"

        assert admin.get(f"/api/workspaces/{workspace.slug}/").status_code == status.HTTP_200_OK
        assert admin.get("/api/workspaces/test-workspace/").status_code == status.HTTP_404_NOT_FOUND

    def test_workspace_url_validation(self, workspace, create_user):
        admin = client_for(create_user)
        other = Workspace.objects.create(name="Other", slug="taken-url", owner=create_user)

        duplicate = admin.patch(f"/api/workspaces/{workspace.slug}/", {"slug": other.slug}, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        workspace.refresh_from_db()
        assert workspace.slug == "test-workspace"

        invalid_chars = admin.patch(f"/api/workspaces/{workspace.slug}/", {"slug": "bad slug!"}, format="json")
        assert invalid_chars.status_code == status.HTTP_400_BAD_REQUEST

        restricted = admin.patch(f"/api/workspaces/{workspace.slug}/", {"slug": "settings"}, format="json")
        assert restricted.status_code == status.HTTP_400_BAD_REQUEST

        empty = admin.patch(f"/api/workspaces/{workspace.slug}/", {"slug": ""}, format="json")
        assert empty.status_code == status.HTTP_400_BAD_REQUEST

    def test_non_admin_cannot_change_workspace_url(self, workspace):
        member = make_member(workspace, role=15)
        response = client_for(member).patch(
            f"/api/workspaces/{workspace.slug}/",
            {"slug": "unauthorized-url"},
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        workspace.refresh_from_db()
        assert workspace.slug == "test-workspace"
