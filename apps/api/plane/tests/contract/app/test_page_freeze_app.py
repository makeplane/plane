# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""An archived page refuses changes like a locked one, and the live server hears when either state changes."""

import json
from unittest import mock

import pytest
from django.utils import timezone
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework import status

from plane.db.models import Page, Project, ProjectMember, ProjectPage


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def page(db, workspace, create_user):
    project = Project.objects.create(name="Pages", identifier="PF", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    page = Page.objects.create(
        workspace=workspace, owned_by=create_user, name="Before", description_html="<p>before</p>"
    )
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def _url(workspace, page, action=""):
    return f"/api/workspaces/{workspace.slug}/projects/{page.projects.first().id}/pages/{page.id}/{action}"


@pytest.mark.contract
class TestArchivedPagePatch:
    @pytest.mark.parametrize("data", [{"name": "After"}, {"description_html": "<p>after</p>"}, {"color": "#ffffff"}])
    def test_archived_page_refuses_changes(self, session_client, workspace, page, data):
        Page.objects.filter(pk=page.pk).update(archived_at=timezone.now().date())

        response = session_client.patch(_url(workspace, page), data, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["error_message"] == "PAGE_ARCHIVED"
        page.refresh_from_db()
        assert (page.name, page.description_html, page.color) == ("Before", "<p>before</p>", "")

    def test_restored_page_accepts_changes(self, session_client, workspace, page):
        Page.objects.filter(pk=page.pk).update(archived_at=timezone.now().date())
        with mock.patch("plane.utils.live_access.redis_instance"):
            session_client.delete(_url(workspace, page, "archive/"))

        assert session_client.patch(_url(workspace, page), {"name": "After"}, format="json").status_code == 200


@pytest.mark.contract
class TestLiveServerHearsAboutFreeze:
    @pytest.mark.parametrize(
        "method,action,before",
        [
            ("post", "lock/", {"is_locked": False}),
            ("delete", "lock/", {"is_locked": True}),
            ("post", "archive/", {"archived_at": None}),
            ("delete", "archive/", {"archived_at": "2026-01-01"}),
        ],
    )
    def test_change_is_published_after_it_is_saved(self, session_client, workspace, page, method, action, before):
        Page.objects.filter(pk=page.pk).update(**before)
        saved = []

        def publish(channel, message):
            saved.append(Page.objects.values_list("is_locked", "archived_at").get(pk=page.pk))

        with mock.patch("plane.utils.live_access.redis_instance") as redis:
            redis.return_value.publish.side_effect = publish
            response = getattr(session_client, method)(_url(workspace, page, action))

        assert status.is_success(response.status_code)
        redis.assert_called_once_with(socket_connect_timeout=2, socket_timeout=2)
        (channel, message), _ = redis.return_value.publish.call_args
        assert channel == "hocuspocus:admin"
        assert json.loads(message) == {"command": "refresh_access", "docId": str(page.id)}
        is_locked, archived_at = saved[0]
        assert (is_locked or archived_at is not None) is (method == "post")

    def test_lock_succeeds_when_redis_is_down(self, session_client, workspace, page):
        with mock.patch("plane.utils.live_access.redis_instance") as redis:
            redis.return_value.publish.side_effect = RedisConnectionError("down")
            response = session_client.post(_url(workspace, page, "lock/"))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        page.refresh_from_db()
        assert page.is_locked is True


@pytest.mark.contract
class TestLiveServerHearsAboutAccess:
    @pytest.fixture
    def published(self):
        """What the page looked like, and the message, each time the live server was told."""
        calls = []

        def publish(channel, message):
            data = json.loads(message)
            calls.append((data, Page.objects.filter(pk=data["docId"]).values_list("access", flat=True).first()))

        with mock.patch("plane.utils.live_access.redis_instance") as redis:
            redis.return_value.publish.side_effect = publish
            yield calls

    @pytest.mark.parametrize("method,action", [("post", "access/"), ("patch", "")])
    def test_access_change_is_published_after_it_is_saved(
        self, session_client, workspace, page, published, method, action
    ):
        response = getattr(session_client, method)(
            _url(workspace, page, action), {"access": Page.PRIVATE_ACCESS}, format="json"
        )

        assert status.is_success(response.status_code)
        assert published == [({"command": "refresh_access", "docId": str(page.id)}, Page.PRIVATE_ACCESS)]

    def test_delete_is_published_after_it_is_saved(self, session_client, workspace, page, published):
        Page.objects.filter(pk=page.pk).update(archived_at=timezone.now().date())

        response = session_client.delete(_url(workspace, page))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert published == [({"command": "refresh_access", "docId": str(page.id)}, None)]

    def test_other_changes_are_not_published(self, session_client, workspace, page, published):
        response = session_client.patch(
            _url(workspace, page), {"name": "After", "access": Page.PUBLIC_ACCESS}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        assert published == []
