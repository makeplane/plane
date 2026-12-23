# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The label breakdown of cycles and modules counts only the labels a work item has now.

Every label edit soft-deletes the work item's ``IssueLabel`` rows and creates new ones. The
breakdown joined the deleted rows too, so each edit counted the work item once more, and a
removed label kept its work items.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import (
    Cycle,
    CycleIssue,
    Estimate,
    EstimatePoint,
    Issue,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db, pytest.mark.usefixtures("mock_celery")]


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Labels", identifier="LBL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    project.estimate = Estimate.objects.create(name="Points", type="points", project=project)
    project.save()
    return project


@pytest.fixture
def project_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}"


@pytest.fixture
def work_items(session_client, project, project_url):
    """``relabelled`` ends with only "bug" after three edits; ``unlabelled`` had its only label removed."""
    state = State.objects.create(name="Todo", group="unstarted", project=project)
    point = EstimatePoint.objects.create(estimate=project.estimate, key=1, value="3", project=project)
    bug, feature = (Label.objects.create(name=name, project=project) for name in ("bug", "feature"))
    relabelled, unlabelled = (
        Issue.objects.create(name=name, project=project, state=state, estimate_point=point)
        for name in ("relabelled", "unlabelled")
    )
    for issue, labels in (
        (relabelled, [bug]),
        (relabelled, [bug, feature]),
        (relabelled, [bug]),
        (unlabelled, [feature]),
        (unlabelled, []),
    ):
        response = session_client.patch(
            f"{project_url}/issues/{issue.id}/", {"label_ids": [str(label.id) for label in labels]}, format="json"
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT
    return [relabelled, unlabelled]


def _cycle(project, user, work_items, **fields):
    cycle = Cycle.objects.create(name="Cycle", project=project, owned_by=user, **fields)
    for issue in work_items:
        CycleIssue.objects.create(issue=issue, cycle=cycle, project=project)
    return cycle


def _module(project, work_items, **fields):
    module = Module.objects.create(name="Module", project=project, **fields)
    for issue in work_items:
        ModuleIssue.objects.create(issue=issue, module=module, project=project)
    return module


def _totals(rows, field):
    return {row["label_name"]: (row[f"total_{field}"], row[f"pending_{field}"]) for row in rows}


def _assert_current_labels_only(data):
    assert _totals(data["distribution"]["labels"], "issues") == {"bug": (1, 1), None: (1, 1)}
    assert _totals(data["estimate_distribution"]["labels"], "estimates") == {"bug": (3, 3), None: (3, 3)}


def test_cycle_analytics(session_client, project, project_url, work_items, create_user):
    now = timezone.now()
    cycle = _cycle(project, create_user, work_items, start_date=now, end_date=now + timedelta(days=7))
    url = f"{project_url}/cycles/{cycle.id}/analytics/"

    issues = session_client.get(url, {"type": "issues"})
    points = session_client.get(url, {"type": "points"})

    # This endpoint counts label ids, so the group without a label stays at zero work items
    assert _totals(issues.data["labels"], "issues") == {"bug": (1, 1), None: (0, 0)}
    assert _totals(points.data["labels"], "estimates") == {"bug": (3, 3), None: (3, 3)}


def test_archived_cycle(session_client, project, project_url, work_items, create_user):
    cycle = _cycle(project, create_user, work_items, archived_at=timezone.now())

    _assert_current_labels_only(session_client.get(f"{project_url}/archived-cycles/{cycle.id}/").data)


def test_module(session_client, project, project_url, work_items):
    module = _module(project, work_items)

    _assert_current_labels_only(session_client.get(f"{project_url}/modules/{module.id}/").data)


def test_archived_module(session_client, project, project_url, work_items):
    module = _module(project, work_items, archived_at=timezone.now())

    _assert_current_labels_only(session_client.get(f"{project_url}/archived-modules/{module.id}/").data)


def test_archived_module_leaves_out_removed_work_items(session_client, project, project_url, work_items):
    module = _module(project, work_items, archived_at=timezone.now())
    ModuleIssue.objects.filter(module=module, issue=work_items[1]).delete()

    data = session_client.get(f"{project_url}/archived-modules/{module.id}/").data

    assert _totals(data["distribution"]["labels"], "issues") == {"bug": (1, 1)}
    assert _totals(data["estimate_distribution"]["labels"], "estimates") == {"bug": (3, 3)}


def test_snapshot_saved_on_transfer(session_client, project, project_url, work_items, create_user):
    now = timezone.now()
    ended = _cycle(project, create_user, work_items, start_date=now - timedelta(days=14), end_date=now - timedelta(1))
    target = _cycle(project, create_user, [])

    response = session_client.post(
        f"{project_url}/cycles/{ended.id}/transfer-issues/", {"new_cycle_id": str(target.id)}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    ended.refresh_from_db()
    _assert_current_labels_only(ended.progress_snapshot)
