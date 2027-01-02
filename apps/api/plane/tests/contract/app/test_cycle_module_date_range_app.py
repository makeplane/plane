# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Cycle and module date ranges are bounded.

Burndown and analytics charts build one entry per day between the start and end dates, so a module
dated 1000-01-01 to 9999-12-30 let a member tie up the API worker with one request.
"""

from datetime import date

import pytest
from rest_framework import status

from plane.db.models import Issue, Module, ModuleIssue, Project, ProjectMember, State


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
def test_cycle_date_overlap_on_create_and_update(session_client, workspace, setup):
    url = f"{base(workspace, setup)}/cycles/"

    def create(name, start, end):
        return session_client.post(
            url,
            {"name": name, "start_date": f"2090-01-{start}T00:00:00Z", "end_date": f"2090-01-{end}T00:00:00Z"},
            format="json",
        )

    assert create("First", "02", "05").status_code == status.HTTP_201_CREATED
    assert create("Contains first", "01", "06").status_code == status.HTTP_400_BAD_REQUEST
    assert create("Same last day", "05", "07").status_code == status.HTTP_400_BAD_REQUEST
    second = create("Second", "06", "08")
    assert second.status_code == status.HTTP_201_CREATED
    detail = f"{url}{second.data['id']}/"
    for day, expected in [("07", status.HTTP_200_OK), ("04", status.HTTP_400_BAD_REQUEST)]:
        response = session_client.patch(detail, {"start_date": f"2090-01-{day}T00:00:00Z"}, format="json")
        assert response.status_code == expected
