# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""notifications: each activity's email is decided by its own preference. A state change or a
comment the user opted out of must not be emailed because "property changes" is on."""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.serializers.json import DjangoJSONEncoder

from plane.app.serializers import IssueActivitySerializer
from plane.bgtasks.notification_task import notifications
from plane.db.models import (
    EmailNotificationLog,
    Issue,
    IssueActivity,
    IssueComment,
    IssueSubscriber,
    Notification,
    Project,
    ProjectMember,
    State,
    User,
    UserNotificationPreference,
    WorkspaceMember,
)

pytestmark = pytest.mark.unit

ADMIN, MEMBER = 20, 15

ONLY_PROPERTY_CHANGE = dict(property_change=True, state_change=False, issue_completed=False, comment=False)


def _reraise(error):
    raise error


@pytest.fixture(autouse=True)
def raise_task_errors():
    # The task logs and swallows errors; re-raise so "no email" can't pass on a crash.
    with patch("plane.bgtasks.notification_task.log_exception", side_effect=_reraise):
        yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Prefs", identifier="PRF", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    return project


@pytest.fixture
def states(project):
    def make(name, group, default=False):
        return State.objects.create(
            name=name, group=group, default=default, project=project, workspace=project.workspace
        )

    return {
        "todo": make("Todo", "unstarted", default=True),
        "in_progress": make("In Progress", "started"),
        "done": make("Done", "completed"),
    }


@pytest.fixture
def actor(project):
    unique_id = uuid4().hex[:8]
    user = User.objects.create(email=f"actor-{unique_id}@plane.so", username=f"actor_{unique_id}")
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=MEMBER)
    ProjectMember.objects.create(project=project, member=user, workspace=project.workspace, role=MEMBER)
    return user


@pytest.fixture
def issue(project, states, create_user):
    issue = Issue(name="Work item", project=project, workspace=project.workspace, state=states["todo"])
    issue.save(created_by_id=create_user.id)
    IssueSubscriber.objects.get_or_create(
        issue=issue, project=project, workspace=project.workspace, subscriber=create_user
    )
    return issue


def _set_preferences(user, **values):
    UserNotificationPreference.objects.filter(user=user).update(**values)


def _run(issue, actor, type, activity, requested_data, current_instance=None):
    notifications(
        type=type,
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        actor_id=str(actor.id),
        subscriber=False,
        issue_activities_created=json.dumps(IssueActivitySerializer([activity], many=True).data, cls=DjangoJSONEncoder),
        requested_data=json.dumps(requested_data),
        current_instance=json.dumps(current_instance) if current_instance is not None else None,
    )


def _change_state(issue, actor, new_state):
    old_state = issue.state
    activity = IssueActivity.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        actor=actor,
        verb="updated",
        field="state",
        comment="updated the state to",
        old_value=old_state.name,
        new_value=new_state.name,
        old_identifier=old_state.id,
        new_identifier=new_state.id,
    )
    _run(
        issue,
        actor,
        "issue.activity.updated",
        activity,
        {"state_id": str(new_state.id)},
        current_instance={"state_id": str(old_state.id)},
    )


def _change_priority(issue, actor):
    activity = IssueActivity.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        actor=actor,
        verb="updated",
        field="priority",
        comment="updated the priority to",
        old_value="none",
        new_value="high",
    )
    _run(
        issue,
        actor,
        "issue.activity.updated",
        activity,
        {"priority": "high"},
        current_instance={"priority": "none"},
    )


def _comment(issue, actor):
    html = "<p>A comment</p>"
    comment = IssueComment.objects.create(
        issue=issue, project=issue.project, workspace=issue.workspace, actor=actor, comment_html=html
    )
    activity = IssueActivity.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        actor=actor,
        verb="created",
        field="comment",
        comment="created a comment",
        new_value=html,
        new_identifier=comment.id,
        issue_comment=comment,
    )
    _run(issue, actor, "comment.activity.created", activity, {"id": str(comment.id), "comment_html": html})


def _emailed(user, issue):
    return EmailNotificationLog.objects.filter(receiver=user, entity_identifier=issue.id).exists()


def _notified_in_app(user, issue):
    return Notification.objects.filter(receiver=user, entity_identifier=issue.id).exists()


def test_state_change_not_emailed_when_only_property_change_is_on(issue, states, actor, create_user):
    _set_preferences(create_user, **ONLY_PROPERTY_CHANGE)

    _change_state(issue, actor, states["in_progress"])

    assert not _emailed(create_user, issue)
    # The in-app notification is not governed by these email preferences
    assert _notified_in_app(create_user, issue)


def test_comment_not_emailed_when_only_property_change_is_on(issue, actor, create_user):
    _set_preferences(create_user, **ONLY_PROPERTY_CHANGE)

    _comment(issue, actor)

    assert not _emailed(create_user, issue)
    assert _notified_in_app(create_user, issue)


def test_property_change_still_emailed_when_only_property_change_is_on(issue, actor, create_user):
    _set_preferences(create_user, **ONLY_PROPERTY_CHANGE)

    _change_priority(issue, actor)

    assert _emailed(create_user, issue)


@pytest.mark.parametrize(("new_state", "expected"), [("in_progress", False), ("done", True)])
def test_issue_completed_only_emails_moves_to_a_completed_state(issue, states, actor, create_user, new_state, expected):
    _set_preferences(create_user, property_change=True, state_change=False, issue_completed=True, comment=False)

    _change_state(issue, actor, states[new_state])

    assert _emailed(create_user, issue) is expected


@pytest.mark.parametrize(
    ("preferences", "action", "expected"),
    [
        (dict(state_change=True), "state", True),
        (dict(comment=True), "comment", True),
        (dict(property_change=False), "priority", False),
        (dict(property_change=False, state_change=False, issue_completed=False, comment=False), "state", False),
        (dict(property_change=False, state_change=False, issue_completed=False, comment=False), "comment", False),
    ],
)
def test_each_activity_follows_its_own_preference(issue, states, actor, create_user, preferences, action, expected):
    _set_preferences(create_user, **{**ONLY_PROPERTY_CHANGE, **preferences})

    if action == "state":
        _change_state(issue, actor, states["in_progress"])
    elif action == "comment":
        _comment(issue, actor)
    else:
        _change_priority(issue, actor)

    assert _emailed(create_user, issue) is expected
