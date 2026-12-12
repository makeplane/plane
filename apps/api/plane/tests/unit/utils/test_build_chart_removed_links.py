# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Analytics charts keep a work item whose assignee, label, cycle or module link was removed.

Removing such a link soft-deletes its through-table row. The chart filtered the whole
queryset on ``<relation>__deleted_at__isnull=True``, so a work item whose only row was
soft-deleted dropped out of every chart that used that field (e.g. a priority bar went
missing when grouped by cycle) instead of being counted under "None".
"""

import pytest

from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    User,
    WorkspaceMember,
)
from plane.utils.build_chart import build_analytics_chart

pytestmark = pytest.mark.unit


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Charts", identifier="CHT", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def work_items(workspace, project, create_user):
    """`kept` keeps a live link of each kind; `removed` had its only link of each kind removed."""
    member = User.objects.create(email="member@plane.so", username="member", display_name="member")
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=15)
    label = Label.objects.create(name="bug", project=project, workspace=workspace)
    cycle = Cycle.objects.create(name="Cycle 1", project=project, workspace=workspace, owned_by=create_user)
    module = Module.objects.create(name="Module 1", project=project, workspace=workspace)
    links = {"project": project, "workspace": workspace}

    kept = Issue.objects.create(name="kept", priority="high", **links)
    removed = Issue.objects.create(name="removed", priority="low", **links)
    for issue in (kept, removed):
        rows = [
            IssueAssignee.objects.create(issue=issue, assignee=member, **links),
            IssueLabel.objects.create(issue=issue, label=label, **links),
            CycleIssue.objects.create(issue=issue, cycle=cycle, **links),
            ModuleIssue.objects.create(issue=issue, module=module, **links),
        ]
        if issue is removed:
            for row in rows:
                row.delete()
    return {
        "ASSIGNEES": (member.id, "member"),
        "LABELS": (label.id, "bug"),
        "CYCLES": (cycle.id, "Cycle 1"),
        "MODULES": (module.id, "Module 1"),
    }


def _counts(project, x_axis, group_by=None):
    data = build_analytics_chart(Issue.issue_objects.filter(project=project), x_axis, group_by)["data"]
    return {item["name"]: item["count"] for item in data}


@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
@pytest.mark.parametrize("x_axis", ["ASSIGNEES", "LABELS", "CYCLES", "MODULES"])
def test_removed_link_counts_under_none(project, work_items, x_axis):
    _, name = work_items[x_axis]
    assert _counts(project, x_axis) == {name: 1, "None": 1}


@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
@pytest.mark.parametrize("group_by", ["ASSIGNEES", "LABELS", "CYCLES", "MODULES"])
def test_grouping_keeps_work_items_with_a_removed_link(project, work_items, group_by):
    link_id, name = work_items[group_by]
    chart = build_analytics_chart(Issue.issue_objects.filter(project=project), "PRIORITY", group_by)

    # The kept item sits in its live link's bucket; the other one in "none", not dropped
    assert sorted(chart["data"], key=lambda item: item["key"]) == [
        {"key": "high", "name": "high", "count": 1, str(link_id): 1},
        {"key": "low", "name": "low", "count": 1, "none": 1},
    ]
    assert chart["schema"] == {str(link_id): name, "none": "None"}


@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
def test_same_relation_on_both_axes(project, work_items):
    assert _counts(project, "LABELS", "LABELS") == {"bug": 1, "None": 1}
