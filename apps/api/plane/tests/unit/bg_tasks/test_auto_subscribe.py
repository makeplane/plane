# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which of a user's own actions subscribe them to a work item (UserNotificationPreference.auto_subscribe_*)."""

import json
import uuid
from unittest import mock

import pytest
from django.utils import timezone

from plane.bgtasks.issue_activities_task import issue_activity
from plane.bgtasks.notification_task import notifications
from plane.db.models import (
    Issue,
    IssueActivity,
    IssueAssignee,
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


def _assign(scope, before, after, notify=False):
    # notify=True also runs the notifications task synchronously, like the app does after an update
    with mock.patch(
        "plane.bgtasks.issue_activities_task.notifications.delay", side_effect=lambda **kw: notifications(**kw)
    ):
        issue_activity(
            type="issue.activity.updated",
            requested_data=json.dumps({"assignee_ids": [str(user.id) for user in after]}),
            current_instance=json.dumps({"assignee_ids": [str(user.id) for user in before]}),
            issue_id=str(scope["issue"].id),
            actor_id=str(scope["actor"].id),
            project_id=str(scope["project"].id),
            epoch=int(timezone.now().timestamp()),
            notification=notify,
        )


def _subscribe(scope, user, is_manual=False):
    IssueSubscriber.objects.create(
        issue=scope["issue"],
        project=scope["project"],
        workspace=scope["workspace"],
        subscriber=user,
        is_manual=is_manual,
    )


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


def test_actor_without_preference_row_has_default(scope):
    UserNotificationPreference.objects.filter(user=scope["actor"]).delete(soft=False)
    _notify(scope, "issue.activity.updated")
    assert _subscribed(scope, scope["actor"])


def test_new_description_mention_subscribes_when_on(scope):
    _notify(
        scope,
        "issue.activity.updated",
        requested={"description_html": _mention(scope["teammate"])},
        current={"description_html": ""},
    )
    assert _subscribed(scope, scope["teammate"])


def test_new_description_mention_skipped_when_off(scope):
    _prefs(scope["teammate"], auto_subscribe_mention=False)
    _notify(
        scope,
        "issue.activity.updated",
        requested={"description_html": _mention(scope["teammate"])},
        current={"description_html": ""},
    )
    assert not _subscribed(scope, scope["teammate"])


@pytest.mark.parametrize("mention_setting_on", [True, False])
def test_new_comment_mention_follows_setting(scope, mention_setting_on):
    _prefs(scope["teammate"], auto_subscribe_mention=mention_setting_on)
    activity = {
        "issue_comment": str(uuid.uuid4()),
        "new_value": _mention(scope["teammate"]),
        "old_value": None,
        "issue_detail": {"id": str(scope["issue"].id)},
    }
    _notify(scope, "comment.activity.created", activities=[activity])
    assert _subscribed(scope, scope["teammate"]) is mention_setting_on


def test_new_assignee_subscribed_when_on(scope):
    _assign(scope, before=[], after=[scope["teammate"]])
    assert _subscribed(scope, scope["teammate"])


def test_new_assignee_not_subscribed_when_off_but_activity_recorded(scope):
    _prefs(scope["teammate"], auto_subscribe_assign=False)
    _assign(scope, before=[], after=[scope["teammate"]])
    assert not _subscribed(scope, scope["teammate"])
    assert IssueActivity.objects.filter(
        issue=scope["issue"], field="assignees", new_identifier=scope["teammate"].id
    ).exists()


def test_unassigned_user_unsubscribed_when_on(scope):
    _prefs(scope["teammate"], auto_unsubscribe_unassign=True)
    _subscribe(scope, scope["teammate"])
    _assign(scope, before=[scope["teammate"]], after=[])
    assert not _subscribed(scope, scope["teammate"])


def test_unassign_keeps_subscription_by_default(scope):
    _subscribe(scope, scope["teammate"])
    _assign(scope, before=[scope["teammate"]], after=[])
    assert _subscribed(scope, scope["teammate"])


def test_unassign_keeps_manual_subscription(scope):
    _prefs(scope["teammate"], auto_unsubscribe_unassign=True)
    _subscribe(scope, scope["teammate"], is_manual=True)
    _assign(scope, before=[scope["teammate"]], after=[])
    assert _subscribed(scope, scope["teammate"])


def test_self_unassign_is_not_resubscribed_by_edit_trigger(scope):
    _prefs(scope["actor"], auto_unsubscribe_unassign=True)
    _subscribe(scope, scope["actor"])
    _assign(scope, before=[scope["actor"]], after=[], notify=True)
    assert not _subscribed(scope, scope["actor"])


def test_self_unassign_with_setting_off_behaves_as_today(scope):
    _assign(scope, before=[scope["actor"]], after=[], notify=True)
    assert _subscribed(scope, scope["actor"])


def test_unchanged_description_mention_does_not_resubscribe(scope):
    html = {"description_html": _mention(scope["teammate"])}
    _notify(scope, "issue.activity.updated", requested=html, current=html)
    assert not _subscribed(scope, scope["teammate"])


def test_unchanged_comment_mention_does_not_resubscribe(scope):
    mention = _mention(scope["teammate"])
    activity = {
        "issue_comment": str(uuid.uuid4()),
        "new_value": mention + "<p>edited</p>",
        "old_value": mention,
        "issue_detail": {"id": str(scope["issue"].id)},
    }
    _notify(scope, "comment.activity.updated", activities=[activity])
    assert not _subscribed(scope, scope["teammate"])


def test_mentioned_creator_subscribed_even_with_create_off(scope):
    Issue.objects.filter(pk=scope["issue"].pk).update(created_by=scope["teammate"])
    _prefs(scope["teammate"], auto_subscribe_create=False)
    _notify(
        scope,
        "issue.activity.updated",
        requested={"description_html": _mention(scope["teammate"])},
        current={"description_html": ""},
    )
    assert _subscribed(scope, scope["teammate"])


def test_mentioned_assignee_subscribed_even_with_assign_off(scope):
    IssueAssignee.objects.create(
        issue=scope["issue"], assignee=scope["teammate"], project=scope["project"], workspace=scope["workspace"]
    )
    _prefs(scope["teammate"], auto_subscribe_assign=False)
    _notify(
        scope,
        "issue.activity.updated",
        requested={"description_html": _mention(scope["teammate"])},
        current={"description_html": ""},
    )
    assert _subscribed(scope, scope["teammate"])
