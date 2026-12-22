# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
A changed display name cannot contain a URL, while a plain handle such as ``first.last`` is accepted
and an unchanged name always saves. Invitation emails name the inviter by the first of first name and
display name that has no URL, or else by email address. Line breaks in a name become spaces.
"""

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from plane.authentication.adapter.base import Adapter
from plane.bgtasks.project_add_user_email_task import project_add_user_email
from plane.bgtasks.project_invitation_task import project_invitation
from plane.bgtasks.user_activation_email_task import user_activation_email
from plane.bgtasks.user_deactivation_email_task import user_deactivation_email
from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.db.models import Project, ProjectMember, ProjectMemberInvite, User, WorkspaceMemberInvite
from plane.license.models import Instance
from plane.tests.factories import UserFactory

USER_URL = "/api/users/me/"
INVITEE = "invitee@plane.so"
SITE = "http://testserver"


def _set_names(user, first_name, display_name):
    # Set on the authenticated object itself: the endpoint saves request.user
    user.first_name = first_name
    user.display_name = display_name
    user.save()


@pytest.mark.contract
@pytest.mark.django_db
class TestDisplayNameUpdate:
    @pytest.mark.parametrize(
        "value",
        ["Verify at docs.example", "https://docs.example/page", "http://docs.example", "www.docs.example/page"],
    )
    def test_patch_refuses_new_name_with_url(self, session_client, create_user, value):
        _set_names(create_user, "Jane", "jane")

        response = session_client.patch(USER_URL, {"display_name": value}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "display_name" in response.json()
        create_user.refresh_from_db()
        assert create_user.display_name == "jane"

    @pytest.mark.parametrize("value", ["john.doe", "john.doe-123", "李明.dev", "Jane Doe"])
    def test_patch_accepts_handles_and_plain_names(self, session_client, create_user, value):
        response = session_client.patch(USER_URL, {"display_name": value}, format="json")

        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.display_name == value

    @pytest.mark.parametrize("stored", ["john.doe", "Verify at docs.example", " Verify at docs.example ", " jane "])
    def test_patch_with_unchanged_name_saves_other_fields(self, session_client, create_user, stored):
        """The web profile form sends ``display_name`` with every save."""
        _set_names(create_user, "Jane", stored)

        response = session_client.patch(USER_URL, {"display_name": stored, "first_name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.first_name == "Renamed"
        assert create_user.display_name == stored


@pytest.mark.contract
@pytest.mark.django_db
class TestInvitationInviterName:
    def _workspace_email(self, workspace, inviter):
        WorkspaceMemberInvite.objects.create(workspace=workspace, email=INVITEE, token="workspace-token", role=15)
        workspace_invitation(INVITEE, workspace.id, "workspace-token", SITE, inviter.email)

    def _project_email(self, workspace, inviter):
        project = Project.objects.create(name="Test Project", identifier="TP", workspace=workspace)
        ProjectMemberInvite.objects.create(
            workspace=workspace, project=project, email=INVITEE, token="project-token", role=15
        )
        project_invitation(INVITEE, project.id, "project-token", SITE, inviter.email)

    def _project_addition_email(self, workspace, inviter):
        project = Project.objects.create(name="Test Project", identifier="TP", workspace=workspace)
        member = ProjectMember.objects.create(project=project, member=UserFactory(username="added-member"), role=15)
        project_add_user_email(SITE, member.id, inviter.id)

    @pytest.fixture(params=["_workspace_email", "_project_email", "_project_addition_email"])
    def send(self, request, workspace, create_user):
        def _send():
            getattr(self, request.param)(workspace, create_user)
            assert len(mail.outbox) == 1
            message = mail.outbox[0]
            parts = [message.body, message.alternatives[0][0]]
            # The project addition email has a fixed subject
            return parts if request.param == "_project_addition_email" else [message.subject, *parts]

        return _send

    @pytest.mark.parametrize(
        "first_name,display_name",
        [("", "docs.example"), ("", "Verify at docs.example"), ("Verify at docs.example", "docs.example")],
    )
    def test_stored_names_with_url_are_not_used(self, send, create_user, first_name, display_name):
        _set_names(create_user, first_name, display_name)

        parts = send()

        for part in parts:
            assert "docs.example" not in part
            assert create_user.email in part

    @pytest.mark.parametrize(
        "first_name,display_name,expected",
        [("Jane", "docs.example", "Jane"), ("", "jane-doe", "jane-doe"), ("docs.example", "jane-doe", "jane-doe")],
    )
    def test_first_name_without_url_is_used(self, send, create_user, first_name, display_name, expected):
        _set_names(create_user, first_name, display_name)

        parts = send()

        for part in parts:
            assert expected in part
            assert "docs.example" not in part

    @pytest.mark.parametrize(
        "first_name,display_name",
        [("Jane\nDoe", "jd"), ("Jane\r\nDoe", "jd"), ("docs.example", "Jane\nDoe"), (" \n", "Jane Doe")],
    )
    def test_line_breaks_become_spaces(self, send, create_user, first_name, display_name):
        _set_names(create_user, first_name, display_name)

        for part in send():
            assert "Jane Doe" in part

    def test_project_invitation_email_is_not_stored(self, workspace, create_user):
        self._project_email(workspace, create_user)

        assert len(mail.outbox) == 1
        assert ProjectMemberInvite.objects.get(token="project-token").message is None

    @pytest.mark.parametrize("task", [user_activation_email, user_deactivation_email])
    def test_line_breaks_become_spaces_in_account_emails(self, create_user, task):
        _set_names(create_user, "Jane\nDoe", "jd")

        task(SITE, create_user.id)

        assert len(mail.outbox) == 1
        assert mail.outbox[0].subject.startswith("Jane Doe has been ")


@pytest.mark.contract
@pytest.mark.django_db
class TestServerSetDisplayName:
    """Sign-up and provider sync derive the display name from the email address, outside the profile update rule."""

    EMAIL = "www.docs.example@plane.so"
    DISPLAY_NAME = "www.docs.example"

    @pytest.fixture(autouse=True)
    def _reset_auth_throttle(self):
        cache.delete_pattern("throttle_authentication_*")
        yield
        cache.delete_pattern("throttle_authentication_*")

    def test_sign_up_and_onboarding_save(self):
        Instance.objects.create(
            instance_name="Test Instance",
            instance_id="display-name-instance",
            current_version="1.0.0",
            domain=SITE,
            last_checked_at=timezone.now(),
            is_setup_done=True,
        )
        client = Client(HTTP_USER_AGENT="Mozilla/5.0")

        response = client.post(reverse("sign-up"), {"email": self.EMAIL, "password": "a-Much-Stronger-Pass-2024!"})

        assert "error_code" not in response.url
        assert User.objects.get(email=self.EMAIL).display_name == self.DISPLAY_NAME

        # The onboarding profile step sends the names and the avatar, without display_name
        response = client.patch(
            USER_URL, {"first_name": "Jane", "last_name": "Doe", "avatar_url": ""}, content_type="application/json"
        )

        assert response.status_code == status.HTTP_200_OK
        user = User.objects.get(email=self.EMAIL)
        assert (user.first_name, user.display_name) == ("Jane", self.DISPLAY_NAME)

    def test_provider_sync_saves(self):
        user = User.objects.create(email=self.EMAIL, username="provider-user", display_name="jane")
        adapter = Adapter(request=None, provider="github")
        adapter.user_data = {"email": self.EMAIL, "user": {"first_name": "Jane", "last_name": "Doe", "avatar": ""}}

        adapter.sync_user_data(user)

        user.refresh_from_db()
        assert user.display_name == self.DISPLAY_NAME
