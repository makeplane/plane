# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every change of a work item is part of its activity, and everything else of its log."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.bgtasks.issue_activities_task import issue_activity
from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import WORK_ITEM_LOG_FLAG_CODE
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueActivity,
    IssueLog,
    Project,
    ProjectMember,
    ProjectTimeTrackingSetting,
    User,
)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Log", identifier="LOG", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    ProjectTimeTrackingSetting.objects.create(project=project, workspace=workspace, is_enabled=True)
    return project


@pytest.fixture
def issue(project):
    return Issue.objects.create(name="item", project=project)


@pytest.fixture
def url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}"


def _log_events(client, url):
    response = client.get(f"{url}/logs/")
    assert response.status_code == status.HTTP_200_OK, response.data
    return [row["event"] for row in response.data]


def _changes(issue):
    rows = IssueActivity.objects.filter(issue=issue).order_by("created_at")
    return [(row.field, row.verb, row.old_value, row.new_value) for row in rows]


@pytest.mark.contract
@pytest.mark.django_db
def test_opening_a_work_item_is_recorded_once_per_half_hour(session_client, url, issue):
    for _ in range(2):
        assert session_client.post(f"{url}/logs/view/").status_code == status.HTTP_204_NO_CONTENT
    assert _log_events(session_client, url) == ["viewed"]

    IssueLog.objects.filter(issue=issue).update(created_at=timezone.now() - timedelta(minutes=31))
    session_client.post(f"{url}/logs/view/")

    assert _log_events(session_client, url) == ["viewed", "viewed"]
    # opening is not a change
    assert _changes(issue) == []


@pytest.mark.contract
@pytest.mark.django_db
def test_timer_steps_go_to_the_log_and_the_logged_time_to_the_activity(session_client, url, issue):
    for step in ("start", "pause", "start", "stop"):
        response = session_client.post(f"{url}/time-logs/timer/{step}/", {}, format="json")
        assert response.status_code < 300, response.data
    session_client.post(f"{url}/time-logs/timer/start/", {}, format="json")
    session_client.post(f"{url}/time-logs/timer/cancel/", {}, format="json")

    assert _log_events(session_client, url) == [
        "timer_started",
        "timer_paused",
        "timer_resumed",
        "timer_started",
        "timer_cancelled",
    ]
    assert [row[:2] for row in _changes(issue)] == [("worklog", "created")]


@pytest.mark.contract
@pytest.mark.django_db
def test_adding_editing_and_deleting_a_time_log_is_activity(session_client, url, issue):
    created = session_client.post(f"{url}/time-logs/", {"duration_seconds": 600}, format="json")
    assert created.status_code == status.HTTP_201_CREATED, created.data
    detail = f"{url}/time-logs/{created.data['id']}/"
    session_client.patch(detail, {"duration_seconds": 900, "description": "review"}, format="json")
    assert session_client.delete(detail).status_code == status.HTTP_204_NO_CONTENT

    assert _changes(issue) == [
        ("worklog", "created", None, "600"),
        ("worklog", "updated", "600", "900"),
        ("worklog_description", "updated", "", "review"),
        ("worklog", "deleted", "900", None),
    ]


@pytest.mark.contract
@pytest.mark.django_db
def test_spend_and_extra_estimate_values_are_activity(session_client, url, project, issue):
    # Time and cost spend come from logged time and cannot be edited, so manual spend is set on a points estimate.
    estimate = Estimate.objects.create(name="Points", project=project, type="points", last_used=True)
    point = EstimatePoint.objects.create(estimate=estimate, project=project, key=0, value="3")

    session_client.put(f"{url}/spend-values/{estimate.id}/", {"estimate_point_id": str(point.id)}, format="json")
    # saving the same value again changes nothing
    session_client.put(f"{url}/spend-values/{estimate.id}/", {"estimate_point_id": str(point.id)}, format="json")
    session_client.put(f"{url}/spend-values/{estimate.id}/", {"estimate_point_id": None}, format="json")
    session_client.put(f"{url}/estimate-values/{estimate.id}/", {"estimate_point_id": str(point.id)}, format="json")
    session_client.put(f"{url}/estimate-values/{estimate.id}/", {"estimate_point_id": None}, format="json")

    assert _changes(issue) == [
        ("spend", "updated", None, "3"),
        ("spend", "removed", "3", None),
        ("estimate_value", "updated", None, "3"),
        ("estimate_value", "removed", "3", None),
    ]
    assert {row.new_identifier for row in IssueActivity.objects.filter(issue=issue)} == {estimate.id}


@pytest.mark.contract
@pytest.mark.django_db
def test_extra_sections_and_a_removed_estimate_are_activity(create_user, project, issue):
    estimate = Estimate.objects.create(name="Points", project=project, type="points", last_used=True)
    point = EstimatePoint.objects.create(estimate=estimate, project=project, key=0, value="3")

    def update(requested, current):
        issue_activity(
            type="issue.activity.updated",
            requested_data=json.dumps(requested),
            current_instance=json.dumps(current),
            issue_id=str(issue.id),
            actor_id=str(create_user.id),
            project_id=str(project.id),
            epoch=int(timezone.now().timestamp()),
        )

    update({"technical_notes_html": "<p>a</p>"}, {"technical_notes_html": "<p></p>"})
    # consecutive edits by one person stay one entry
    update({"technical_notes_html": "<p>ab</p>"}, {"technical_notes_html": "<p>a</p>"})
    update({"agent_instructions_html": "<p>b</p>"}, {"agent_instructions_html": "<p></p>"})
    update({"estimate_point": None}, {"estimate_point": str(point.id)})

    assert [row[:2] for row in _changes(issue)] == [
        ("technical_notes", "updated"),
        ("agent_instructions", "updated"),
        ("estimate_points", "removed"),
    ]


@pytest.mark.contract
@pytest.mark.django_db
def test_subscribing_and_reactions_are_listed_in_the_log_only(session_client, url, workspace, project, issue):
    assert session_client.post(f"{url}/subscribe/").status_code == status.HTTP_201_CREATED
    assert session_client.delete(f"{url}/subscribe/").status_code == status.HTTP_204_NO_CONTENT
    for field, verb in (("reaction", "created"), ("comment", "created"), ("comment", "deleted"), ("name", "updated")):
        IssueActivity.objects.create(
            issue=issue, project=project, workspace=workspace, field=field, verb=verb, new_value="128077"
        )

    log = session_client.get(f"{url}/logs/").data
    history = session_client.get(f"{url}/history/?activity_type=issue-property").data

    assert [row["event"] for row in log] == ["subscribed", "unsubscribed", "reaction_added", "comment_deleted"]
    assert [row["value"] for row in log] == [None, None, "128077", None]
    # no row is in both lists
    assert [row["field"] for row in history] == ["name"]


@pytest.mark.contract
@pytest.mark.django_db
def test_a_workspace_without_the_log_records_and_shows_none(session_client, url, issue):
    FeatureFlag.objects.update_or_create(
        code=WORK_ITEM_LOG_FLAG_CODE, defaults={"name": "log", "limit_type": "boolean", "is_active": True}
    )

    assert session_client.post(f"{url}/logs/view/").status_code == status.HTTP_403_FORBIDDEN
    assert session_client.get(f"{url}/logs/").status_code == status.HTTP_403_FORBIDDEN
    session_client.post(f"{url}/time-logs/timer/start/", {}, format="json")
    session_client.post(f"{url}/time-logs/timer/stop/", {}, format="json")

    assert not IssueLog.objects.exists()
    # changes are recorded whatever the plan
    assert [row[:2] for row in _changes(issue)] == [("worklog", "created")]


@pytest.mark.contract
@pytest.mark.django_db
def test_a_guest_cannot_read_the_log_of_a_work_item_hidden_from_them(api_client, url, workspace, project):
    guest = User.objects.create(email="guest@plane.so", username="guest")
    ProjectMember.objects.create(project=project, member=guest, workspace=workspace, role=5)
    api_client.force_authenticate(user=guest)

    assert api_client.get(f"{url}/logs/").status_code == status.HTTP_403_FORBIDDEN
    assert api_client.post(f"{url}/logs/view/").status_code == status.HTTP_403_FORBIDDEN
    assert not IssueLog.objects.exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_gaining_a_sub_work_item_records_the_values_it_clears(project, issue):
    estimate = Estimate.objects.create(name="Points", project=project, type="points", last_used=True)
    point = EstimatePoint.objects.create(estimate=estimate, project=project, key=0, value="3")
    Issue.objects.filter(pk=issue.pk).update(estimate_point=point)

    Issue.objects.create(name="child", project=project, parent=issue)

    assert _changes(issue) == [("estimate_points", "removed", "3", None)]
