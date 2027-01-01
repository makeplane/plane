# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for grouping work items by module when modules are archived (makeplane/plane#8643)."""

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    DeployBoard,
    Issue,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
)

PROJECT_ISSUES_URL = "/api/workspaces/{slug}/projects/{project_id}/issues/"
PUBLIC_ISSUES_URL = "/api/public/anchor/{anchor}/issues/"
GROUP_BY_MODULE = "issue_module__module_id"


@pytest.fixture
def module_grouping_data(db, workspace, create_user):
    project = Project.objects.create(
        name="Archived Module Grouping",
        identifier="AMG",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    now = timezone.now()

    active_module = Module.objects.create(name="Active", project=project, workspace=workspace)
    archived_module = Module.objects.create(name="Archived", project=project, workspace=workspace, archived_at=now)
    second_archived_module = Module.objects.create(
        name="Archived 2", project=project, workspace=workspace, archived_at=now
    )

    def make_issue(name, *modules):
        issue = Issue(name=name, project=project, workspace=workspace, state=state, priority="none")
        issue.save(created_by_id=create_user.id)
        for module in modules:
            ModuleIssue.objects.create(module=module, issue=issue, project=project, workspace=workspace)
        return issue

    only_archived = make_issue("Only archived", archived_module)
    two_archived = make_issue("Two archived", archived_module, second_archived_module)
    archived_and_active = make_issue("Archived and active", archived_module, active_module)
    only_active = make_issue("Only active", active_module)
    no_module = make_issue("No module")

    board = DeployBoard.objects.create(
        entity_name="project",
        entity_identifier=project.id,
        project=project,
        workspace=workspace,
    )

    return {
        "project": project,
        "workspace": workspace,
        "board": board,
        "active_module": active_module,
        "archived_module": archived_module,
        "second_archived_module": second_archived_module,
        "only_archived": only_archived,
        "two_archived": two_archived,
        "archived_and_active": archived_and_active,
        "only_active": only_active,
        "no_module": no_module,
    }


def _assert_module_buckets(groups, data):
    active_id = str(data["active_module"].id)
    archived_id = str(data["archived_module"].id)
    second_archived_id = str(data["second_archived_module"].id)
    none_expected = {
        str(data["only_archived"].id),
        str(data["two_archived"].id),
        str(data["no_module"].id),
    }
    active_expected = {
        str(data["archived_and_active"].id),
        str(data["only_active"].id),
    }

    assert archived_id not in groups
    assert second_archived_id not in groups

    none_results = groups["None"]["results"]
    none_ids = [str(row["id"]) for row in none_results]
    assert len(none_ids) == len(none_expected)
    assert set(none_ids) == none_expected
    assert groups["None"]["total_results"] == len(none_expected)

    active_results = groups[active_id]["results"]
    active_ids = [str(row["id"]) for row in active_results]
    assert len(active_ids) == len(active_expected)
    assert set(active_ids) == active_expected
    assert groups[active_id]["total_results"] == len(active_expected)

    mixed_row = next(row for row in active_results if str(row["id"]) == str(data["archived_and_active"].id))
    assert mixed_row["module_ids"] == [active_id]


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueListGroupingArchivedModule:
    def test_group_by_module(self, session_client, module_grouping_data):
        data = module_grouping_data
        url = PROJECT_ISSUES_URL.format(slug=data["workspace"].slug, project_id=data["project"].id)
        response = session_client.get(url, {"group_by": GROUP_BY_MODULE})
        assert response.status_code == status.HTTP_200_OK, response.data

        _assert_module_buckets(response.data["results"], data)

    def test_group_by_module_sub_group_by_priority(self, session_client, module_grouping_data):
        data = module_grouping_data
        url = PROJECT_ISSUES_URL.format(slug=data["workspace"].slug, project_id=data["project"].id)
        response = session_client.get(url, {"group_by": GROUP_BY_MODULE, "sub_group_by": "priority"})
        assert response.status_code == status.HTTP_200_OK, response.data

        results = response.data["results"]
        assert str(data["archived_module"].id) not in results
        assert str(data["second_archived_module"].id) not in results

        flattened = {
            group_key: {
                "results": bucket["results"]["none"]["results"],
                "total_results": bucket["total_results"],
            }
            for group_key, bucket in results.items()
            if group_key in {"None", str(data["active_module"].id)}
        }
        _assert_module_buckets(flattened, data)

    def test_group_by_priority_sub_group_by_module(self, session_client, module_grouping_data):
        data = module_grouping_data
        url = PROJECT_ISSUES_URL.format(slug=data["workspace"].slug, project_id=data["project"].id)
        response = session_client.get(url, {"group_by": "priority", "sub_group_by": GROUP_BY_MODULE})
        assert response.status_code == status.HTTP_200_OK, response.data

        _assert_module_buckets(response.data["results"]["none"]["results"], data)

    def test_public_board_group_by_module(self, module_grouping_data):
        data = module_grouping_data
        url = PUBLIC_ISSUES_URL.format(anchor=data["board"].anchor)
        response = APIClient().get(url, {"group_by": GROUP_BY_MODULE})
        assert response.status_code == status.HTTP_200_OK, response.data

        _assert_module_buckets(response.data["results"], data)
