# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Imported pytest fixtures are requested by parameter name, which F811 misreads as redefinition.
# ruff: noqa: F811

"""A file bound to a page is served by the asset routes only to users who can open the
page: a private page's files to its owner alone, a public page's to the project's members
and, when the project has ``guest_view_all_features`` on, to its guests.
``FileAsset.is_project_accessible_to`` applies the rule for every route that calls it.
A restricted guest gets only the files of pages it owns. Draft images and work item images
keep their own rules.
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    DraftIssue,
    FileAsset,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    User,
    WorkspaceMember,
)
from plane.tests.contract.app.test_guest_asset_download_scope_app import (
    CHECK_URL,
    DUPLICATE_URL,
    READ_URLS,
    _get_all,
    _url,
)
from plane.tests.contract.app.test_guest_issue_subresource_scope_app import _make_issue, project  # noqa: F401

TYPES = FileAsset.EntityTypeContext
APP_STORAGE = "plane.app.views.asset.v2.S3Storage"
API_STORAGE = "plane.api.views.asset.S3Storage"
SERVED = status.HTTP_302_FOUND
# What every route answers when the access helper refuses
REFUSED = status.HTTP_403_FORBIDDEN


def _member(workspace, project, role, name):
    user = User.objects.create(email=f"{name}-{uuid4().hex[:8]}@plane.so", username=f"{name}_{uuid4().hex[:8]}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=role)
    return user


@pytest.fixture
def users(workspace, project, create_user):
    # create_user is the workspace and project admin; "owner" owns the pages below
    return {
        "owner": _member(workspace, project, 15, "owner"),
        "member": _member(workspace, project, 15, "member"),
        "admin": create_user,
        "guest": _member(workspace, project, 5, "guest"),
    }


def _page(workspace, project, owner, access):
    page = Page.objects.create(name="Page", workspace=workspace, owned_by=owner, access=access)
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


def _page_file(workspace, page, project=None):
    return _file(workspace, page.owned_by, TYPES.PAGE_DESCRIPTION, project=project, page=page)


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _routes(user, workspace, project, asset):
    """What each route that calls the access helper answers ``user`` for ``asset``."""
    client = _client(user)
    # The project routes look the asset up by project_id, so a row without one is only on the workspace routes
    read_urls = READ_URLS if asset.project_id else READ_URLS[::2]
    token = APIToken.objects.create(user=user, label="test", token=f"token-{uuid4().hex}")
    api_client = APIClient()
    api_client.credentials(HTTP_X_API_KEY=token.token)
    with mock.patch(APP_STORAGE) as storage, mock.patch(API_STORAGE) as api_storage:
        storage.return_value.generate_presigned_url.return_value = "https://example.com/s"
        api_storage.return_value.generate_presigned_url.return_value = "https://example.com/s"
        answers = {tpl: client.get(_url(tpl, workspace, project, asset)).status_code for tpl in read_urls}
        answers["check"] = client.get(_url(CHECK_URL, workspace, project, asset)).data["exists"]
        answers["duplicate"] = client.post(
            _url(DUPLICATE_URL, workspace, project, asset),
            {"entity_type": TYPES.PAGE_DESCRIPTION, "entity_id": str(asset.page_id), "project_id": str(project.id)},
            format="json",
        ).status_code
        legacy = client.get(f"/api/workspaces/file-assets/{workspace.id}/{asset.asset.name.split('/', 1)[1]}/")
        answers["legacy"] = [str(item["id"]) for item in legacy.data.get("data", [])] == [str(asset.id)]
        answers["api"] = api_client.get(f"/api/v1/workspaces/{workspace.slug}/assets/{asset.id}/").status_code
    return answers


def _expected(asset, served):
    read_urls = READ_URLS if asset.project_id else READ_URLS[::2]
    answers = {tpl: SERVED if served else REFUSED for tpl in read_urls}
    answers.update(
        check=served,
        duplicate=status.HTTP_200_OK if served else REFUSED,
        legacy=served,
        api=status.HTTP_200_OK if served else REFUSED,
    )
    return answers


def _page_status(user, workspace, project, page):
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/?track_visit=false"
    return _client(user).get(url).status_code


@pytest.mark.contract
@pytest.mark.django_db
class TestPageFileFollowsPageAccess:
    @pytest.mark.parametrize(
        ("user_key", "access", "guest_view_all", "served"),
        [
            ("owner", Page.PRIVATE_ACCESS, False, True),
            ("member", Page.PRIVATE_ACCESS, False, False),
            ("admin", Page.PRIVATE_ACCESS, False, False),
            ("owner", Page.PUBLIC_ACCESS, False, True),
            ("member", Page.PUBLIC_ACCESS, False, True),
            ("admin", Page.PUBLIC_ACCESS, False, True),
            # A guest opens only its own pages, unless the project lets guests view everything
            ("guest", Page.PUBLIC_ACCESS, False, False),
            ("guest", Page.PUBLIC_ACCESS, True, True),
            ("guest", Page.PRIVATE_ACCESS, True, False),
        ],
    )
    def test_every_route_matches_the_page_route(
        self, workspace, project, users, user_key, access, guest_view_all, served
    ):
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=guest_view_all)
        page = _page(workspace, project, users["owner"], access)
        asset = _page_file(workspace, page, project=project)
        user = users[user_key]

        assert _page_status(user, workspace, project, page) == (
            status.HTTP_200_OK if served else status.HTTP_403_FORBIDDEN
        )
        assert _routes(user, workspace, project, asset) == _expected(asset, served)

    def test_private_page_file_without_project(self, workspace, project, users):
        # Rows written by the workspace upload route or legacy editor uploads carry no project_id
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        asset = _page_file(workspace, page)

        assert _routes(users["member"], workspace, project, asset) == _expected(asset, False)
        assert _routes(users["owner"], workspace, project, asset) == _expected(asset, True)

    def test_private_page_file_after_the_page_is_deleted(self, workspace, project, users):
        page = _page(workspace, project, users["owner"], Page.PRIVATE_ACCESS)
        asset = _page_file(workspace, page, project=project)
        Page.all_objects.filter(pk=page.pk).update(deleted_at=timezone.now())
        ProjectPage.all_objects.filter(page=page).update(deleted_at=timezone.now())

        assert _get_all(_client(users["member"]), workspace, project, asset) == [REFUSED] * 4
        assert _get_all(_client(users["owner"]), workspace, project, asset) == [SERVED] * 4

    def test_archived_public_page_file_still_served(self, workspace, project, users):
        page = _page(workspace, project, users["owner"], Page.PUBLIC_ACCESS)
        Page.objects.filter(pk=page.pk).update(archived_at=timezone.now().date())
        asset = _page_file(workspace, page, project=project)

        assert _page_status(users["member"], workspace, project, page) == status.HTTP_200_OK
        assert _get_all(_client(users["member"]), workspace, project, asset) == [SERVED] * 4

    @pytest.mark.parametrize("access", [Page.PUBLIC_ACCESS, Page.PRIVATE_ACCESS])
    def test_restricted_guest_own_page_file(self, workspace, project, users, access):
        # Guests cannot create pages, but a page owner can be made a guest later and still opens the page
        page = _page(workspace, project, users["guest"], access)
        asset = _page_file(workspace, page, project=project)

        assert _page_status(users["guest"], workspace, project, page) == status.HTTP_200_OK
        assert _routes(users["guest"], workspace, project, asset) == _expected(asset, True)


@pytest.mark.contract
@pytest.mark.django_db
class TestOtherFilesUnchanged:
    def test_restricted_guest_draft_image(self, workspace, project, users):
        draft = DraftIssue.objects.create(name="Draft", workspace=workspace, project=project)
        asset = _file(workspace, users["guest"], TYPES.DRAFT_ISSUE_DESCRIPTION, project=project, draft_issue=draft)

        assert _get_all(_client(users["guest"]), workspace, project, asset) == [SERVED] * 4
        assert _get_all(_client(users["member"]), workspace, project, asset) == [REFUSED] * 4

    def test_work_item_image(self, workspace, project, users):
        issue = _make_issue("Work item", project, workspace, users["owner"])
        asset = _file(workspace, users["owner"], TYPES.ISSUE_DESCRIPTION, project=project, issue=issue)

        assert _get_all(_client(users["member"]), workspace, project, asset) == [SERVED] * 4
        assert _get_all(_client(users["guest"]), workspace, project, asset) == [REFUSED] * 4
        own = _file(
            workspace,
            users["guest"],
            TYPES.ISSUE_DESCRIPTION,
            project=project,
            issue=_make_issue("Guest's work item", project, workspace, users["guest"]),
        )
        assert _get_all(_client(users["guest"]), workspace, project, own) == [SERVED] * 4
