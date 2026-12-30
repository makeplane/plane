# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deactivating an account is refused while it would leave other people in a workspace or project without an admin."""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Profile, Project, ProjectMember, User, WorkspaceMember

URL = "/api/users/me/"
ADMIN, MEMBER = 20, 15


@pytest.fixture(autouse=True)
def _no_email(db):
    with mock.patch("plane.app.views.user.base.user_deactivation_email"):
        yield


@pytest.fixture
def user(create_user, workspace):
    """The signed-in user, an admin of the workspace."""
    Profile.objects.get_or_create(user=create_user)
    WorkspaceMember.objects.update_or_create(workspace=workspace, member=create_user, defaults={"role": ADMIN})
    return create_user


@pytest.fixture
def project(user, workspace):
    """A project with the signed-in user as its admin."""
    project = Project.objects.create(name="Project", identifier="PROJ", workspace=workspace)
    ProjectMember.objects.create(project=project, member=user, role=ADMIN)
    return project


def add_person(workspace, workspace_role, project=None, project_role=None, is_active=True, is_bot=False):
    uid = uuid4().hex[:8]
    person = User.objects.create(email=f"{uid}@plane.so", username=uid, is_bot=is_bot)
    WorkspaceMember.objects.create(workspace=workspace, member=person, role=workspace_role, is_active=is_active)
    if project:
        ProjectMember.objects.create(project=project, member=person, role=project_role, is_active=is_active)
    return person


def assert_deactivated(response, user):
    assert response.status_code == status.HTTP_204_NO_CONTENT
    user.refresh_from_db()
    assert user.is_active is False
    assert not WorkspaceMember.objects.filter(member=user, is_active=True).exists()
    assert not ProjectMember.objects.filter(member=user, is_active=True).exists()


def assert_refused(response, user, where):
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["error"] == f"You cannot deactivate account as you are the only admin in some {where}."
    user.refresh_from_db()
    assert user.is_active is True
    assert not WorkspaceMember.objects.filter(member=user, is_active=False).exists()
    assert not ProjectMember.objects.filter(member=user, is_active=False).exists()


@pytest.mark.contract
@pytest.mark.django_db
class TestUserDeactivation:
    def test_refused_for_the_only_workspace_admin(self, session_client, user, workspace):
        add_person(workspace, MEMBER)

        assert_refused(session_client.delete(URL), user, "workspaces")

    def test_refused_for_the_only_project_admin(self, session_client, user, workspace, project):
        add_person(workspace, ADMIN, project, MEMBER)

        assert_refused(session_client.delete(URL), user, "projects")

    @pytest.mark.parametrize("person", [{"is_active": False}, {"is_bot": True}])
    def test_a_removed_or_bot_admin_does_not_count_as_another_admin(self, session_client, user, workspace, person):
        add_person(workspace, MEMBER)
        add_person(workspace, ADMIN, **person)

        assert_refused(session_client.delete(URL), user, "workspaces")

    def test_allowed_with_another_admin(self, session_client, user, workspace, project):
        add_person(workspace, ADMIN, project, ADMIN)

        assert_deactivated(session_client.delete(URL), user)

    def test_allowed_when_nobody_else_is_left(self, session_client, user, workspace, project):
        add_person(workspace, MEMBER, project, MEMBER, is_active=False)
        add_person(workspace, MEMBER, project, MEMBER, is_bot=True)

        assert_deactivated(session_client.delete(URL), user)

    def test_allowed_for_someone_who_is_not_an_admin(self, session_client, user, workspace, project):
        WorkspaceMember.objects.filter(member=user).update(role=MEMBER)
        ProjectMember.objects.filter(member=user).update(role=MEMBER)
        add_person(workspace, MEMBER, project, MEMBER)

        assert_deactivated(session_client.delete(URL), user)

    @pytest.mark.parametrize("deleted", ["project", "workspace"])
    def test_a_deleted_project_or_workspace_does_not_block(self, session_client, user, workspace, project, deleted):
        # Only the parent is marked as deleted, as it is until the background task removes the memberships
        role = ADMIN if deleted == "project" else MEMBER
        add_person(workspace, role, project, MEMBER)
        parent = project if deleted == "project" else workspace
        type(parent).objects.filter(pk=parent.pk).update(deleted_at=timezone.now())

        assert_deactivated(session_client.delete(URL), user)
