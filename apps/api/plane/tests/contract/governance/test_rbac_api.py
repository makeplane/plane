from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, WorkspaceMember
from plane.db.models.workspace import Team
from plane.rbac.bootstrap import assign_role, ensure_workspace_rbac
from plane.rbac.models import Permission, PermissionGroup, Role, RoleAssignment, TeamMembership


def make_member(workspace, role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}", first_name="Member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestRBAC:
    def test_workspace_creation_seeds_parameterized_roles_and_groups(self, workspace):
        roles = Role.objects.filter(workspace=workspace)
        expected_names = {
            "Office Administrator and Finance",
            "Project Coordinator and Office Coordinator",
            "Researchers",
            "Researchers Associates",
            "Projects Specialists",
            "IT Admin",
            "Senior Management",
            "Research Assistance",
        }
        assert set(roles.values_list("name", flat=True)) == expected_names
        assert roles.filter(is_default=True, name="Office Administrator and Finance").exists()
        assert PermissionGroup.objects.filter(workspace=workspace, is_template=True).count() >= 8
        admin_role = roles.get(name="Office Administrator and Finance")
        assignment = RoleAssignment.objects.get(workspace=workspace, user=workspace.owner)
        assert assignment.role_id == admin_role.id
        assert admin_role.effective_permission_keys() >= {"rbac.manage", "mee.report", "recurring.manage"}

        senior = roles.get(name="Senior Management")
        senior_perms = senior.effective_permission_keys()
        assert {"mee.report", "reports.view", "mee.review", "recurring.view_all"} <= senior_perms
        assert "tasks.create" not in senior_perms
        assoc = roles.get(name="Researchers Associates")
        assert {"tasks.view", "tasks.create", "tasks.edit", "recurring.complete", "mee.evaluate"} <= assoc.effective_permission_keys()
        assert "tasks.delete" not in assoc.effective_permission_keys()
        it_admin = roles.get(name="IT Admin")
        assert {"rbac.manage", "members.manage", "teams.manage", "workspace.manage"} <= it_admin.effective_permission_keys()

    def test_one_click_role_template_apply_creates_and_resets_roles(self, workspace, create_user):
        admin = client_for(create_user)
        slug = workspace.slug
        senior = Role.objects.get(workspace=workspace, name="Senior Management")
        senior.permissions.set([])
        senior.permission_groups.set([])

        response = admin.post(f"/api/workspaces/{slug}/rbac/templates/apply/", {}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["applied"] is True
        assert response.data["count"] == 8
        senior.refresh_from_db()
        assert "mee.report" in senior.effective_permission_keys()
        assert "reports.view" in senior.effective_permission_keys()

        member = make_member(workspace)
        denied = client_for(member).post(f"/api/workspaces/{slug}/rbac/templates/apply/", {}, format="json")
        assert denied.status_code == status.HTTP_403_FORBIDDEN

    def test_admin_can_define_role_from_direct_permissions_and_group_templates(self, workspace, create_user):
        client = client_for(create_user)
        slug = workspace.slug

        group_response = client.post(
            f"/api/workspaces/{slug}/rbac/permission-groups/",
            {
                "name": "Finance Reporting",
                "description": "Finance oversight",
                "permission_keys": ["mee.report", "reports.view", "mee.view_all"],
            },
            format="json",
        )
        assert group_response.status_code == status.HTTP_201_CREATED, group_response.data
        group_id = group_response.data["id"]

        role_response = client.post(
            f"/api/workspaces/{slug}/rbac/roles/",
            {
                "name": "Finance Officer",
                "description": "Custom office label",
                "color": "#FF0000",
                "base_role": 15,
                "permission_keys": ["workspace.view"],
                "permission_group_ids": [group_id],
            },
            format="json",
        )
        assert role_response.status_code == status.HTTP_201_CREATED, role_response.data
        role_id = role_response.data["id"]
        assert set(role_response.data["permissions"]) == {
            "workspace.view",
            "mee.report",
            "reports.view",
            "mee.view_all",
        }

        member = make_member(workspace)
        assign_response = client.patch(
            f"/api/workspaces/{slug}/rbac/members/{member.id}/",
            {"role_id": role_id},
            format="json",
        )
        assert assign_response.status_code == status.HTTP_200_OK, assign_response.data
        assert assign_response.data["role"]["name"] == "Finance Officer"
        assert set(assign_response.data["permissions"]) == {
            "workspace.view",
            "mee.report",
            "reports.view",
            "mee.view_all",
        }
        assert WorkspaceMember.objects.get(workspace=workspace, member=member).role == 15

        # Permission group changes are reflected immediately in effective permissions.
        client.patch(
            f"/api/workspaces/{slug}/rbac/permission-groups/{group_id}/",
            {"permission_keys": ["mee.report"]},
            format="json",
        )
        me = client_for(member).get(f"/api/workspaces/{slug}/rbac/me/")
        assert me.status_code == status.HTTP_200_OK
        assert set(me.data["permissions"]) == {"workspace.view", "mee.report"}

    def test_permission_enforcement_and_custom_role_updates(self, workspace, create_user):
        admin = client_for(create_user)
        slug = workspace.slug
        member = make_member(workspace)
        member_client = client_for(member)

        # Default member cannot manage roles.
        denied = member_client.post(
            f"/api/workspaces/{slug}/rbac/roles/",
            {"name": "Sneaky", "base_role": 15, "permission_keys": ["rbac.manage"]},
            format="json",
        )
        assert denied.status_code == status.HTTP_403_FORBIDDEN

        role = Role.objects.create(workspace=workspace, name="Auditor", base_role=5)
        role.permissions.set(Permission.objects.filter(key__in=["rbac.view", "workspace.view"]))
        assign_role(workspace, member, role, actor=create_user)
        assert WorkspaceMember.objects.get(workspace=workspace, member=member).role == 5

        # Only IT administrators can access role management.
        assert member_client.get(f"/api/workspaces/{slug}/rbac/roles/").status_code == status.HTTP_403_FORBIDDEN
        role.is_it_admin = True
        role.save()
        assert member_client.get(f"/api/workspaces/{slug}/rbac/roles/").status_code == status.HTTP_200_OK
        still_denied = member_client.post(
            f"/api/workspaces/{slug}/rbac/roles/",
            {"name": "No Way", "base_role": 5},
            format="json",
        )
        assert still_denied.status_code == status.HTTP_403_FORBIDDEN

        # Granting rbac.manage to the IT admin role enables role creation.
        role.permissions.add(role.permissions.model.objects.get(key="rbac.manage"))
        role.save()
        allowed = member_client.post(
            f"/api/workspaces/{slug}/rbac/roles/",
            {"name": "No Way", "base_role": 5, "permission_keys": []},
            format="json",
        )
        assert allowed.status_code == status.HTTP_201_CREATED, allowed.data

    def test_validation_and_owner_protection(self, workspace, create_user):
        admin = client_for(create_user)
        slug = workspace.slug

        bad_permission = admin.post(
            f"/api/workspaces/{slug}/rbac/roles/",
            {"name": "Bad", "base_role": 15, "permission_keys": ["does.not.exist"]},
            format="json",
        )
        assert bad_permission.status_code == status.HTTP_400_BAD_REQUEST

        bad_base = admin.post(
            f"/api/workspaces/{slug}/rbac/roles/",
            {"name": "Bad Base", "base_role": 99},
            format="json",
        )
        assert bad_base.status_code == status.HTTP_400_BAD_REQUEST

        non_admin_role = Role.objects.get(workspace=workspace, name="Research Assistance")
        demote_owner = admin.patch(
            f"/api/workspaces/{slug}/rbac/members/{create_user.id}/",
            {"role_id": str(non_admin_role.id)},
            format="json",
        )
        assert demote_owner.status_code == status.HTTP_400_BAD_REQUEST

        default_role = Role.objects.get(workspace=workspace, is_default=True, base_role=15)
        delete_default = admin.delete(f"/api/workspaces/{slug}/rbac/roles/{default_role.id}/")
        assert delete_default.status_code == status.HTTP_400_BAD_REQUEST

        custom_role = Role.objects.create(workspace=workspace, name="Temporary", base_role=15)
        delete_custom = admin.delete(f"/api/workspaces/{slug}/rbac/roles/{custom_role.id}/")
        assert delete_custom.status_code == status.HTTP_204_NO_CONTENT
        assert not Role.objects.filter(pk=custom_role.pk).exists()

    def test_teams_management_and_permissions(self, workspace, create_user):
        admin = client_for(create_user)
        slug = workspace.slug
        a = make_member(workspace)
        b = make_member(workspace)
        custom_role = Role.objects.create(workspace=workspace, name="Research Assistant", base_role=15)

        response = admin.post(
            f"/api/workspaces/{slug}/rbac/teams/",
            {
                "name": "Research Team",
                "description": "Field research",
                "member_entries": [
                    {"member_id": str(a.id), "role_id": str(custom_role.id), "is_lead": True},
                    {"member_id": str(b.id)},
                ],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        team_id = response.data["id"]
        assert len(response.data["members"]) == 2
        assert sum(1 for m in response.data["members"] if m["is_lead"]) == 1
        assert TeamMembership.objects.filter(team_id=team_id, is_active=True).count() == 2

        duplicate = admin.post(f"/api/workspaces/{slug}/rbac/teams/", {"name": "Research Team"}, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST

        invalid_member = admin.post(
            f"/api/workspaces/{slug}/rbac/teams/",
            {"name": "External", "member_entries": [{"member_id": str(uuid4())}]},
            format="json",
        )
        assert invalid_member.status_code == status.HTTP_400_BAD_REQUEST

        # Update membership: remove b, keep a.
        update = admin.patch(
            f"/api/workspaces/{slug}/rbac/teams/{team_id}/",
            {"name": "Field Research Team", "member_entries": [{"member_id": str(a.id), "is_lead": True}]},
            format="json",
        )
        assert update.status_code == status.HTTP_200_OK, update.data
        assert len(update.data["members"]) == 1
        assert TeamMembership.objects.filter(team_id=team_id, is_active=True).count() == 1

        # Members without teams.manage cannot mutate teams.
        research_assistant = Role.objects.get(workspace=workspace, name="Research Assistance")
        assign_role(workspace, a, research_assistant, actor=create_user)
        assert client_for(a).post(
            f"/api/workspaces/{slug}/rbac/teams/", {"name": "Unauthorized"}, format="json"
        ).status_code == status.HTTP_403_FORBIDDEN

        delete = admin.delete(f"/api/workspaces/{slug}/rbac/teams/{team_id}/")
        assert delete.status_code == status.HTTP_204_NO_CONTENT
        assert not Team.objects.filter(pk=team_id).exists()

    def test_new_member_fallback_uses_default_role_permissions(self, workspace):
        ensure_workspace_rbac(workspace)
        member = make_member(workspace, role=15)
        response = client_for(member).get(f"/api/workspaces/{workspace.slug}/rbac/me/")
        assert response.status_code == status.HTTP_200_OK
        assert "tasks.create" in response.data["permissions"]
        assert "rbac.manage" not in response.data["permissions"]
