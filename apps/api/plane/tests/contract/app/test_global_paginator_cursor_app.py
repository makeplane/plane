# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Endpoints paginated by ``plane.utils.global_paginator`` reject a bad ``cursor`` with 400.

A cursor that isn't ``page_size:page:offset`` raised ``ValueError``, a page size of 0
raised ``ZeroDivisionError`` and a negative one raised on the queryset slice, so each
returned 500.
"""

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State

BAD_CURSORS = ["abc", "10:0", "x:0:0", "0:0:0", "-5:0:0", "10:-1:0"]


@pytest.fixture
def paginated_urls(workspace, create_user):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", project=project, group="backlog", default=True)
    issue = Issue.objects.create(name="I", workspace=workspace, project=project, state=state, created_by=create_user)
    base = f"/api/workspaces/{workspace.slug}/projects/{project.id}"
    return [
        f"{base}/v2/issues/",
        f"{base}/issues/{issue.id}/versions/",
        f"{base}/work-items/{issue.id}/description-versions/",
        f"{base}/intake-work-items/{issue.id}/description-versions/",
    ]


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("cursor", BAD_CURSORS)
def test_bad_cursor_returns_400(session_client, paginated_urls, cursor):
    for url in paginated_urls:
        response = session_client.get(url, {"cursor": cursor})
        assert response.status_code == status.HTTP_400_BAD_REQUEST, url


@pytest.mark.contract
@pytest.mark.django_db
def test_valid_cursor_still_paginates(session_client, paginated_urls):
    for url in paginated_urls:
        response = session_client.get(url, {"cursor": "10:0:0"})
        assert response.status_code == status.HTTP_200_OK, url
