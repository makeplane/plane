# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project member can edit a cycle's details but not delete it or forge its progress snapshot.

``CycleWriteSerializer`` left ``deleted_at`` and ``progress_snapshot`` writable, so a PATCH from any
project member soft-deleted a cycle (only admins and the creator may delete one). A completed cycle
only accepts ``sort_order``; the view built that restricted payload and then saved the raw request.
"""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Cycle, Project, ProjectMember, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Cycles", identifier="CYC", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def member_client(workspace, project):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique}@plane.so", username=f"member_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=15)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_cycle(project, **kwargs):
    return Cycle.objects.create(
        name="Sprint",
        project=project,
        workspace=project.workspace,
        owned_by=project.created_by or User.objects.first(),
        **kwargs,
    )


def url(project, cycle):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/cycles/{cycle.id}/"


@pytest.mark.contract
@pytest.mark.django_db
class TestCycleWriteFields:
    def test_member_cannot_soft_delete_or_forge_snapshot(self, member_client, project):
        cycle = make_cycle(project, progress_snapshot={"total_issues": 3})

        response = member_client.patch(
            url(project, cycle),
            {"name": "Renamed", "deleted_at": timezone.now().isoformat(), "progress_snapshot": {"total_issues": 99}},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        cycle = Cycle.all_objects.get(id=cycle.id)
        assert cycle.name == "Renamed"
        assert cycle.deleted_at is None
        assert cycle.progress_snapshot == {"total_issues": 3}

    def test_completed_cycle_only_accepts_sort_order(self, member_client, project):
        cycle = make_cycle(
            project, start_date=timezone.now() - timedelta(days=14), end_date=timezone.now() - timedelta(days=1)
        )

        response = member_client.patch(url(project, cycle), {"sort_order": 5, "name": "Hijacked"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        cycle.refresh_from_db()
        assert cycle.sort_order == 5
        assert cycle.name == "Sprint"
