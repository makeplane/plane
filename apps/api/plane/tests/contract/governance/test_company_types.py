from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, WorkspaceMember
from plane.rbac.bootstrap import assign_role
from plane.rbac.models import PermissionGroup, Role, RoleAssignment, WorkspaceCompanyType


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
class TestCompanyTypes:
    def test_lists_ten_company_templates_with_roles_and_groups(self, workspace, create_user):
        response = client_for(create_user).get(f"/api/workspaces/{workspace.slug}/rbac/company-types/")
        assert response.status_code == status.HTTP_200_OK, response.data
        templates = response.data["company_types"]
        assert len(templates) == 10
        keys = {t["key"] for t in templates}
        assert {"research-centre", "cleaning-company", "tour-company"} <= keys
        cleaning = next(t for t in templates if t["key"] == "cleaning-company")
        assert any(role["name"] == "Cleaning Supervisor" for role in cleaning["roles"])
        assert "Cleaning Operations Management" in cleaning["groups"]
        assert response.data["current"] is None

    def test_apply_cleaning_company_replaces_roles_and_preserves_assignments(self, workspace, create_user):
        member = make_member(workspace, role=15)
        old_member_role = Role.objects.get(workspace=workspace, name="Project Coordinator and Office Coordinator")
        assign_role(workspace, member, old_member_role, actor=create_user)
        old_owner_role = RoleAssignment.objects.get(workspace=workspace, user=create_user).role

        client = client_for(create_user)
        response = client.post(
            f"/api/workspaces/{workspace.slug}/rbac/company-types/apply/",
            {"template_id": "cleaning-company"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["applied"] is True
        assert response.data["company_type"]["key"] == "cleaning-company"

        active_roles = Role.objects.filter(workspace=workspace)
        names = set(active_roles.values_list("name", flat=True))
        assert {"Managing Director", "Operations Manager", "Cleaning Supervisor", "Cleaner"} <= names
        assert "Research Director" not in names
        assert PermissionGroup.objects.filter(workspace=workspace, name="Cleaning Operations Management").exists()

        company_type = WorkspaceCompanyType.objects.get(workspace=workspace)
        assert company_type.template_key == "cleaning-company"

        # Owner becomes the template's admin role and members still have valid active assignments.
        owner_assignment = RoleAssignment.objects.get(workspace=workspace, user=create_user, is_active=True)
        assert owner_assignment.role.name == "Managing Director"
        assert owner_assignment.role.base_role == 20
        assert WorkspaceMember.objects.get(workspace=workspace, member=create_user).role == 20
        member_assignment = RoleAssignment.objects.get(workspace=workspace, user=member, is_active=True)
        assert member_assignment.role in active_roles.all()
        assert member_assignment.role.base_role == 15
        assert old_owner_role not in active_roles.all()

        current = client.get(f"/api/workspaces/{workspace.slug}/rbac/company-types/")
        assert current.data["current"]["key"] == "cleaning-company"
        assert current.data["current"]["name"] == "Cleaning Company"

    def test_switch_company_template_and_customize_roles(self, workspace, create_user):
        client = client_for(create_user)
        apply_tour = client.post(
            f"/api/workspaces/{workspace.slug}/rbac/company-types/apply/",
            {"template_id": "tour-company"},
            format="json",
        )
        assert apply_tour.status_code == status.HTTP_200_OK
        assert Role.objects.filter(workspace=workspace, name="Tour Guide").exists()
        assert not Role.objects.filter(workspace=workspace, name="Cleaner").exists()

        role = Role.objects.get(workspace=workspace, name="Tour Guide")
        patch = client.patch(
            f"/api/workspaces/{workspace.slug}/rbac/roles/{role.id}/",
            {"name": "Senior Tour Guide", "permission_keys": ["tasks.view", "tasks.create"], "permission_group_ids": []},
            format="json",
        )
        assert patch.status_code == status.HTTP_200_OK, patch.data
        assert patch.data["name"] == "Senior Tour Guide"
        assert set(patch.data["permissions"]) == {"tasks.view", "tasks.create"}

        research = client.post(
            f"/api/workspaces/{workspace.slug}/rbac/company-types/apply/",
            {"template_id": "research-centre"},
            format="json",
        )
        assert research.status_code == status.HTTP_200_OK
        assert Role.objects.filter(workspace=workspace, name="Research Director").exists()
        assert Role.objects.filter(workspace=workspace, name="Project Coordinator and Office Coordinator").exists()
        assert not Role.objects.filter(workspace=workspace, name="Tour Guide").exists()

    def test_company_type_permissions_and_validation(self, workspace, create_user):
        admin = client_for(create_user)
        invalid = admin.post(
            f"/api/workspaces/{workspace.slug}/rbac/company-types/apply/",
            {"template_id": "does-not-exist"},
            format="json",
        )
        assert invalid.status_code == status.HTTP_400_BAD_REQUEST

        member = make_member(workspace)
        denied = client_for(member).post(
            f"/api/workspaces/{workspace.slug}/rbac/company-types/apply/",
            {"template_id": "cleaning-company"},
            format="json",
        )
        assert denied.status_code == status.HTTP_403_FORBIDDEN
