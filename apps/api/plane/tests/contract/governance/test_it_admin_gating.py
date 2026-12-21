from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, WorkspaceMember
from plane.rbac.bootstrap import apply_company_template, assign_role
from plane.rbac.models import Role


def make_member(workspace, role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"user-{unique}@plane.so", username=f"user_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestItAdminGating:
    def test_workspace_member_me_reports_owner_as_it_admin(self, workspace, create_user):
        response = client_for(create_user).get(f"/api/workspaces/{workspace.slug}/workspace-members/me/")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["is_it_admin"] is True

    def test_normal_member_and_non_it_admin_roles_cannot_access_settings(self, workspace, create_user):
        member = make_member(workspace, role=15)
        coordinator = Role.objects.get(workspace=workspace, name="Project Coordinator and Office Coordinator")
        assign_role(workspace, member, coordinator, actor=create_user)
        client = client_for(member)

        me = client.get(f"/api/workspaces/{workspace.slug}/workspace-members/me/")
        assert me.data["is_it_admin"] is False

        # Settings APIs are blocked.
        assert client.get(f"/api/workspaces/{workspace.slug}/rbac/roles/").status_code == status.HTTP_403_FORBIDDEN
        assert client.get(f"/api/workspaces/{workspace.slug}/rbac/company-types/").status_code == status.HTTP_403_FORBIDDEN
        assert client.patch(
            f"/api/workspaces/{workspace.slug}/", {"name": "Renamed"}, format="json"
        ).status_code == status.HTTP_403_FORBIDDEN
        assert client.post(
            f"/api/workspaces/{workspace.slug}/rbac/members/create/",
            {"email": "blocked@example.org", "role_id": str(coordinator.id), "member_type": "member"},
            format="json",
        ).status_code == status.HTTP_403_FORBIDDEN
        assert client.post(
            f"/api/workspaces/{workspace.slug}/invitations/",
            {"emails": [{"email": "invite@example.org", "role": 15}]},
            format="json",
        ).status_code == status.HTTP_403_FORBIDDEN
        assert client.post(
            "/api/workspaces/", {"name": "Another Workspace", "slug": "another-workspace"}, format="json"
        ).status_code == status.HTTP_403_FORBIDDEN

    def test_legacy_admin_role_without_it_admin_flag_is_blocked(self, workspace, create_user):
        office_admin = make_member(workspace, role=20)
        office_role = Role.objects.get(workspace=workspace, name="Office Administrator and Finance")
        assign_role(workspace, office_admin, office_role, actor=create_user)
        client = client_for(office_admin)

        me = client.get(f"/api/workspaces/{workspace.slug}/workspace-members/me/")
        assert me.data["is_it_admin"] is False
        assert client.get(f"/api/workspaces/{workspace.slug}/rbac/roles/").status_code == status.HTTP_403_FORBIDDEN
        assert client.patch(
            f"/api/workspaces/{workspace.slug}/", {"name": "Blocked"}, format="json"
        ).status_code == status.HTTP_403_FORBIDDEN

    def test_it_admin_role_grants_settings_access(self, workspace, create_user):
        apply_company_template(workspace, "cleaning-company")
        it_user = make_member(workspace, role=20)
        it_role = Role.objects.get(workspace=workspace, name="IT Admin")
        assert it_role.is_it_admin is True
        assign_role(workspace, it_user, it_role, actor=create_user)
        client = client_for(it_user)

        me = client.get(f"/api/workspaces/{workspace.slug}/workspace-members/me/")
        assert me.data["is_it_admin"] is True
        roles = client.get(f"/api/workspaces/{workspace.slug}/rbac/roles/")
        assert roles.status_code == status.HTTP_200_OK
        assert any(role["name"] == "Cleaning Supervisor" for role in roles.data)
        update = client.patch(
            f"/api/workspaces/{workspace.slug}/", {"name": "Cleaning Co"}, format="json"
        )
        assert update.status_code == status.HTTP_200_OK, update.data
