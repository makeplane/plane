# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Invitations addressed to an account's email can be listed and accepted without
the emailed invite token only once that email is verified. The emailed token
still admits the matching account into the workspace it was issued for.

An instance without SMTP cannot verify an email, so there the invitee joins
with the invite link the admin shares; the email match alone never claims it.
"""

import pytest
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from plane.authentication.utils.redirection_path import get_redirection_path
from plane.authentication.utils.workspace_project_join import process_workspace_project_invitations
from plane.authentication.views.app.password_management import generate_password_token
from plane.db.models import Profile, Project, ProjectMember, ProjectMemberInvite, WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory

INVITEE_EMAIL = "invitee@plane.so"


@pytest.fixture
def invite(workspace):
    return WorkspaceMemberInvite.objects.create(workspace=workspace, email=INVITEE_EMAIL, token="invite-token", role=15)


@pytest.fixture
def smtp(monkeypatch):
    """Set whether the instance has SMTP configured, which is read from EMAIL_HOST."""

    def _set(configured):
        if configured:
            monkeypatch.setenv("EMAIL_HOST", "smtp.plane.so")
        else:
            monkeypatch.delenv("EMAIL_HOST", raising=False)

    return _set


def _invitee(is_email_verified, email=INVITEE_EMAIL):
    user = UserFactory(email=email, is_email_verified=is_email_verified)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def _is_member(workspace, user):
    return WorkspaceMember.objects.filter(workspace=workspace, member=user, is_active=True).exists()


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceInvitationVerifiedEmail:
    def test_unverified_account_cannot_list_or_accept(self, workspace, invite, smtp):
        smtp(True)
        user, client = _invitee(is_email_verified=False)
        url = reverse("user-workspace-invitations")

        list_response = client.get(url)
        accept_response = client.post(url, {"invitations": [str(invite.id)]}, format="json")

        assert list_response.status_code == status.HTTP_200_OK
        assert list_response.data == []
        assert accept_response.status_code == status.HTTP_403_FORBIDDEN
        assert not _is_member(workspace, user)
        assert WorkspaceMemberInvite.objects.filter(pk=invite.pk).exists()

    def test_unverified_account_cannot_list_or_accept_without_smtp(self, workspace, invite, smtp):
        smtp(False)
        user, client = _invitee(is_email_verified=False)
        url = reverse("user-workspace-invitations")

        list_response = client.get(url)
        accept_response = client.post(url, {"invitations": [str(invite.id)]}, format="json")

        assert list_response.data == []
        assert accept_response.status_code == status.HTTP_403_FORBIDDEN
        assert not _is_member(workspace, user)

    @pytest.mark.parametrize("smtp_configured", [True, False])
    def test_verified_account_can_list_and_accept(self, workspace, invite, smtp, smtp_configured):
        smtp(smtp_configured)
        user, client = _invitee(is_email_verified=True)
        url = reverse("user-workspace-invitations")

        list_response = client.get(url)
        accept_response = client.post(url, {"invitations": [str(invite.id)]}, format="json")

        assert [str(item["id"]) for item in list_response.data] == [str(invite.id)]
        assert accept_response.status_code == status.HTTP_204_NO_CONTENT
        assert _is_member(workspace, user)

    @pytest.mark.parametrize("smtp_configured", [True, False])
    def test_emailed_token_admits_unverified_account_and_leaves_it_unverified(
        self, workspace, invite, smtp, smtp_configured
    ):
        smtp(smtp_configured)
        user, client = _invitee(is_email_verified=False)
        url = reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": invite.id})

        response = client.post(url, {"accepted": True, "token": invite.token}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert _is_member(workspace, user)
        user.refresh_from_db()
        assert user.is_email_verified is False

    def test_accepted_invites_are_applied_on_sign_in_only_for_a_verified_email(self, workspace, invite, smtp):
        smtp(True)
        WorkspaceMemberInvite.objects.filter(pk=invite.pk).update(accepted=True)
        user, _ = _invitee(is_email_verified=False)

        process_workspace_project_invitations(user=user)
        assert not _is_member(workspace, user)

        user.is_email_verified = True
        process_workspace_project_invitations(user=user)
        assert _is_member(workspace, user)

    def test_accepted_invites_are_not_applied_on_sign_in_for_an_unverified_email_without_smtp(
        self, workspace, invite, smtp
    ):
        smtp(False)
        WorkspaceMemberInvite.objects.filter(pk=invite.pk).update(accepted=True)
        user, _ = _invitee(is_email_verified=False)

        process_workspace_project_invitations(user=user)

        assert not _is_member(workspace, user)

    def test_accepted_project_invite_is_applied_on_sign_in(self, workspace):
        # ProjectJoinEndpoint keeps the invite row after it is accepted, so the next sign-in meets it
        project = Project.objects.create(name="Invited", identifier="INV", workspace=workspace)
        ProjectMemberInvite.objects.create(
            project=project, email=INVITEE_EMAIL, token="project-token", role=15, accepted=True
        )
        user, _ = _invitee(is_email_verified=True)

        process_workspace_project_invitations(user=user)

        assert ProjectMember.objects.filter(project=project, member=user, role=15).exists()
        assert not ProjectMemberInvite.objects.filter(email=INVITEE_EMAIL).exists()

    @pytest.mark.parametrize("url_name", ["forgot-password", "space-forgot-password"])
    def test_completed_password_reset_marks_email_verified(self, url_name):
        user, _ = _invitee(is_email_verified=False)
        uidb64, token = generate_password_token(user=user)
        url = reverse(url_name, kwargs={"uidb64": uidb64, "token": token})

        response = Client().post(url, {"password": "a-Much-Stronger-Pass-2024!"})

        assert response.status_code == 302
        assert "error_code" not in response.url
        user.refresh_from_db()
        assert user.is_email_verified is True


@pytest.mark.contract
@pytest.mark.django_db
class TestMixedCaseInvites:
    # The public API stores the invite as typed; the account's email is lowercase
    MIXED = "Mixed.Invitee@plane.so"
    LOWER = "mixed.invitee@plane.so"

    def test_mixed_case_invite_is_listed_and_accepted_by_the_invitee(self, workspace, smtp):
        smtp(True)
        invite = WorkspaceMemberInvite.objects.create(workspace=workspace, email=self.MIXED, token="t", role=15)
        user, client = _invitee(is_email_verified=True, email=self.LOWER)
        url = reverse("user-workspace-invitations")

        list_response = client.get(url)
        accept_response = client.post(url, {"invitations": [str(invite.id)]}, format="json")

        assert [str(item["id"]) for item in list_response.data] == [str(invite.id)]
        assert accept_response.status_code == status.HTTP_204_NO_CONTENT
        assert _is_member(workspace, user)

    def test_mixed_case_accepted_invites_are_applied_on_sign_in(self, workspace, smtp):
        smtp(True)
        WorkspaceMemberInvite.objects.create(workspace=workspace, email=self.MIXED, token="t", role=15, accepted=True)
        project = Project.objects.create(name="Mixed", identifier="MIX", workspace=workspace)
        ProjectMemberInvite.objects.create(project=project, email=self.MIXED, token="p", role=15, accepted=True)
        user, _ = _invitee(is_email_verified=True, email=self.LOWER)

        process_workspace_project_invitations(user=user)

        assert _is_member(workspace, user)
        assert ProjectMember.objects.filter(project=project, member=user, role=15).exists()

    def test_redirection_sends_a_mixed_case_invitee_to_the_invitations(self, workspace, smtp):
        smtp(True)
        WorkspaceMemberInvite.objects.create(workspace=workspace, email=self.MIXED, token="t", role=15)
        user, _ = _invitee(is_email_verified=True, email=self.LOWER)
        Profile.objects.update_or_create(user=user, defaults={"is_onboarded": True})

        assert get_redirection_path(user) == "invitations"

    def test_mixed_case_invite_admits_no_other_address(self, workspace, smtp):
        smtp(True)
        invite = WorkspaceMemberInvite.objects.create(
            workspace=workspace, email=self.MIXED, token="t", role=15, accepted=True
        )
        other, client = _invitee(is_email_verified=True, email="other@plane.so")
        lookalike, _ = _invitee(is_email_verified=True, email="mixed.invitee2@plane.so")
        url = reverse("user-workspace-invitations")

        assert client.get(url).data == []
        client.post(url, {"invitations": [str(invite.id)]}, format="json")
        process_workspace_project_invitations(user=other)
        process_workspace_project_invitations(user=lookalike)

        assert not _is_member(workspace, other)
        assert not _is_member(workspace, lookalike)
