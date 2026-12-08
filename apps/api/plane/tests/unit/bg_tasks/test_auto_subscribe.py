# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which of a user's own actions subscribe them to a work item (UserNotificationPreference.auto_subscribe_*)."""

import json

import pytest

from plane.bgtasks.notification_task import notifications
from plane.db.models import (
    Issue,
    IssueSubscriber,
    Project,
    ProjectMember,
    State,
    User,
    UserNotificationPreference,
    WorkspaceMember,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def scope(db, workspace, create_user):
    project = Project.objects.create(name="Auto", identifier="AUTO", workspace=workspace, created_by=create_user)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)
    issue = Issue.objects.create(name="Auto issue", project=project, workspace=workspace, state=state)

    teammate = User.objects.create(email="teammate@plane.so", username="teammate", display_name="teammate")
    WorkspaceMember.objects.create(workspace=workspace, member=teammate, role=15)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    ProjectMember.objects.create(project=project, workspace=workspace, member=teammate, role=15)

    return {
        "workspace": workspace,
        "project": project,
        "state": state,
        "issue": issue,
        "actor": create_user,
        "teammate": teammate,
    }


def _prefs(user, **fields):
    UserNotificationPreference.objects.filter(user=user).update(**fields)


def _subscribed(scope, user):
    return IssueSubscriber.objects.filter(issue=scope["issue"], subscriber=user).exists()


def _mention(user):
    return f'<mention-component entity_name="user_mention" entity_identifier="{user.id}"></mention-component>'


def _notify(scope, type, requested=None, current=None, activities=(), actor=None):
    notifications(
        type=type,
        issue_id=str(scope["issue"].id),
        project_id=str(scope["project"].id),
        actor_id=str((actor or scope["actor"]).id),
        subscriber=True,
        issue_activities_created=json.dumps(list(activities)),
        requested_data=json.dumps(requested or {}),
        current_instance=json.dumps(current) if current is not None else None,
    )


@pytest.mark.parametrize(
    "type, field",
    [
        ("issue.activity.created", "auto_subscribe_create"),
        ("intake.activity.created", "auto_subscribe_create"),
        ("issue.activity.updated", "auto_subscribe_edit"),
        ("link.activity.created", "auto_subscribe_edit"),
        ("comment.activity.created", "auto_subscribe_comment"),
    ],
)
def test_actor_follows_item_only_when_its_trigger_is_on(scope, type, field):
    # only the trigger under test is off; a wrong type -> field mapping would still subscribe
    _prefs(scope["actor"], **{field: False})
    _notify(scope, type)
    assert not _subscribed(scope, scope["actor"])

    _prefs(scope["actor"], **{field: True})
    _notify(scope, type)
    assert _subscribed(scope, scope["actor"])


def test_actor_without_preference_row_behaves_as_today(scope):
    UserNotificationPreference.objects.filter(user=scope["actor"]).delete(soft=False)
    _notify(scope, "issue.activity.updated")
    assert _subscribed(scope, scope["actor"])
