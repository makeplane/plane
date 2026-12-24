# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Creating and editing work item links is rate limited per user, in the app and in the v1 API."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from plane.db.models import APIToken, Issue, IssueLink, Project, ProjectMember, User, WorkspaceMember

LIMIT = 20


@pytest.fixture(autouse=True)
def local_throttle_cache(monkeypatch):
    cache = LocMemCache(f"throttle-{uuid4().hex}", {})
    monkeypatch.setattr(SimpleRateThrottle, "cache", cache)
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def crawls():
    """The crawls queued through either API."""
    with (
        patch("plane.app.views.issue.link.issue_activity"),
        patch("plane.api.views.issue.issue_activity"),
        patch("plane.app.views.issue.link.crawl_work_item_link_title") as crawl,
        patch("plane.api.views.issue.crawl_work_item_link_title", new=crawl),
    ):
        yield crawl.delay


@pytest.fixture
def issue(workspace, create_user):
    project = Project.objects.create(name="Links", identifier="LNK", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return Issue.objects.create(name="Work item", project=project, workspace=workspace)


@pytest.fixture
def app_url(workspace, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{issue.project_id}/issues/{issue.id}/issue-links/"


@pytest.fixture
def v1_url(workspace, issue):
    return f"/api/v1/workspaces/{workspace.slug}/projects/{issue.project_id}/work-items/{issue.id}/links/"


def _api_client(user):
    """A client with an API token of its own, so the per-token limit is not the one that is reached."""
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=APIToken.objects.create(user=user, label=uuid4().hex).token)
    return client


def _create(client, url):
    return client.post(url, {"url": f"https://example.com/{uuid4().hex}"}, format="json").status_code


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkItemLinkThrottle:
    def test_app_creates_are_limited(self, session_client, app_url, crawls):
        codes = [_create(session_client, app_url) for _ in range(LIMIT + 1)]

        assert codes == [status.HTTP_201_CREATED] * LIMIT + [status.HTTP_429_TOO_MANY_REQUESTS]
        assert crawls.call_count == LIMIT

    def test_v1_creates_are_limited_across_the_tokens_of_a_user(self, create_user, v1_url, crawls):
        codes = [_create(_api_client(create_user), v1_url) for _ in range(LIMIT + 1)]

        assert codes == [status.HTTP_201_CREATED] * LIMIT + [status.HTTP_429_TOO_MANY_REQUESTS]
        assert crawls.call_count == LIMIT

    def test_edits_and_creates_in_both_apis_share_the_limit(self, session_client, create_user, app_url, v1_url, crawls):
        api_client = _api_client(create_user)
        assert _create(session_client, app_url) == status.HTTP_201_CREATED
        link = IssueLink.objects.get()

        def edit(client, url):
            payload = {"url": f"https://example.com/{uuid4().hex}"}
            return client.patch(f"{url}{link.id}/", payload, format="json").status_code

        codes = [edit(session_client, app_url) for _ in range(10)] + [edit(api_client, v1_url) for _ in range(9)]
        assert codes == [status.HTTP_200_OK] * 19

        assert edit(session_client, app_url) == status.HTTP_429_TOO_MANY_REQUESTS
        assert edit(api_client, v1_url) == status.HTTP_429_TOO_MANY_REQUESTS
        assert crawls.call_count == LIMIT

    def test_reads_and_deletes_are_not_limited(self, session_client, create_user, app_url, v1_url):
        for _ in range(LIMIT + 1):
            _create(session_client, app_url)
        link = IssueLink.objects.first()

        assert session_client.get(app_url).status_code == status.HTTP_200_OK
        assert _api_client(create_user).get(v1_url).status_code == status.HTTP_200_OK
        response = session_client.delete(f"{app_url}{link.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT

    def test_other_users_are_not_affected(self, session_client, workspace, issue, app_url):
        for _ in range(LIMIT + 1):
            _create(session_client, app_url)
        colleague = User.objects.create(email="colleague@plane.so", username="colleague")
        WorkspaceMember.objects.create(workspace=workspace, member=colleague, role=15)
        ProjectMember.objects.create(project=issue.project, member=colleague, workspace=workspace, role=15)

        colleague_client = APIClient()
        colleague_client.force_authenticate(user=colleague)
        assert _create(colleague_client, app_url) == status.HTTP_201_CREATED
