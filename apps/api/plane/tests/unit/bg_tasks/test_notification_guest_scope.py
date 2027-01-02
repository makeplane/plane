# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""notifications: project guests on a project with guest_view_all_features off only get
notifications, email logs and mention subscriptions for work items they created."""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection

from plane.app.serializers import IssueActivitySerializer
from plane.bgtasks.notification_task import notifications
from plane.db.models import (
    EmailNotificationLog,
    Issue,
    IssueActivity,
    IssueComment,
    IssueMention,
    IssueSubscriber,
    Notification,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)

pytestmark = pytest.mark.unit

ADMIN, MEMBER, GUEST = 20, 15, 5


def _reraise(error):
    raise error


@pytest.fixture(autouse=True)
def raise_task_errors():
    # The task logs and swallows errors; re-raise so "nothing was created" can't pass on a crash.
    with patch("plane.bgtasks.notification_task.log_exception", side_effect=_reraise):
        yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Notify", identifier="NTF", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    State.objects.create(name="Backlog", group="backlog", default=True, project=project, workspace=workspace)
    return project


@pytest.fixture
def make_member(db, workspace, project):
    def make(project_role):
        unique_id = uuid4().hex[:8]
        user = User.objects.create(email=f"user-{unique_id}@plane.so", username=f"user_{unique_id}")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=project_role)
        return user

    return make


def _make_issue(project, author):
    issue = Issue(name="Work item", project=project, workspace=project.workspace)
    issue.save(created_by_id=author.id)
    return issue


def _mention(*users):
    return "".join(
        f'<mention-component entity_name="user_mention" entity_identifier="{user.id}"></mention-component>'
        for user in users
    )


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


def _comment(issue, actor, html):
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


def _describe(issue, actor, html):
    activity = IssueActivity.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        actor=actor,
        verb="updated",
        field="description",
        comment="updated the description to",
        new_value=html,
    )
    _run(
        issue,
        actor,
        "issue.activity.updated",
        activity,
        {"description_html": html},
        current_instance={"description_html": "<p></p>"},
    )


def _notified(user, issue):
    return {
        "notification": Notification.objects.filter(receiver=user, entity_identifier=issue.id).exists(),
        "email": EmailNotificationLog.objects.filter(receiver=user, entity_identifier=issue.id).exists(),
        "subscribed": IssueSubscriber.objects.filter(subscriber=user, issue=issue).exists(),
    }


NOTHING = {"notification": False, "email": False, "subscribed": False}
EVERYTHING = {"notification": True, "email": True, "subscribed": True}


def test_comment_mention_skips_guest_on_other_members_work_item(project, make_member):
    author, commenter, guest, member = make_member(MEMBER), make_member(MEMBER), make_member(GUEST), make_member(MEMBER)
    issue = _make_issue(project, author)

    _comment(issue, commenter, f"<p>{_mention(guest, member)}</p>")

    assert _notified(guest, issue) == NOTHING
    assert _notified(member, issue) == EVERYTHING


def test_description_mention_skips_guest_on_other_members_work_item(project, make_member, create_user):
    guest, member = make_member(GUEST), make_member(MEMBER)
    issue = _make_issue(project, create_user)

    _describe(issue, create_user, f"<p>{_mention(guest, member)}</p>")

    assert _notified(guest, issue) == NOTHING
    assert Notification.objects.filter(receiver=member, entity_identifier=issue.id).exists()
    assert IssueSubscriber.objects.filter(subscriber=member, issue=issue).exists()
    # The mention itself is still recorded
    assert IssueMention.objects.filter(issue=issue, mention=guest).exists()


@pytest.mark.parametrize("other_subscriber", [True, False])
def test_description_mention_emails_only_the_mentioned_user(project, make_member, create_user, other_subscriber):
    guest, member = make_member(GUEST), make_member(MEMBER)
    issue = _make_issue(project, create_user)
    if other_subscriber:
        watcher = make_member(MEMBER)
        IssueSubscriber.objects.create(issue=issue, project=project, workspace=project.workspace, subscriber=watcher)

    _describe(issue, create_user, f"<p>{_mention(guest, member)}</p>")

    # Foreign keys are deferred; check now so a receiver that isn't a user fails here, not at teardown
    connection.check_constraints()
    receivers = set(EmailNotificationLog.objects.filter(entity_identifier=issue.id).values_list("receiver", flat=True))
    assert receivers == {member.id}


def test_existing_guest_subscription_gets_nothing_on_later_comment(project, make_member, create_user):
    guest, member = make_member(GUEST), make_member(MEMBER)
    issue = _make_issue(project, create_user)
    for user in (guest, member):
        IssueSubscriber.objects.create(issue=issue, project=project, workspace=project.workspace, subscriber=user)

    _comment(issue, create_user, "<p>A later update</p>")

    assert _notified(guest, issue) == {"notification": False, "email": False, "subscribed": True}
    assert _notified(member, issue) == EVERYTHING


def test_guest_notified_on_own_work_item(project, make_member, create_user):
    guest = make_member(GUEST)
    issue = _make_issue(project, guest)

    _comment(issue, create_user, f"<p>{_mention(guest)}</p>")

    assert Notification.objects.filter(receiver=guest, entity_identifier=issue.id).exists()
    assert EmailNotificationLog.objects.filter(receiver=guest, entity_identifier=issue.id).exists()


@pytest.mark.parametrize("role", [ADMIN, MEMBER])
def test_admins_and_members_notified_on_other_members_work_item(project, make_member, role):
    author, commenter, user = make_member(MEMBER), make_member(MEMBER), make_member(role)
    issue = _make_issue(project, author)

    _comment(issue, commenter, f"<p>{_mention(user)}</p>")

    assert _notified(user, issue) == EVERYTHING


def test_guest_notified_when_guest_view_all_features_on(project, make_member):
    Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)
    author, commenter, guest = make_member(MEMBER), make_member(MEMBER), make_member(GUEST)
    issue = _make_issue(project, author)

    _comment(issue, commenter, f"<p>{_mention(guest)}</p>")

    assert _notified(guest, issue) == EVERYTHING
