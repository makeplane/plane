# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Cycle and module date ranges are bounded.

Burndown and analytics charts build one entry per day between the start and end dates, so a module
dated 1000-01-01 to 9999-12-30 let a member tie up the API worker with one request.
"""

from datetime import date, datetime, timedelta, timezone

import pytest
from rest_framework import status

from plane.db.models import Cycle, Issue, Module, ModuleIssue, Project, ProjectMember, State


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="P", identifier="P", workspace=workspace, created_by=create_user, cycle_view=True, module_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def base(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}"


@pytest.mark.contract
class TestDateRangeCap:
    def test_module_create_rejects_huge_range(self, session_client, workspace, setup):
        response = session_client.post(
            f"{base(workspace, setup)}/modules/",
            {"name": "Huge", "start_date": "1000-01-01", "target_date": "9999-12-30"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Module.objects.filter(name="Huge").exists()

    def test_module_patch_counts_the_stored_other_date(self, session_client, workspace, setup):
        module = Module.objects.create(
            name="M",
            project=setup,
            workspace=setup.workspace,
            start_date=date(2026, 1, 1),
            target_date=date(2026, 2, 1),
        )
        response = session_client.patch(
            f"{base(workspace, setup)}/modules/{module.id}/", {"start_date": "1000-01-01"}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_cycle_create_rejects_huge_range(self, session_client, workspace, setup):
        response = session_client.post(
            f"{base(workspace, setup)}/cycles/",
            {"name": "Huge", "start_date": "1000-01-01T00:00:00Z", "end_date": "9999-12-30T00:00:00Z"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_module_with_stored_huge_range_still_loads(self, session_client, workspace, create_user, setup):
        # Modules saved before the limit existed must not make the detail view build a per-day series.
        module = Module.objects.create(
            name="Old",
            project=setup,
            workspace=setup.workspace,
            start_date=date(1000, 1, 1),
            target_date=date(9999, 12, 30),
        )
        state = State.objects.create(name="Todo", project=setup, group="backlog", default=True)
        issue = Issue.objects.create(name="I", workspace=setup.workspace, project=setup, state=state)
        ModuleIssue.objects.create(module=module, issue=issue, project=setup, workspace=setup.workspace)
        response = session_client.get(f"{base(workspace, setup)}/modules/{module.id}/")
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.contract
class TestPartialUpdateDateOrder:
    """PATCHing one date must not persist a range inverted against the stored other date."""

    def test_module_patch_start_past_stored_target_rejected(self, session_client, workspace, setup):
        module = Module.objects.create(
            name="M",
            project=setup,
            workspace=setup.workspace,
            start_date=date(2027, 1, 10),
            target_date=date(2027, 1, 20),
        )
        response = session_client.patch(
            f"{base(workspace, setup)}/modules/{module.id}/", {"start_date": "2027-01-21"}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        module.refresh_from_db()
        assert module.start_date == date(2027, 1, 10)

    def test_module_patch_target_before_stored_start_rejected(self, session_client, workspace, setup):
        module = Module.objects.create(
            name="M",
            project=setup,
            workspace=setup.workspace,
            start_date=date(2027, 1, 10),
            target_date=date(2027, 1, 20),
        )
        response = session_client.patch(
            f"{base(workspace, setup)}/modules/{module.id}/", {"target_date": "2027-01-09"}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_cycle_patch_start_past_stored_end_rejected(self, session_client, workspace, setup, create_user):
        start = datetime.now(timezone.utc) + timedelta(days=10)
        cycle = Cycle.objects.create(
            name="C",
            project=setup,
            workspace=setup.workspace,
            owned_by=create_user,
            start_date=start,
            end_date=start + timedelta(days=10),
        )
        response = session_client.patch(
            f"{base(workspace, setup)}/cycles/{cycle.id}/",
            {"start_date": (start + timedelta(days=11)).isoformat()},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
