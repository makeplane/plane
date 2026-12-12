# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The public board issue list ignores filters on data the board does not publish."""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    DeployBoard,
    Intake,
    IntakeIssue,
    Issue,
    IssueSubscriber,
    Project,
    State,
)


@pytest.fixture
def board(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="PBF", workspace=workspace, created_by=create_user)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)
    subscribed = Issue.objects.create(name="Subscribed", workspace=workspace, project=project, state=state)
    other = Issue.objects.create(name="Other", workspace=workspace, project=project, state=state)
    IssueSubscriber.objects.create(issue=subscribed, subscriber=create_user, project=project, workspace=workspace)
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace)
    IntakeIssue.objects.create(intake=intake, issue=other, project=project, workspace=workspace, status=-2)
    board = DeployBoard.objects.create(
        entity_name="project", entity_identifier=project.id, project=project, workspace=workspace
    )
    return {"anchor": board.anchor, "user": create_user}


def _names(anchor, query):
    response = APIClient().get(f"/api/public/anchor/{anchor}/issues/?{query}")
    assert response.status_code == status.HTTP_200_OK, response.data
    return {row["name"] for row in response.data["results"]}


@pytest.mark.contract
@pytest.mark.django_db
class TestPublicBoardIssueFilters:
    def test_subscriber_filter_is_ignored(self, board):
        assert _names(board["anchor"], f"subscriber={board['user'].id}") == {"Subscribed", "Other"}

    def test_mentions_filter_is_ignored(self, board):
        assert _names(board["anchor"], f"mentions={board['user'].id}") == {"Subscribed", "Other"}

    @pytest.mark.parametrize("param", ["intake_status", "inbox_status"])
    def test_intake_status_filters_are_ignored(self, board, param):
        assert _names(board["anchor"], f"{param}=-2") == {"Subscribed", "Other"}

    def test_public_filters_still_work(self, board):
        assert _names(board["anchor"], "priority=none") == {"Subscribed", "Other"}
        assert _names(board["anchor"], "priority=urgent") == set()
