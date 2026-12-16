# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deleting a label group keeps its child labels (#10671).

``Label.parent`` used ``on_delete=CASCADE``, so the soft-delete task deleted every child of a
deleted group and removed them from their work items without an activity entry. The children
now move to the top level and stay on their work items.
"""

from unittest.mock import patch

import pytest
from rest_framework import status

from plane.bgtasks.deletion_task import soft_delete_related_objects
from plane.db.models import Issue, IssueLabel, Label, Project, ProjectMember, State


@pytest.fixture(autouse=True)
def _run_soft_delete_inline(mock_celery):
    # Run the real soft-delete task synchronously instead of queueing it
    with patch("plane.db.mixins.soft_delete_related_objects") as task:
        task.delay.side_effect = lambda *args, **kwargs: soft_delete_related_objects(*args, **kwargs)
        yield


@pytest.fixture
def label_group(db, workspace, create_user):
    project = Project.objects.create(name="Labels", identifier="LBL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", group="unstarted", project=project, workspace=workspace)
    issue = Issue.objects.create(name="Label test", project=project, workspace=workspace, state=state)
    parent = Label.objects.create(name="Platform", project=project, workspace=workspace)
    ios = Label.objects.create(name="ios", parent=parent, project=project, workspace=workspace)
    android = Label.objects.create(name="android", parent=parent, project=project, workspace=workspace)
    IssueLabel.objects.create(issue=issue, label=ios, project=project, workspace=workspace)
    IssueLabel.objects.create(issue=issue, label=android, project=project, workspace=workspace)
    return {"project": project, "issue": issue, "parent": parent, "children": [ios, android]}


@pytest.mark.contract
@pytest.mark.django_db
class TestLabelGroupDelete:
    def test_deleting_group_keeps_children_on_work_items(self, session_client, workspace, label_group):
        project, parent = label_group["project"], label_group["parent"]

        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issue-labels/{parent.id}/"
        )

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Label.objects.filter(id=parent.id).exists()
        for child in label_group["children"]:
            child = Label.objects.get(id=child.id)
            assert child.parent_id is None
            assert IssueLabel.objects.filter(issue=label_group["issue"], label=child).exists()
