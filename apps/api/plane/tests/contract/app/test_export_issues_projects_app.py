# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""ExportIssuesEndpoint.post exports each project the caller is a member of once, and is rate limited per user."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from django.utils import timezone
from rest_framework import status
from rest_framework.throttling import SimpleRateThrottle

from plane.db.models import ExporterHistory, Project, ProjectMember, User, Workspace

LIMIT = 5


@pytest.fixture(autouse=True)
def local_throttle_cache(monkeypatch):
    cache = LocMemCache(f"throttle-{uuid4().hex}", {})
    monkeypatch.setattr(SimpleRateThrottle, "cache", cache)
    yield
    cache.clear()


@pytest.fixture
def export_task():
    with patch("plane.app.views.exporter.base.issue_export_task") as task:
        yield task.delay


@pytest.fixture
def make_project(workspace, create_user):
    def make(identifier, workspace=workspace, member=create_user, **kwargs):
        project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace, **kwargs)
        ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=20)
        return project

    return make


@pytest.fixture
def export(session_client, workspace):
    def post(**data):
        url = f"/api/workspaces/{workspace.slug}/export-issues/"
        return session_client.post(url, {"provider": "csv", "multiple": True, **data}, format="json")

    return post


def _exported(export_task):
    """The project ids given to the task, which are also the ones stored in the export history."""
    project_ids = export_task.call_args.kwargs["project_ids"]
    assert [str(project_id) for project_id in ExporterHistory.objects.get().project] == project_ids
    return project_ids


@pytest.mark.contract
@pytest.mark.django_db
class TestExportIssuesProjects:
    def test_selected_projects_are_exported(self, export, export_task, make_project):
        first, second, _ = make_project("ONE"), make_project("TWO"), make_project("THREE")

        response = export(project=[str(first.id), str(second.id)])

        assert response.status_code == status.HTTP_200_OK
        assert sorted(_exported(export_task)) == sorted([str(first.id), str(second.id)])

    @pytest.mark.parametrize("data", [{}, {"project": []}])
    def test_all_joined_projects_are_exported_when_none_is_selected(self, export, export_task, make_project, data):
        projects = [make_project("ONE"), make_project("TWO")]

        assert export(**data).status_code == status.HTTP_200_OK
        assert sorted(_exported(export_task)) == sorted(str(project.id) for project in projects)

    def test_a_repeated_project_is_exported_once(self, export, export_task, make_project):
        project = make_project("ONE")

        response = export(project=[str(project.id), str(project.id), str(project.id).upper(), project.id.hex])

        assert response.status_code == status.HTTP_200_OK
        assert _exported(export_task) == [str(project.id)]

    def test_a_project_rejoined_by_the_caller_is_exported_once(self, export, export_task, make_project, create_user):
        project = make_project("ONE")
        # The membership from before, which bulk_create adds without the side effects of joining
        ProjectMember.objects.bulk_create(
            [ProjectMember(project=project, member=create_user, workspace=project.workspace, deleted_at=timezone.now())]
        )

        assert export().status_code == status.HTTP_200_OK
        assert _exported(export_task) == [str(project.id)]

    def test_only_projects_the_caller_can_export_are_kept(self, export, export_task, make_project, workspace):
        colleague = User.objects.create(email="colleague@plane.so", username="colleague")
        other_workspace = Workspace.objects.create(name="Other", owner=colleague, slug="other-workspace")
        project = make_project("ONE")
        others = [
            make_project("COLLEAGUE", member=colleague),
            make_project("ARCHIVED", archived_at=timezone.now()),
            make_project("ELSEWHERE", workspace=other_workspace),
        ]

        response = export(project=[str(p.id) for p in [*others, project]] + [str(uuid4())])

        assert response.status_code == status.HTTP_200_OK
        assert _exported(export_task) == [str(project.id)]

    def test_selecting_only_other_projects_does_not_export_the_joined_ones(self, export, export_task, make_project):
        make_project("ONE")

        assert export(project=[str(uuid4())]).status_code == status.HTTP_200_OK
        assert _exported(export_task) == []

    @pytest.mark.parametrize(
        "project",
        [
            None,
            False,
            True,
            0,
            1,
            "",
            "0a71748b-ec74-4bf5-83c2-41aa5504a871",
            {},
            {"0a71748b-ec74-4bf5-83c2-41aa5504a871": True},
            ["not-a-uuid"],
            [["nested"]],
            [None],
        ],
        ids=repr,
    )
    def test_an_invalid_project_list_is_rejected(self, export, export_task, make_project, project):
        make_project("ONE")

        response = export(project=project)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ExporterHistory.objects.exists()
        export_task.assert_not_called()


@pytest.mark.contract
@pytest.mark.django_db
class TestExportThrottle:
    def test_exports_are_limited_per_user(self, export, export_task, session_client, workspace):
        codes = [export().status_code for _ in range(LIMIT + 1)]

        assert codes == [status.HTTP_200_OK] * LIMIT + [status.HTTP_429_TOO_MANY_REQUESTS]
        assert export_task.call_count == LIMIT
        # The export history is still listed
        history = session_client.get(f"/api/workspaces/{workspace.slug}/export-issues/?per_page=10&cursor=10:0:0")
        assert history.status_code == status.HTTP_200_OK

    def test_analytics_exports_are_limited_per_user(self, session_client, workspace):
        url = f"/api/workspaces/{workspace.slug}/export-analytics/"
        payload = {"x_axis": "state_id", "y_axis": "issue_count"}
        with patch("plane.app.views.analytic.base.analytic_export_task") as task:
            codes = [session_client.post(url, payload, format="json").status_code for _ in range(LIMIT + 1)]

        assert codes == [status.HTTP_200_OK] * LIMIT + [status.HTTP_429_TOO_MANY_REQUESTS]
        assert task.delay.call_count == LIMIT
