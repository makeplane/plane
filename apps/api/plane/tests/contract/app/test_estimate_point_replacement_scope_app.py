# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deleting an estimate point moves its work items only to another point of the same estimate.

``DELETE .../estimates/<estimate_id>/estimate-points/<estimate_point_id>/`` takes ``new_estimate_id``
from the body and wrote it onto the work items of the deleted point without checking it, so they could
end up on a point of another estimate, project or workspace. The point being deleted was also looked up
only after the work items had been updated. Both points are now resolved within the estimate in the URL
before anything is written.
"""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import Estimate, EstimatePoint, Issue, Project, ProjectMember, User, Workspace, WorkspaceMember

REPLACEMENT_NOT_FOUND = {"error": "Replacement estimate point not found"}


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def activity():
    with patch("plane.app.views.estimate.base.issue_activity") as issue_activity:
        yield issue_activity.delay


def _project(workspace, user):
    project = Project.objects.create(
        name=uuid4().hex, identifier=uuid4().hex[:5].upper(), workspace=workspace, created_by=user
    )
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=20)
    return project


def _estimate(project, values):
    estimate = Estimate.objects.create(name=uuid4().hex, type="categories", project=project)
    points = [
        EstimatePoint.objects.create(estimate=estimate, project=project, key=key, value=value)
        for key, value in enumerate(values, start=1)
    ]
    return estimate, points


@pytest.fixture
def board(workspace, create_user):
    """An estimate with points S, M, L (keys 1-3) and a work item on S."""
    project = _project(workspace, create_user)
    estimate, points = _estimate(project, ["S", "M", "L"])
    issue = Issue.objects.create(name="Work item", workspace=workspace, project=project, estimate_point=points[0])
    return {"estimate": estimate, "points": points, "issue": issue}


@pytest.fixture
def other_estimate_point(board):
    _, points = _estimate(board["estimate"].project, ["XS"])
    return points[0]


@pytest.fixture
def other_project_point(workspace, create_user):
    _, points = _estimate(_project(workspace, create_user), ["XS"])
    return points[0]


@pytest.fixture
def other_workspace_point(db):
    owner = User.objects.create(email=f"{uuid4().hex[:8]}@plane.so", username=uuid4().hex)
    workspace = Workspace.objects.create(name="Other", owner=owner, slug=f"other-{uuid4().hex[:8]}")
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20)
    _, points = _estimate(_project(workspace, owner), ["XS"])
    return points[0]


def _delete(client, estimate, point_id, **body):
    url = (
        f"/api/workspaces/{estimate.workspace.slug}/projects/{estimate.project_id}"
        f"/estimates/{estimate.id}/estimate-points/{point_id}/"
    )
    return client.delete(url, body, format="json")


def _assert_unchanged(board, activity):
    """The work item keeps its point, no point is deleted or re-keyed, and no activity is queued."""
    board["issue"].refresh_from_db()
    assert board["issue"].estimate_point_id == board["points"][0].id
    assert set(EstimatePoint.objects.filter(estimate=board["estimate"]).values_list("id", "key")) == {
        (point.id, point.key) for point in board["points"]
    }
    activity.assert_not_called()


@pytest.mark.contract
class TestEstimatePointReplacementScope:
    @pytest.mark.parametrize("replacement", ["other_workspace_point", "other_project_point", "other_estimate_point"])
    def test_replacement_from_elsewhere_is_rejected(self, request, session_client, board, activity, replacement):
        replacement = request.getfixturevalue(replacement)
        response = _delete(
            session_client, board["estimate"], board["points"][0].id, new_estimate_id=str(replacement.id)
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == REPLACEMENT_NOT_FOUND
        _assert_unchanged(board, activity)

    def test_point_cannot_replace_itself(self, session_client, board, activity):
        point = board["points"][0]
        response = _delete(session_client, board["estimate"], point.id, new_estimate_id=str(point.id))
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == REPLACEMENT_NOT_FOUND
        _assert_unchanged(board, activity)

    @pytest.mark.parametrize(
        "replacement",
        ["00000000-0000-4000-8000-000000000000", "not-a-uuid", ["x"], {"a": 1}],
        ids=["unknown", "not-a-uuid", "list", "dict"],
    )
    def test_unknown_or_malformed_replacement_is_rejected(self, session_client, board, activity, replacement):
        response = _delete(session_client, board["estimate"], board["points"][0].id, new_estimate_id=replacement)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == REPLACEMENT_NOT_FOUND
        _assert_unchanged(board, activity)

    def test_replacement_from_same_estimate_moves_work_items(self, session_client, board, activity):
        small, medium, large = board["points"]
        response = _delete(session_client, board["estimate"], small.id, new_estimate_id=str(medium.id))
        assert response.status_code == status.HTTP_200_OK
        assert sorted((point["id"], point["key"]) for point in response.json()) == sorted(
            [(str(medium.id), 1), (str(large.id), 2)]
        )
        board["issue"].refresh_from_db()
        assert board["issue"].estimate_point_id == medium.id
        assert not EstimatePoint.objects.filter(pk=small.id).exists()
        activity.assert_called_once()
        assert json.loads(activity.call_args.kwargs["requested_data"]) == {"estimate_point": str(medium.id)}
        assert json.loads(activity.call_args.kwargs["current_instance"]) == {"estimate_point": str(small.id)}

    def test_no_replacement_deletes_point(self, session_client, board, activity):
        small, medium, large = board["points"]
        response = _delete(session_client, board["estimate"], small.id)
        assert response.status_code == status.HTTP_200_OK
        assert sorted((point["id"], point["key"]) for point in response.json()) == sorted(
            [(str(medium.id), 1), (str(large.id), 2)]
        )
        assert not EstimatePoint.objects.filter(pk=small.id).exists()
        activity.assert_called_once()
        assert json.loads(activity.call_args.kwargs["requested_data"]) == {"estimate_point": None}
        assert json.loads(activity.call_args.kwargs["current_instance"]) == {"estimate_point": str(small.id)}

    def test_point_outside_url_estimate_is_not_found(self, session_client, board, other_estimate_point, activity):
        issue = Issue.objects.create(
            name="Other work item",
            workspace=other_estimate_point.workspace,
            project=other_estimate_point.project,
            estimate_point=other_estimate_point,
        )
        response = _delete(
            session_client, board["estimate"], other_estimate_point.id, new_estimate_id=str(board["points"][1].id)
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {"error": "Estimate point not found"}
        issue.refresh_from_db()
        assert issue.estimate_point_id == other_estimate_point.id
        assert EstimatePoint.objects.filter(pk=other_estimate_point.id).exists()
        activity.assert_not_called()
