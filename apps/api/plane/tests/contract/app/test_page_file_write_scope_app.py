# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Imported pytest fixtures are requested by parameter name, which F811 misreads as redefinition.
# ruff: noqa: F811

"""The files of a private page are its owner's alone, as on the page routes, also on the
routes that copy, restore, edit and delete them.

Duplicating a page copies only the images of pages the user may open and leaves the others
as they are in the HTML. Restore, edit (mark as uploaded) and delete of a file on another
member's private page are refused, to project admins too. Public page and work item files
keep their rules.
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.copy_s3_object import copy_s3_objects_of_description_and_assets, extract_asset_ids
from plane.db.models import (
    APIToken,
    FileAsset,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    User,
    WorkspaceMember,
)
from plane.tests.contract.app.test_guest_issue_subresource_scope_app import _make_issue, project  # noqa: F401

TYPES = FileAsset.EntityTypeContext
DONE = (status.HTTP_204_NO_CONTENT, True)
REFUSED = (status.HTTP_403_FORBIDDEN, False)


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


def _member(workspace, project, name):
    user = User.objects.create(email=f"{name}-{uuid4().hex[:8]}@plane.so", username=f"{name}_{uuid4().hex[:8]}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=15)
    return user


@pytest.fixture
def users(workspace, project, create_user):
    # create_user is the workspace and project admin; "owner" owns the pages below
    return {
        "owner": _member(workspace, project, "owner"),
        "member": _member(workspace, project, "member"),
        "admin": create_user,
    }


def _page(workspace, project, owner, access, html=""):
    page = Page.objects.create(name="Page", workspace=workspace, owned_by=owner, access=access, description_html=html)
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def _file(workspace, creator, entity_type, project=None, **bound):
    asset = FileAsset(
        attributes={"name": "image.png", "type": "image/png", "size": 100},
        asset=f"{workspace.id}/{uuid4().hex}-image.png",
        size=100,
        workspace=workspace,
        project=project,
        entity_type=entity_type,
        is_uploaded=True,
        **bound,
    )
    asset.save(created_by_id=creator.id)
    return asset


def _page_file(workspace, page, project=None, creator=None):
    return _file(workspace, creator or page.owned_by, TYPES.PAGE_DESCRIPTION, project=project, page=page)


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _page_status(user, workspace, project, page):
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/?track_visit=false"
    return _client(user).get(url).status_code


def _route(name, workspace, project, asset):
    """(method, url, file state before the call) of a write route; a call that goes through flips that state."""
    v2 = f"/api/assets/v2/workspaces/{workspace.slug}"
    legacy = f"/api/workspaces/file-assets/{workspace.id}/{asset.asset.name.split('/', 1)[1]}"
    return {
        "restore": ("post", f"{v2}/restore/{asset.id}/", {"is_deleted": True, "deleted_at": timezone.now()}),
        "legacy_restore": ("post", f"{legacy}/restore/", {"is_deleted": True}),
        "project_patch": ("patch", f"{v2}/projects/{project.id}/{asset.id}/", {"is_uploaded": False}),
        "project_delete": ("delete", f"{v2}/projects/{project.id}/{asset.id}/", {"is_deleted": False}),
        "workspace_patch": ("patch", f"{v2}/{asset.id}/", {"is_uploaded": False}),
        "workspace_delete": ("delete", f"{v2}/{asset.id}/", {"is_deleted": False}),
        "legacy_delete": ("delete", f"{legacy}/", {"is_deleted": False}),
    }[name]


ROUTES = [
    "restore",
    "legacy_restore",
    "project_patch",
    "project_delete",
    "workspace_patch",
    "workspace_delete",
    "legacy_delete",
]


def _write(user, workspace, project, make_file, routes=ROUTES):
    """What each write route answers ``user``, and whether it changed the file; a fresh file per route."""
    client = _client(user)
    answers = {}
    for name in routes:
        asset = make_file()
        method, url, before = _route(name, workspace, project, asset)
        FileAsset.all_objects.filter(pk=asset.pk).update(**before)
        response = getattr(client, method)(url, {}, format="json")
        field = "is_uploaded" if "is_uploaded" in before else "is_deleted"
        after = FileAsset.all_objects.values_list(field, flat=True).get(pk=asset.pk)
        answers[name] = (response.status_code, after != before[field])
    return answers


@pytest.mark.contract
@pytest.mark.django_db
class TestPageFileWritesFollowPageAccess:
    @pytest.mark.parametrize(
        ("user_key", "access", "allowed"),
        [
            ("owner", Page.PRIVATE_ACCESS, True),
            ("member", Page.PRIVATE_ACCESS, False),
            ("admin", Page.PRIVATE_ACCESS, False),
            ("owner", Page.PUBLIC_ACCESS, True),
            ("member", Page.PUBLIC_ACCESS, True),
            ("admin", Page.PUBLIC_ACCESS, True),
        ],
    )
    def test_every_write_route_matches_the_page_route(self, workspace, project, users, user_key, access, allowed):
        page = _page(workspace, project, users["owner"], access)
        user = users[user_key]

        assert _page_status(user, workspace, project, page) == (
            status.HTTP_200_OK if allowed else status.HTTP_403_FORBIDDEN
        )
        assert _write(user, workspace, project, lambda: _page_file(workspace, page, project)) == {
            name: DONE if allowed else REFUSED for name in ROUTES
        }

    def test_uploader_refused_once_the_page_is_private(self, workspace, project, users):
        # The member uploaded into the page while it was public; the owner then made it private
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)

        def make_file():
            return _page_file(workspace, page, project, creator=users["member"])

        assert _write(users["member"], workspace, project, make_file) == {name: REFUSED for name in ROUTES}
        assert _write(users["owner"], workspace, project, make_file) == {name: DONE for name in ROUTES}

    def test_private_page_file_without_project(self, workspace, project, users):
        # Rows written by the workspace upload route or legacy editor uploads carry no project_id,
        # so the project routes do not find them
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        routes = [name for name in ROUTES if not name.startswith("project_")]

        def make_file():
            return _page_file(workspace, page)

        assert _write(users["member"], workspace, project, make_file, routes) == {name: REFUSED for name in routes}
        assert _write(users["owner"], workspace, project, make_file, routes) == {name: DONE for name in routes}

    def test_private_page_file_after_the_page_is_deleted(self, workspace, project, users):
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        Page.all_objects.filter(pk=page.pk).update(deleted_at=timezone.now())
        ProjectPage.all_objects.filter(page=page).update(deleted_at=timezone.now())

        def make_file():
            return _page_file(workspace, page, project)

        assert _write(users["member"], workspace, project, make_file) == {name: REFUSED for name in ROUTES}
        assert _write(users["owner"], workspace, project, make_file) == {name: DONE for name in ROUTES}

    @pytest.mark.parametrize(("user_key", "allowed"), [("owner", True), ("member", False), ("admin", False)])
    def test_external_api_patch(self, workspace, project, users, user_key, allowed):
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        asset = _page_file(workspace, page, project)
        FileAsset.objects.filter(pk=asset.pk).update(is_uploaded=False)
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=APIToken.objects.create(user=users[user_key], token=uuid4().hex).token)

        response = client.patch(f"/api/v1/workspaces/{workspace.slug}/assets/{asset.id}/", {}, format="json")

        assert (response.status_code, FileAsset.objects.get(pk=asset.pk).is_uploaded) == (DONE if allowed else REFUSED)

    def test_work_item_file_unchanged(self, workspace, project, users):
        issue = _make_issue("Work item", project, workspace, users["owner"])

        def make_file():
            return _file(workspace, users["owner"], TYPES.ISSUE_DESCRIPTION, project=project, issue=issue)

        assert _write(users["member"], workspace, project, make_file) == {name: DONE for name in ROUTES}


def _duplicate(user, workspace, project, page):
    """Duplicate ``page`` as ``user`` and run the asset copy task inline; storage and the live server are mocked."""
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/duplicate/"
    with (
        mock.patch("plane.app.views.page.base.copy_s3_objects_of_description_and_assets") as task,
        mock.patch("plane.bgtasks.copy_s3_object.S3Storage") as storage,
        mock.patch("plane.bgtasks.copy_s3_object.sync_with_external_service", return_value={}),
    ):
        task.delay.side_effect = lambda **kwargs: copy_s3_objects_of_description_and_assets(**kwargs)
        response = _client(user).post(url)
    assert response.status_code == status.HTTP_201_CREATED
    copy = Page.objects.get(pk=response.json()["id"])
    copied = set(str(pk) for pk in FileAsset.objects.filter(page=copy).values_list("id", flat=True))
    return extract_asset_ids(copy.description_html, "image-component"), copied, storage.return_value.copy_object


def _html(*assets):
    return "".join(f'<image-component src="{asset.id}"></image-component>' for asset in assets)


@pytest.mark.contract
@pytest.mark.django_db
class TestPageDuplicateCopiesOnlyOpenPageFiles:
    @pytest.mark.parametrize("user_key", ["member", "admin"])
    def test_private_page_image_left_as_is(self, workspace, project, users, user_key):
        user = users[user_key]
        private_image = _page_file(workspace, _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS), project)
        public_image = _page_file(workspace, _page(workspace, project, users["owner"], Page.PUBLIC_ACCESS), project)
        page = _page(workspace, project, user, Page.PUBLIC_ACCESS)
        own_image = _page_file(workspace, page, project)
        page.description_html = _html(own_image, private_image, public_image)
        page.save()

        srcs, copied, copy_object = _duplicate(user, workspace, project, page)

        # The page's own image and the public page's image are copied and their src rewritten
        assert len(copied) == 2 and copy_object.call_count == 2
        assert {srcs[0], srcs[2]} == copied
        # The private page's image is not copied and keeps its src
        assert srcs[1] == str(private_image.id)
        assert FileAsset.objects.filter(asset=private_image.asset.name).count() == 1

    def test_public_page_keeps_its_own_images(self, workspace, project, users):
        page = _page(workspace, project, users["owner"], Page.PUBLIC_ACCESS)
        images = [_page_file(workspace, page, project) for _ in range(2)]
        page.description_html = _html(*images)
        page.save()

        srcs, copied, copy_object = _duplicate(users["member"], workspace, project, page)

        assert set(srcs) == copied and len(copied) == 2 and copy_object.call_count == 2
        assert not copied & {str(image.id) for image in images}

    def test_owner_duplicates_own_private_page_with_its_images(self, workspace, project, users):
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        image = _page_file(workspace, page, project)
        page.description_html = _html(image)
        page.save()

        srcs, copied, copy_object = _duplicate(users["owner"], workspace, project, page)

        assert len(copied) == 1 and set(srcs) == copied and copy_object.call_count == 1
        assert srcs != [str(image.id)]

    def test_image_without_project_is_copied_with_its_page(self, workspace, project, users):
        # Legacy rows carry no project_id; left uncopied, the copy would point at the private page's image
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        image = _page_file(workspace, page)
        page.description_html = _html(image)
        page.save()

        srcs, copied, copy_object = _duplicate(users["owner"], workspace, project, page)

        assert len(copied) == 1 and set(srcs) == copied and copy_object.call_count == 1
        assert srcs != [str(image.id)]
        assert FileAsset.objects.get(pk=srcs[0]).project_id == project.id

    def test_image_without_project_of_a_page_the_user_cannot_open_is_left_as_is(self, workspace, project, users):
        other = Project.objects.create(name="Other", identifier="OT", workspace=workspace, created_by=users["admin"])
        images = [
            _page_file(workspace, _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)),
            _page_file(workspace, _page(workspace, other, users["owner"], Page.PUBLIC_ACCESS)),
        ]
        page = _page(workspace, project, users["member"], Page.PUBLIC_ACCESS, html=_html(*images))

        srcs, copied, copy_object = _duplicate(users["member"], workspace, project, page)

        assert srcs == [str(image.id) for image in images]
        assert not copied and copy_object.call_count == 0

    def test_restricted_guest_copies_only_images_they_can_open(self, workspace, project, users):
        # A page owner who was made a guest still opens and duplicates their own page, but no other page
        ProjectMember.objects.filter(member=users["member"]).update(role=5)
        page = _page(workspace, project, users["member"], Page.PUBLIC_ACCESS)
        own_image = _page_file(workspace, page, project)
        public_image = _page_file(workspace, _page(workspace, project, users["owner"], Page.PUBLIC_ACCESS), project)
        page.description_html = _html(own_image, public_image)
        page.save()

        srcs, copied, copy_object = _duplicate(users["member"], workspace, project, page)

        assert copied == {srcs[0]} and copy_object.call_count == 1
        assert srcs[1] == str(public_image.id)
