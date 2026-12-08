# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Contract tests for the page tree (EI-60).

Child pages used to be invisible to the project pages endpoints (create with a
parent returned 500, retrieving a child 404), and the parent field was not
validated, so a page could be nested under a page of another project, someone
else's private page, or its own descendant. These tests pin the tree rules:
no cycles, no cross-project or hidden parents, private pages stay hidden, and
archiving or deleting a parent never drops its subpages.
"""

from unittest import mock

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.deletion_task import soft_delete_related_objects
from plane.db.models import Page, Project, ProjectMember, ProjectPage, WorkspaceMember
from plane.tests.factories import UserFactory


@pytest.fixture(autouse=True)
def _no_background_tasks():
    # Celery has no broker in tests; run the soft-delete cascade inline so the
    # delete test exercises it for real.
    with (
        mock.patch("plane.app.views.page.base.page_transaction"),
        mock.patch("plane.app.views.page.base.recent_visited_task"),
        mock.patch(
            "plane.db.mixins.soft_delete_related_objects.delay",
            side_effect=soft_delete_related_objects,
        ),
    ):
        yield


def _project(workspace, identifier, *members):
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace)
    for member, role in members:
        ProjectMember.objects.create(workspace=workspace, project=project, member=member, role=role, is_active=True)
    return project


def _page(workspace, project, owner, name, parent=None, access=Page.PUBLIC_ACCESS):
    page = Page.objects.create(workspace=workspace, owned_by=owner, access=access, name=name, parent=parent)
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def _pages_url(workspace, project, page=None, suffix=""):
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/"
    if page is not None:
        url += f"{page.id}/"
    return url + suffix


@pytest.fixture
def other_user(db, workspace):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def other_client(other_user):
    client = APIClient()
    client.force_authenticate(user=other_user)
    return client


@pytest.fixture
def project(workspace, create_user, other_user):
    return _project(workspace, "TREE", (create_user, 20), (other_user, 15))


@pytest.fixture
def tree(workspace, project, create_user):
    """root -> child -> grandchild, plus an unrelated sibling root."""
    root = _page(workspace, project, create_user, "root")
    child = _page(workspace, project, create_user, "child", parent=root)
    grandchild = _page(workspace, project, create_user, "grandchild", parent=child)
    sibling = _page(workspace, project, create_user, "sibling")
    return root, child, grandchild, sibling


@pytest.mark.contract
@pytest.mark.django_db
class TestSubpageVisibility:
    def test_create_subpage(self, session_client, workspace, project, tree):
        root = tree[0]

        response = session_client.post(_pages_url(workspace, project), {"name": "new", "parent": str(root.id)})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["parent"] == str(root.id)

    def test_retrieve_child_page(self, session_client, workspace, project, tree):
        child = tree[1]

        response = session_client.get(_pages_url(workspace, project, child), {"track_visit": "false"})

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["parent"] == str(tree[0].id)

    def test_list_includes_child_pages_with_parent(self, session_client, workspace, project, tree):
        root, child, grandchild, sibling = tree

        response = session_client.get(_pages_url(workspace, project))

        assert response.status_code == status.HTTP_200_OK
        parents = {p["id"]: p["parent"] for p in response.json()}
        assert parents == {
            str(root.id): None,
            str(child.id): str(root.id),
            str(grandchild.id): str(child.id),
            str(sibling.id): None,
        }

    def test_summary_counts_child_pages(self, session_client, workspace, project, tree):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages-summary/")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["public_pages"] == 4


@pytest.mark.contract
@pytest.mark.django_db
class TestParentValidation:
    def test_create_under_page_of_another_project_is_rejected(self, session_client, workspace, project, create_user):
        other_project = _project(workspace, "OTHR", (create_user, 20))
        foreign = _page(workspace, other_project, create_user, "foreign")

        response = session_client.post(_pages_url(workspace, project), {"name": "x", "parent": str(foreign.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Page.objects.filter(name="x").exists()

    @pytest.mark.parametrize("parent", ["00000000-0000-0000-0000-000000000000", "not-a-uuid"])
    def test_create_under_missing_page_is_rejected(self, session_client, workspace, project, parent):
        response = session_client.post(_pages_url(workspace, project), {"name": "x", "parent": parent})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_create_under_archived_page_is_rejected(self, session_client, workspace, project, tree):
        root = tree[0]
        root.archived_at = "2026-01-01"
        root.save()

        response = session_client.post(_pages_url(workspace, project), {"name": "x", "parent": str(root.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_move_under_sibling(self, session_client, workspace, project, tree):
        root, _, _, sibling = tree

        response = session_client.patch(_pages_url(workspace, project, sibling), {"parent": str(root.id)})

        assert response.status_code == status.HTTP_200_OK
        sibling.refresh_from_db()
        assert sibling.parent_id == root.id

    def test_move_to_top_level(self, session_client, workspace, project, tree):
        child = tree[1]

        response = session_client.patch(_pages_url(workspace, project, child), {"parent": None}, format="json")

        assert response.status_code == status.HTTP_200_OK
        child.refresh_from_db()
        assert child.parent_id is None

    def test_move_under_itself_is_rejected(self, session_client, workspace, project, tree):
        root = tree[0]

        response = session_client.patch(_pages_url(workspace, project, root), {"parent": str(root.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize("descendant_index", [1, 2])
    def test_move_under_own_descendant_is_rejected(self, session_client, workspace, project, tree, descendant_index):
        root = tree[0]
        descendant = tree[descendant_index]

        response = session_client.patch(_pages_url(workspace, project, root), {"parent": str(descendant.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        root.refresh_from_db()
        assert root.parent_id is None

    def test_move_under_page_of_another_project_is_rejected(
        self, session_client, workspace, project, tree, create_user
    ):
        other_project = _project(workspace, "OTHR", (create_user, 20))
        foreign = _page(workspace, other_project, create_user, "foreign")
        sibling = tree[3]

        response = session_client.patch(_pages_url(workspace, project, sibling), {"parent": str(foreign.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        sibling.refresh_from_db()
        assert sibling.parent_id is None

    def test_archived_page_cannot_be_moved(self, session_client, workspace, project, tree):
        root, _, _, sibling = tree
        sibling.archived_at = "2026-01-01"
        sibling.save()

        response = session_client.patch(_pages_url(workspace, project, sibling), {"parent": str(root.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_unchanged_parent_on_archived_page_is_not_a_move(self, session_client, workspace, project, tree):
        child = tree[1]
        child.archived_at = "2026-01-01"
        child.save()

        response = session_client.patch(
            _pages_url(workspace, project, child), {"name": "renamed", "parent": str(child.parent_id)}
        )

        assert response.status_code == status.HTTP_200_OK


@pytest.mark.contract
@pytest.mark.django_db
class TestPrivateSubpages:
    def test_cannot_nest_under_another_users_private_page(
        self, session_client, workspace, project, create_user, other_user
    ):
        hidden = _page(workspace, project, other_user, "hidden", access=Page.PRIVATE_ACCESS)

        response = session_client.post(_pages_url(workspace, project), {"name": "x", "parent": str(hidden.id)})

        # Same answer as a missing page, so the hidden page's existence is not revealed
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["error"] == "Parent page not found in this project"

    def test_cannot_move_under_another_users_private_page(self, session_client, workspace, project, tree, other_user):
        hidden = _page(workspace, project, other_user, "hidden", access=Page.PRIVATE_ACCESS)
        sibling = tree[3]

        response = session_client.patch(_pages_url(workspace, project, sibling), {"parent": str(hidden.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_can_nest_under_own_private_page(self, session_client, workspace, project, create_user):
        mine = _page(workspace, project, create_user, "mine", access=Page.PRIVATE_ACCESS)

        response = session_client.post(_pages_url(workspace, project), {"name": "x", "parent": str(mine.id)})

        assert response.status_code == status.HTTP_201_CREATED

    def test_private_subpage_hidden_from_other_members(self, other_client, workspace, project, tree, create_user):
        root = tree[0]
        private_child = _page(workspace, project, create_user, "secret", parent=root, access=Page.PRIVATE_ACCESS)

        listed = other_client.get(_pages_url(workspace, project))
        detail = other_client.get(_pages_url(workspace, project, private_child), {"track_visit": "false"})

        assert listed.status_code == status.HTTP_200_OK
        assert str(private_child.id) not in {p["id"] for p in listed.json()}
        assert str(root.id) in {p["id"] for p in listed.json()}
        assert detail.status_code == status.HTTP_403_FORBIDDEN

    def test_other_member_cannot_create_under_hidden_private_subpage(
        self, other_client, workspace, project, tree, create_user
    ):
        private_child = _page(workspace, project, create_user, "secret", parent=tree[0], access=Page.PRIVATE_ACCESS)

        response = other_client.post(_pages_url(workspace, project), {"name": "x", "parent": str(private_child.id)})

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
@pytest.mark.django_db
class TestArchiveAndDeleteKeepSubpages:
    def test_archiving_parent_archives_subtree(self, session_client, workspace, project, tree):
        root, child, grandchild, sibling = tree

        response = session_client.post(_pages_url(workspace, project, root, "archive/"))

        assert response.status_code == status.HTTP_200_OK
        for page in (root, child, grandchild):
            page.refresh_from_db()
            assert page.archived_at is not None
            assert page.deleted_at is None
        sibling.refresh_from_db()
        assert sibling.archived_at is None
        # The hierarchy is kept, so restoring the parent restores the whole tree
        assert child.parent_id == root.id and grandchild.parent_id == child.id

    def test_restoring_parent_restores_subtree(self, session_client, workspace, project, tree):
        root, child, grandchild, _ = tree
        session_client.post(_pages_url(workspace, project, root, "archive/"))

        response = session_client.delete(_pages_url(workspace, project, root, "archive/"))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        for page in (root, child, grandchild):
            page.refresh_from_db()
            assert page.archived_at is None
        assert child.parent_id == root.id

    def test_restoring_child_of_archived_parent_moves_it_to_top_level(self, session_client, workspace, project, tree):
        root, child, grandchild, _ = tree
        session_client.post(_pages_url(workspace, project, root, "archive/"))

        response = session_client.delete(_pages_url(workspace, project, child, "archive/"))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        child.refresh_from_db()
        grandchild.refresh_from_db()
        assert child.archived_at is None and child.parent_id is None
        assert grandchild.archived_at is None and grandchild.parent_id == child.id

    def test_deleting_parent_keeps_subpages(self, session_client, workspace, project, tree):
        root, child, grandchild, _ = tree
        session_client.post(_pages_url(workspace, project, root, "archive/"))

        response = session_client.delete(_pages_url(workspace, project, root))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Page.objects.filter(pk=root.id).exists()
        child = Page.objects.get(pk=child.id)
        grandchild = Page.objects.get(pk=grandchild.id)
        assert child.parent_id is None
        assert grandchild.parent_id == child.id
        # Still archived, so they show up in the Archived tab rather than vanishing
        assert child.archived_at is not None

    def test_deleting_parent_keeps_other_users_private_subpage(
        self, session_client, workspace, project, tree, other_user
    ):
        root = tree[0]
        theirs = _page(workspace, project, other_user, "theirs", parent=root, access=Page.PRIVATE_ACCESS)
        session_client.post(_pages_url(workspace, project, root, "archive/"))

        response = session_client.delete(_pages_url(workspace, project, root))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        theirs = Page.objects.get(pk=theirs.id)
        assert theirs.parent_id is None
        assert theirs.owned_by_id == other_user.id
