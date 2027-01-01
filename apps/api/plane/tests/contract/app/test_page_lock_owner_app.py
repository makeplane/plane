# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Only the page owner or a project admin can lock, unlock, archive or restore a page.

Any project member could lock any public page, which rejects every edit until an owner or admin
unlocks it (unlock is limited to them).

A workspace admin who is an active member of the project counts as a project admin for these four
actions, as in ``allow_permission``, and for no other page route.
"""

from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Page, PageVersion, Project, ProjectMember, ProjectPage, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Pages", identifier="PG", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def member_client(workspace, project, workspace_role=15, project_role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"m-{unique}@plane.so", username=f"m_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=workspace_role)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=project_role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def make_page(workspace, project, owner, access=Page.PUBLIC_ACCESS):
    page = Page.objects.create(workspace=workspace, owned_by=owner, access=access, name="P")
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def lock_url(workspace, project, page):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/lock/"


@pytest.mark.contract
class TestPageLockOwner:
    def test_member_cannot_lock_someone_elses_page(self, workspace, project, create_user):
        page = make_page(workspace, project, create_user)
        client, _ = member_client(workspace, project)

        response = client.post(lock_url(workspace, project, page))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        page.refresh_from_db()
        assert page.is_locked is False

    def test_owner_can_lock(self, workspace, project):
        client, user = member_client(workspace, project)
        page = make_page(workspace, project, user)

        assert client.post(lock_url(workspace, project, page)).status_code == status.HTTP_204_NO_CONTENT
        page.refresh_from_db()
        assert page.is_locked is True

    def test_admin_can_lock_someone_elses_page(self, session_client, workspace, project, create_user):
        client, user = member_client(workspace, project)
        page = make_page(workspace, project, user)

        assert session_client.post(lock_url(workspace, project, page)).status_code == status.HTTP_204_NO_CONTENT


# action: (method, route, page state before the call); an action that goes through changes that state
ACTIONS = {
    "lock": ("post", "lock", {"is_locked": False}),
    "unlock": ("delete", "lock", {"is_locked": True}),
    "archive": ("post", "archive", {"archived_at": None}),
    "unarchive": ("delete", "archive", {"archived_at": timezone.now().date()}),
}
DONE = {"lock": (204, True), "unlock": (204, True), "archive": (200, True), "unarchive": (204, True)}
FORBIDDEN = {action: (403, False) for action in ACTIONS}
# A project member passes the permission class on POST and is refused in the view
MEMBER_REFUSED = {"lock": (400, False), "unlock": (403, False), "archive": (400, False), "unarchive": (403, False)}


def run_actions(client, workspace, project, page):
    """What each action answers, and whether it changed the page."""
    answers = {}
    for action, (method, route, before) in ACTIONS.items():
        Page.objects.filter(pk=page.pk).update(**before)
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/{route}/"
        response = getattr(client, method)(url)
        answers[action] = (response.status_code, not Page.objects.filter(pk=page.pk, **before).exists())
    return answers


@pytest.mark.contract
class TestWorkspaceAdminPageActions:
    """create_user, a project admin, owns the pages; the caller is somebody else."""

    @pytest.fixture
    def page(self, workspace, project, create_user):
        return make_page(workspace, project, create_user)

    def test_workspace_admin_with_member_project_role_is_allowed(self, workspace, project, page):
        client, _ = member_client(workspace, project, workspace_role=20)

        assert run_actions(client, workspace, project, page) == DONE

    @pytest.mark.parametrize(("guest_view_all_features", "expected"), [(True, DONE), (False, FORBIDDEN)])
    def test_workspace_admin_with_guest_project_role_needs_to_see_the_page(
        self, workspace, project, page, guest_view_all_features, expected
    ):
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=guest_view_all_features)
        client, _ = member_client(workspace, project, workspace_role=20, project_role=5)

        assert run_actions(client, workspace, project, page) == expected

    def test_project_admin_is_allowed(self, workspace, project, page):
        client, _ = member_client(workspace, project, project_role=20)

        assert run_actions(client, workspace, project, page) == DONE

    def test_owner_is_allowed(self, workspace, project):
        client, user = member_client(workspace, project)

        assert run_actions(client, workspace, project, make_page(workspace, project, user)) == DONE

    def test_plain_member_is_refused(self, workspace, project, page):
        client, _ = member_client(workspace, project)

        assert run_actions(client, workspace, project, page) == MEMBER_REFUSED

    @pytest.mark.parametrize("guest_view_all_features", [True, False])
    def test_guest_is_refused(self, workspace, project, page, guest_view_all_features):
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=guest_view_all_features)
        client, _ = member_client(workspace, project, workspace_role=5, project_role=5)

        assert run_actions(client, workspace, project, page) == FORBIDDEN

    @pytest.mark.parametrize("project_role", [20, 15])
    @pytest.mark.parametrize("membership", ["inactive", "none"])
    def test_workspace_admin_outside_the_project_is_refused(self, workspace, project, page, project_role, membership):
        client, user = member_client(workspace, project, workspace_role=20, project_role=project_role)
        memberships = ProjectMember.objects.filter(project=project, member=user)
        if membership == "inactive":
            memberships.update(is_active=False)
        else:
            memberships.delete()

        assert run_actions(client, workspace, project, page) == FORBIDDEN

    def test_admin_of_another_project_is_refused(self, workspace, page):
        # unlock and unarchive leave tying the page to the project in the URL to ProjectPagePermission
        other = Project.objects.create(name="Other", identifier="OT", workspace=workspace)
        client, _ = member_client(workspace, other, workspace_role=20, project_role=20)

        assert run_actions(client, workspace, other, page) == FORBIDDEN

    def test_former_workspace_admin_is_refused(self, workspace, project, page):
        client, user = member_client(workspace, project, workspace_role=20)
        WorkspaceMember.objects.filter(workspace=workspace, member=user).update(is_active=False)

        assert run_actions(client, workspace, project, page) == MEMBER_REFUSED

    def test_workspace_admin_still_cannot_delete_the_page(self, workspace, project, page):
        client, _ = member_client(workspace, project, workspace_role=20)
        Page.objects.filter(pk=page.pk).update(archived_at=timezone.now())

        response = client.delete(page_urls(workspace, project, page)["page"])

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert Page.objects.filter(pk=page.pk).exists()

    @pytest.mark.parametrize("project_role", [20, 15, 5])
    def test_private_page_stays_closed_on_every_route(self, workspace, project, create_user, project_role):
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)
        page = make_page(workspace, project, create_user, access=Page.PRIVATE_ACCESS)
        client, _ = member_client(workspace, project, workspace_role=20, project_role=project_role)

        assert run_actions(client, workspace, project, page) == FORBIDDEN
        assert set(call_other_routes(client, workspace, project, page).values()) == {403}

    def test_other_page_routes_do_not_count_the_workspace_role(self, workspace, project, page):
        # The stored Guest role gives read access only; a project admin gets 2xx on all of these
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)
        client, _ = member_client(workspace, project, workspace_role=20, project_role=5)

        assert call_other_routes(client, workspace, project, page) == {
            ("get", "page"): 200,
            ("patch", "page"): 403,
            ("delete", "page"): 403,
            ("post", "access"): 403,
            ("get", "description"): 200,
            ("patch", "description"): 403,
            ("get", "versions"): 200,
            ("get", "version"): 200,
            ("post", "duplicate"): 403,
        }


def page_urls(workspace, project, page):
    base = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/"
    version = PageVersion.objects.create(workspace=workspace, page=page, owned_by=page.owned_by)
    return {
        "page": base,
        "access": f"{base}access/",
        "description": f"{base}description/",
        "versions": f"{base}versions/",
        "version": f"{base}versions/{version.id}/",
        "duplicate": f"{base}duplicate/",
    }


def call_other_routes(client, workspace, project, page):
    """Status of every page-scoped ProjectPagePermission route other than the four actions."""
    urls = page_urls(workspace, project, page)
    calls = [
        ("get", "page"),
        ("patch", "page"),
        ("delete", "page"),
        ("post", "access"),
        ("get", "description"),
        ("patch", "description"),
        ("get", "versions"),
        ("get", "version"),
        ("post", "duplicate"),
    ]
    return {(method, route): getattr(client, method)(urls[route]).status_code for method, route in calls}
