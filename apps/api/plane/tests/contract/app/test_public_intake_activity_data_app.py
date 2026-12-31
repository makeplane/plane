# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A public intake submission only forwards its validated fields to the activity worker."""

import json
from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import DeployBoard, Intake, Project, ProjectMember


@pytest.fixture
def board(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="PIA", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20, is_active=True)
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace)
    board = DeployBoard.objects.create(
        entity_name="project", entity_identifier=project.id, project=project, workspace=workspace, intake=intake
    )
    return {"anchor": board.anchor, "intake": intake, "member": create_user}


@pytest.mark.contract
@pytest.mark.django_db
def test_intake_submission_does_not_forward_assignee_ids_to_activity(session_client, board):
    with mock.patch("plane.space.views.intake.issue_activity") as issue_activity:
        response = session_client.post(
            f"/api/public/anchor/{board['anchor']}/intakes/{board['intake'].id}/intake-issues/",
            {"issue": {"name": "Request", "priority": "low"}, "assignee_ids": [str(board["member"].id)]},
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    requested_data = json.loads(issue_activity.delay.call_args.kwargs["requested_data"])
    assert "assignee_ids" not in requested_data
    assert requested_data["name"] == "Request"
