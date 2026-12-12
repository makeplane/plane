# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A completed cycle only accepts ``sort_order`` through the public API too.

The v1 PATCH built a "sort order only" payload for completed cycles and then validated and saved the
raw request body, so every other field could still be changed.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Cycle, Project, ProjectMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Done", identifier="DN", workspace=workspace, cycle_view=True)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20, is_active=True)
    return project


@pytest.mark.contract
class TestCompletedCyclePatch:
    def _cycle(self, project, user):
        return Cycle.objects.create(
            name="Old",
            project=project,
            workspace=project.workspace,
            owned_by=user,
            start_date=timezone.now() - timedelta(days=14),
            end_date=timezone.now() - timedelta(days=7),
        )

    def _url(self, project, cycle):
        return f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/cycles/{cycle.id}/"

    def test_other_fields_ignored_alongside_sort_order(self, api_key_client, project, create_user):
        cycle = self._cycle(project, create_user)
        response = api_key_client.patch(
            self._url(project, cycle),
            {"sort_order": 5, "name": "Hijacked", "end_date": (timezone.now() + timedelta(days=30)).isoformat()},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        cycle.refresh_from_db()
        assert cycle.name == "Old"
        assert cycle.end_date < timezone.now()
        assert cycle.sort_order == 5

    def test_edit_without_sort_order_rejected(self, api_key_client, project, create_user):
        cycle = self._cycle(project, create_user)
        response = api_key_client.patch(self._url(project, cycle), {"name": "Hijacked"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        cycle.refresh_from_db()
        assert cycle.name == "Old"

    def test_out_of_range_sort_order_rejected(self, api_key_client, project, create_user):
        cycle = self._cycle(project, create_user)
        response = api_key_client.patch(self._url(project, cycle), {"sort_order": -1e30}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
