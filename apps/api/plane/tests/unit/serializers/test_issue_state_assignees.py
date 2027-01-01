# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Removed assignees must not come back in API responses.

Removing an assignee soft-deletes its IssueAssignee row. The many-to-many
Issue.assignees joins that table without the soft-delete filter, so the
serializers that read it kept returning removed assignees, and one re-added
after removal appeared twice. The serializers now read the active
issue_assignee rows instead.
"""

import pytest

from plane.app.serializers.issue import IssueStateSerializer
from plane.db.models import (
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.space.serializer.intake import IssueStateIntakeSerializer


@pytest.fixture
def issue_with_removed_assignee():
    keep = User.objects.create(
        email="keep@plane.so", username="keep", first_name="Keep", last_name="User"
    )
    removed = User.objects.create(
        email="removed@plane.so", username="removed", first_name="Removed", last_name="User"
    )
    workspace = Workspace.objects.create(name="WS", slug="ws-fc281", owner=keep)
    WorkspaceMember.objects.create(workspace=workspace, member=keep, role=20)
    WorkspaceMember.objects.create(workspace=workspace, member=removed, role=15)
    project = Project.objects.create(name="P", identifier="P281", workspace=workspace, created_by=keep)
    ProjectMember.objects.create(project=project, workspace=workspace, member=keep, role=20)
    ProjectMember.objects.create(project=project, workspace=workspace, member=removed, role=15)
    issue = Issue.objects.create(name="Issue", workspace=workspace, project=project, created_by=keep)
    IssueAssignee.objects.create(issue=issue, assignee=keep, project=project, workspace=workspace)
    link = IssueAssignee.objects.create(issue=issue, assignee=removed, project=project, workspace=workspace)
    link.delete()
    return issue, keep, removed


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
class TestIssueStateSerializerAssignees:
    def test_drops_removed_assignees(self, issue_with_removed_assignee):
        issue, keep, removed = issue_with_removed_assignee

        data = IssueStateSerializer(issue).data

        assert data["assignees"] == [keep.id]
        assert [detail["id"] for detail in data["assignee_details"]] == [keep.id]
        assert str(removed.id) not in str(data)

    def test_drops_removed_assignees_when_expanded(self, issue_with_removed_assignee):
        issue, keep, removed = issue_with_removed_assignee

        data = IssueStateSerializer(issue, expand=["assignees"]).data

        assert [detail["id"] for detail in data["assignees"]] == [keep.id]


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
def test_intake_serializer_drops_removed_assignees(issue_with_removed_assignee):
    issue, keep, removed = issue_with_removed_assignee

    data = IssueStateIntakeSerializer(issue).data

    assert data["assignees"] == [keep.id]
    assert [detail["id"] for detail in data["assignee_details"]] == [keep.id]
