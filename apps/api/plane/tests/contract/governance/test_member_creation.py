import base64
from datetime import datetime, timedelta, timezone as dt_timezone
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Profile, User, WorkspaceMember
from plane.license.models import Instance
from plane.rbac.bootstrap import assign_role
from plane.rbac.models import MemberCredential, Role, RoleAssignment


def make_member(workspace, role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}", first_name="Member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient(HTTP_USER_AGENT="pytest-agent")
    client.force_authenticate(user=user)
    return client


def ensure_instance():
    instance = Instance.objects.first()
    if instance is None:
        from django.utils import timezone

        instance = Instance.objects.create(
            instance_name="Test",
            instance_id="test-instance",
            current_version="1.5.2",
            latest_version="1.5.2",
            last_checked_at=timezone.now(),
            is_setup_done=True,
        )
    else:
        instance.is_setup_done = True
        instance.save(update_fields=["is_setup_done"])
    return instance


@pytest.fixture(autouse=True)
def _clear_auth_throttle_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.mark.contract
@pytest.mark.django_db
class TestMemberCreation:
    def test_create_member_generates_account_temp_password_and_pdf(self, workspace, create_user):
        client = client_for(create_user)
        role = Role.objects.get(workspace=workspace, name="Research Assistance")
        response = client.post(
            f"/api/workspaces/{workspace.slug}/rbac/members/create/",
            {"email": "new.member@example.org", "role_id": str(role.id), "member_type": "member"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        data = response.data
        temp_password = data["temporary_password"]
        assert len(temp_password) >= 12
        assert data["member_type"] == "member"
        assert data["account_created"] is True

        user = User.objects.get(email="new.member@example.org")
        assert user.check_password(temp_password)
        assert not user.is_password_autoset
        workspace_member = WorkspaceMember.objects.get(workspace=workspace, member=user)
        assert workspace_member.role == 15
        assert workspace_member.company_role == role.name
        assignment = RoleAssignment.objects.get(workspace=workspace, user=user, is_active=True)
        assert assignment.role_id == role.id
        profile = Profile.objects.get(user=user)
        assert profile.is_onboarded is True
        assert str(profile.last_workspace_id) == str(workspace.id)

        credential = MemberCredential.objects.get(workspace=workspace, user=user)
        assert credential.must_change_password is True
        expires = credential.expires_at
        now = datetime.now(dt_timezone.utc)
        assert now < expires <= now + timedelta(hours=24, minutes=1)

        pdf_bytes = base64.b64decode(data["credential_pdf_base64"])
        assert pdf_bytes.startswith(b"%PDF-1.4")
        assert b"Taskika Account Invitation" in pdf_bytes
        assert b"new.member@example.org" in pdf_bytes
        assert temp_password.encode("ascii") in pdf_bytes
        assert b"24 hours" in pdf_bytes
        assert data["credential_pdf_filename"] == "taskika-credentials-new.member-at-example.org.pdf"

    def test_create_member_validation_and_permissions(self, workspace, create_user):
        admin = client_for(create_user)
        role = Role.objects.get(workspace=workspace, name="Researchers")
        url = f"/api/workspaces/{workspace.slug}/rbac/members/create/"

        invalid_email = admin.post(url, {"email": "not-an-email", "role_id": str(role.id), "member_type": "member"}, format="json")
        assert invalid_email.status_code == status.HTTP_400_BAD_REQUEST

        invalid_type = admin.post(
            url, {"email": "someone@example.org", "role_id": str(role.id), "member_type": "owner"}, format="json"
        )
        assert invalid_type.status_code == status.HTTP_400_BAD_REQUEST

        invalid_role = admin.post(
            url, {"email": "someone@example.org", "role_id": str(uuid4()), "member_type": "member"}, format="json"
        )
        assert invalid_role.status_code == status.HTTP_400_BAD_REQUEST

        ok = admin.post(url, {"email": "admin.new@example.org", "role_id": str(role.id), "member_type": "admin"}, format="json")
        assert ok.status_code == status.HTTP_201_CREATED, ok.data
        assert WorkspaceMember.objects.get(workspace=workspace, member__email="admin.new@example.org").role == 20

        duplicate = admin.post(
            url, {"email": "admin.new@example.org", "role_id": str(role.id), "member_type": "member"}, format="json"
        )
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST

        member = make_member(workspace)
        denied = client_for(member).post(
            url, {"email": "denied@example.org", "role_id": str(role.id), "member_type": "member"}, format="json"
        )
        assert denied.status_code == status.HTTP_403_FORBIDDEN

    def test_sign_in_forces_temporary_password_change_and_expires(self, workspace, create_user):
        ensure_instance()
        role = Role.objects.get(workspace=workspace, name="Research Assistance")
        admin = client_for(create_user)
        create_response = admin.post(
            f"/api/workspaces/{workspace.slug}/rbac/members/create/",
            {"email": "invited@example.org", "role_id": str(role.id), "member_type": "member"},
            format="json",
        )
        assert create_response.status_code == status.HTTP_201_CREATED, create_response.data
        temp_password = create_response.data["temporary_password"]
        user = User.objects.get(email="invited@example.org")

        client = APIClient(HTTP_USER_AGENT="pytest-agent")
        sign_in = client.post("/auth/sign-in/", {"email": "invited@example.org", "password": temp_password})
        assert sign_in.status_code == 302
        assert "accounts/change-password" in sign_in["Location"]

        # Middleware blocks APIs while the temporary password is pending.
        blocked = client.get(f"/api/workspaces/{workspace.slug}/directory/")
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["error_code"] == 5196

        new_password = "Qz7!mK2#vR9@xT4"
        change = client.post(
            "/auth/change-password/",
            {"old_password": temp_password, "new_password": new_password},
            format="json",
        )
        assert change.status_code == status.HTTP_200_OK, change.data
        credential = MemberCredential.objects.get(workspace=workspace, user=user)
        assert credential.must_change_password is False
        assert credential.password_changed_at is not None
        user.refresh_from_db()
        assert user.check_password(new_password)

        # After changing the password the API is available and the temporary password is rejected.
        allowed = client.get(f"/api/workspaces/{workspace.slug}/directory/")
        assert allowed.status_code == status.HTTP_200_OK

        fresh_client = APIClient(HTTP_USER_AGENT="pytest-agent")
        old_sign_in = fresh_client.post("/auth/sign-in/", {"email": "invited@example.org", "password": temp_password})
        assert old_sign_in.status_code == 302
        assert "error_code=5065" in old_sign_in["Location"]

        new_sign_in = fresh_client.post("/auth/sign-in/", {"email": "invited@example.org", "password": new_password})
        assert new_sign_in.status_code == 302
        assert "accounts/change-password" not in new_sign_in["Location"]

    def test_expired_temporary_password_is_rejected(self, workspace, create_user):
        ensure_instance()
        role = Role.objects.get(workspace=workspace, name="Researchers")
        admin = client_for(create_user)
        create_response = admin.post(
            f"/api/workspaces/{workspace.slug}/rbac/members/create/",
            {"email": "expired@example.org", "role_id": str(role.id), "member_type": "guest"},
            format="json",
        )
        assert create_response.status_code == status.HTTP_201_CREATED
        temp_password = create_response.data["temporary_password"]
        user = User.objects.get(email="expired@example.org")
        MemberCredential.objects.filter(user=user).update(
            expires_at=datetime.now(dt_timezone.utc) - timedelta(minutes=1)
        )

        client = APIClient(HTTP_USER_AGENT="pytest-agent")
        sign_in = client.post("/auth/sign-in/", {"email": "expired@example.org", "password": temp_password})
        assert sign_in.status_code == 302
        assert "error_code=5195" in sign_in["Location"]
        assert "TEMPORARY_PASSWORD_EXPIRED" in sign_in["Location"]
