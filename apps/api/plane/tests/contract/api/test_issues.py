# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from concurrent.futures import ThreadPoolExecutor
import threading
from unittest import mock

import pytest
from django.db import connections
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueComment, Project, ProjectMember, State


@pytest.fixture
def project(db, workspace, create_user):
    """Create a test project with the requesting user as an active member."""
    project = Project.objects.create(
        name="Test Project",
        identifier="TP",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(
        project=project,
        member=create_user,
        role=20,  # Admin
        is_active=True,
    )
    return project


@pytest.fixture
def state(db, workspace, project):
    return State.objects.create(
        name="Todo",
        project=project,
        workspace=workspace,
        group="backlog",
        default=True,
    )


@pytest.fixture
def issue(db, workspace, project, state, create_user):
    return Issue.objects.create(
        name="Test Issue",
        workspace=workspace,
        project=project,
        state=state,
        created_by=create_user,
    )


@pytest.mark.contract
class TestIssueListOrderByInjection:
    """Regression tests for GHSA-p885-6jpg-cr2p on the work-item list
    endpoint: GET /api/v1/workspaces/{slug}/projects/{project_id}/issues/.

    The raw ``order_by`` query parameter fell through the endpoint's hardcoded
    branch logic to ``issue_queryset.order_by(order_by_param)``, letting an
    attacker order by sensitive related columns (blind oracle) or crash the
    endpoint with an unknown field (HTTP 500). The fix sanitizes the parameter
    against ISSUE_ORDER_BY_ALLOWLIST before the branch logic runs.
    """

    def get_url(self, workspace_slug, project_id):
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/"

    @pytest.mark.django_db
    def test_invalid_order_by_does_not_500(self, api_key_client, workspace, project, issue):
        """Unknown field used to raise FieldError → HTTP 500; now sanitized to
        the safe default and returns 200 (DoS half of the advisory)."""
        url = self.get_url(workspace.slug, project.id)
        response = api_key_client.get(url, {"order_by": "not_a_field"})

        assert response.status_code == status.HTTP_200_OK, f"Got {response.status_code}: {response.data!r}"

    @pytest.mark.django_db
    def test_relational_order_by_injection_does_not_500(self, api_key_client, workspace, project, issue):
        """Ordering by a related-table column (``created_by__password``) used to
        reach ``.order_by()`` raw, forming a blind ordering oracle. It is now
        neutralized to the safe default. (Deterministic neutralization is
        asserted in tests/unit/utils/test_order_by_sanitize.py.)"""
        url = self.get_url(workspace.slug, project.id)
        response = api_key_client.get(url, {"order_by": "created_by__password"})

        assert response.status_code == status.HTTP_200_OK, f"Got {response.status_code}: {response.data!r}"

    @pytest.mark.django_db
    def test_legitimate_order_by_still_works(self, api_key_client, workspace, project, issue):
        """A valid, allowlisted ordering value continues to return 200 —
        the sanitizer must not break legitimate ordering."""
        url = self.get_url(workspace.slug, project.id)

        for value in ["-created_at", "priority", "state__group", "sequence_id"]:
            response = api_key_client.get(url, {"order_by": value})
            assert response.status_code == status.HTTP_200_OK, (
                f"order_by={value!r} got {response.status_code}: {response.data!r}"
            )


@pytest.mark.contract
class TestIssueByIdentifier:
    """GET /api/v1/workspaces/{slug}/issues/{project_identifier}-{issue_identifier}/

    A non-numeric ``issue_identifier`` (e.g. the tail of a UUID) used to reach
    ``sequence_id=<str>`` and raise ValueError (HTTP 500).
    """

    @pytest.mark.django_db
    def test_non_numeric_identifier_returns_404(self, api_key_client, workspace, project, issue):
        response = api_key_client.get(f"/api/v1/workspaces/{workspace.slug}/issues/{project.identifier}-5263003e54ee/")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_non_decimal_digit_returns_404(self, api_key_client, workspace, project):
        # "²".isdigit() is True but int("²") raises ValueError
        response = api_key_client.get(f"/api/v1/workspaces/{workspace.slug}/issues/{project.identifier}-²/")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_identifier_still_resolves(self, api_key_client, workspace, project, issue):
        response = api_key_client.get(
            f"/api/v1/workspaces/{workspace.slug}/issues/{project.identifier}-{issue.sequence_id}/"
        )

        assert response.status_code == status.HTTP_200_OK
        assert str(response.data["id"]) == str(issue.id)


@pytest.mark.contract
class TestExternalIdConcurrency:
    """Regression tests for #10673: concurrent creates/upserts with the same
    (external_id, external_source) must not create duplicate rows.
    """

    @pytest.mark.django_db(transaction=True)
    def test_concurrent_post_same_external_id_returns_409(self, workspace, project, state, api_token):
        url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/issues/"
        payload = {
            "name": "Concurrent Issue",
            "external_id": "ext-10673-post",
            "external_source": "github",
        }
        barrier = threading.Barrier(2)

        def send_post():
            client = APIClient()
            client.credentials(HTTP_X_API_KEY=api_token.token)
            try:
                barrier.wait(timeout=5)
                return client.post(url, payload, format="json").status_code
            finally:
                connections.close_all()

        with (
            mock.patch("plane.api.views.issue.issue_activity.delay"),
            mock.patch("plane.api.views.issue.model_activity.delay"),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            statuses = [f.result() for f in [pool.submit(send_post), pool.submit(send_post)]]

        assert sorted(statuses) == [status.HTTP_201_CREATED, status.HTTP_409_CONFLICT]
        assert (
            Issue.objects.filter(
                project=project,
                external_id="ext-10673-post",
                external_source="github",
            ).count()
            == 1
        )

    @pytest.mark.django_db(transaction=True)
    def test_concurrent_comment_post_same_external_id_returns_409(self, workspace, project, issue, api_token):
        url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/comments/"
        payload = {
            "comment_html": "<p>Concurrent comment</p>",
            "external_id": "ext-10673-comment",
            "external_source": "github",
        }
        barrier = threading.Barrier(2)

        def send_post():
            client = APIClient()
            client.credentials(HTTP_X_API_KEY=api_token.token)
            try:
                barrier.wait(timeout=5)
                return client.post(url, payload, format="json").status_code
            finally:
                connections.close_all()

        with (
            mock.patch("plane.api.views.issue.issue_activity.delay"),
            mock.patch("plane.api.views.issue.model_activity.delay"),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            statuses = [f.result() for f in [pool.submit(send_post), pool.submit(send_post)]]

        assert sorted(statuses) == [status.HTTP_201_CREATED, status.HTTP_409_CONFLICT]
        assert (
            IssueComment.objects.filter(
                project=project,
                external_id="ext-10673-comment",
                external_source="github",
            ).count()
            == 1
        )
