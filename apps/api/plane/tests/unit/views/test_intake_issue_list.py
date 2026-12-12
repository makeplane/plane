# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from plane.api.serializers import IntakeIssueSerializer
from plane.api.views.intake import IntakeIssueListCreateAPIEndpoint
from plane.db.models import Intake, IntakeIssue, Issue, IssueAssignee, IssueLabel, Label, Project, ProjectMember, State


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.parametrize(
    "fields, expand, query_count",
    [("", "", 3), ("id,inbox,issue_detail", "", 3), ("id,inbox", "", 1), ("id,inbox,project", "project", 1)],
)
def test_intake_list_queries(workspace, create_user, django_assert_num_queries, fields, expand, query_count):
    project = Project.objects.create(name="Intake Project", identifier="IP", workspace=workspace, intake_view=True)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    intake = Intake.objects.create(name="Intake", project=project)
    state = State.objects.create(name="Triage", group="triage", color="#000000", project=project)
    label = Label.objects.create(name="Bug", project=project, workspace=workspace)
    for name in ("Linked", "Empty"):
        issue = Issue.objects.create(name=name, project=project, state=state)
        IntakeIssue.objects.create(intake=intake, issue=issue, project=project)
        deleted_at = timezone.now() if name == "Empty" else None
        IssueLabel.objects.create(issue=issue, label=label, project=project, deleted_at=deleted_at)
        IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project, deleted_at=deleted_at)

    view = IntakeIssueListCreateAPIEndpoint()
    view.kwargs = {"slug": workspace.slug, "project_id": project.id}
    view.request = APIRequestFactory().get("/", {"fields": fields, "expand": expand})
    view.request.user = create_user
    # Exclude the fixed project, intake and guest checks. Count loading and serializing the page.
    items = view.get_queryset()
    with django_assert_num_queries(query_count):
        rows = IntakeIssueSerializer(
            items, many=True, fields=view.fields, expand=view.expand, context={"request": view.request}
        ).data

    assert len(rows) == 2
    assert all(row["inbox"] == str(intake.id) for row in rows)
    if fields:
        assert all(set(row) == set(fields.split(",")) for row in rows)
    if expand == "project":
        assert all(row["project"]["identifier"] == project.identifier for row in rows)
    if not fields or "issue_detail" in fields:
        details = {row["issue_detail"]["name"]: row["issue_detail"] for row in rows}
        assert details["Linked"]["state"]["name"] == state.name
        assert details["Linked"]["labels"] == [label.id]
        assert details["Linked"]["assignees"] == [create_user.id]
        assert details["Empty"]["labels"] == []
        assert details["Empty"]["assignees"] == []
