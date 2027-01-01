# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.api.serializers.issue import IssueSerializer
from plane.api.views.issue import IssueListCreateAPIEndpoint
from plane.db.models import Issue, IssueAssignee, IssueLabel, Label, Project, ProjectMember, State, User


@pytest.mark.unit
class TestIssueSerializerAssigneeAndLabelValidation:
    """Test that IssueSerializer rejects invalid assignees/labels instead of silently dropping them"""

    @pytest.mark.django_db
    def test_rejects_assignee_who_is_not_an_active_project_member(self, db, workspace, create_user):
        """An assignee id that isn't an active project member (role >= 15) must raise a validation error"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)

        outsider = User.objects.create(
            email="outsider@example.com", first_name="Out", last_name="Sider", username="outsider"
        )
        # Not a member of the project at all

        serializer = IssueSerializer(
            data={"name": "Test Issue", "assignees": [str(outsider.id)]},
            context={"project_id": project.id, "workspace_id": workspace.id},
        )

        assert not serializer.is_valid()
        assert "assignees" in str(serializer.errors).lower() or "assignee" in str(serializer.errors).lower()

    @pytest.mark.django_db
    def test_rejects_label_that_does_not_belong_to_project(self, db, workspace, create_user):
        """A label id that belongs to a different project must raise a validation error"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)
        other_project = Project.objects.create(name="Other Project", identifier="OTHER", workspace=workspace)

        foreign_label = Label.objects.create(name="Foreign Label", project=other_project)

        serializer = IssueSerializer(
            data={"name": "Test Issue", "labels": [str(foreign_label.id)]},
            context={"project_id": project.id, "workspace_id": workspace.id},
        )

        assert not serializer.is_valid()
        assert "labels" in str(serializer.errors).lower() or "label" in str(serializer.errors).lower()

    @pytest.mark.django_db
    def test_accepts_assignee_who_is_an_active_project_member(self, db, workspace, create_user):
        """A valid active project member id should still be accepted"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, role=15, is_active=True)

        serializer = IssueSerializer(
            data={"name": "Test Issue", "assignees": [str(create_user.id)]},
            context={"project_id": project.id, "workspace_id": workspace.id},
        )

        assert serializer.is_valid(), serializer.errors
        assert list(serializer.validated_data["assignees"]) == [create_user.id]


@pytest.mark.unit
@pytest.mark.django_db
class TestIssueListRelations:
    @pytest.fixture
    def linked_project(self, workspace, create_user):
        project = Project.objects.create(name="Example", identifier="EX", workspace=workspace)
        state = State.objects.create(name="Todo", group="backlog", project=project, workspace=workspace)
        first = Issue.objects.create(name="Linked", project=project, state=state)
        second = Issue.objects.create(name="Unlinked", project=project, state=state)
        label = Label.objects.create(name="A", project=project)
        newer = Label.objects.create(name="B", project=project)

        # Removed links must stay hidden, including when one is later re-added.
        for issue in (first, second):
            IssueAssignee.objects.create(project=project, issue=issue, assignee=create_user, deleted_at=timezone.now())
            IssueLabel.objects.create(project=project, issue=issue, label=label, deleted_at=timezone.now())
        IssueAssignee.objects.create(project=project, issue=first, assignee=create_user)
        # Link B before A so newest link first differs from newest label first.
        old = IssueLabel.objects.create(project=project, issue=first, label=newer)
        IssueLabel.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=1))
        IssueLabel.objects.create(project=project, issue=first, label=label)
        return project, [str(label.pk), str(newer.pk)]

    @pytest.mark.parametrize(
        "fields, queries",
        [("", 3), ("id,assignees", 2), ("id,labels", 2), ("id", 1)],
    )
    def test_list_queries_and_ids(self, rf, linked_project, fields, queries, django_assert_num_queries):
        project, label_ids = linked_project
        view = IssueListCreateAPIEndpoint()
        view.setup(rf.get("/", {"fields": fields}), slug=project.workspace.slug, project_id=project.pk)
        with django_assert_num_queries(queries):
            issues = list(view.get_queryset().order_by("sequence_id"))
        with django_assert_num_queries(0):
            rows = IssueSerializer(issues, many=True, fields=view.fields).data

        # The standalone serializer is also used by the detail endpoint.
        standalone = Issue.objects.filter(project=project).order_by("sequence_id")
        assert rows == IssueSerializer(standalone, many=True, fields=view.fields).data
        if not fields or "labels" in view.fields:
            assert rows[0]["labels"] == label_ids
        if not fields:
            assert len(rows[0]["assignees"]) == 1
            assert rows[1]["labels"] == rows[1]["assignees"] == []

    def test_mixed_expansion(self, rf, linked_project, django_assert_num_queries):
        project, label_ids = linked_project
        view = IssueListCreateAPIEndpoint()
        view.setup(rf.get("/", {"expand": "assignees"}), slug=project.workspace.slug, project_id=project.pk)
        with django_assert_num_queries(2):
            issues = list(view.get_queryset().order_by("sequence_id"))
        rows = IssueSerializer(issues, many=True, expand=view.expand).data
        assert "display_name" in rows[0]["assignees"][0]
        assert rows[0]["labels"] == label_ids
        assert rows[1]["assignees"] == []
