# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Mark all as read applies the inbox type filter the same way the list does.

The inbox sends the selected types comma separated ("assigned,subscribed"), as it
does for the list. Mark all as read only knew a single "watching", "assigned" or
"created" value, so "subscribed", or more than one type, marked every notification
in the workspace as read.
"""

import pytest
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, IssueSubscriber, Notification, WorkspaceMember
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory


@pytest.fixture
def project(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="NTF")
    ProjectMemberFactory(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def notifications(db, workspace, project, create_user):
    """
    One unread notification each for an assigned, a subscribed, a created and an unrelated
    work item. The user also subscribes to the assigned one, which "subscribed" alone leaves out.
    """
    author = UserFactory()
    issues = {
        kind: Issue.objects.create(name=f"{kind} item", workspace=workspace, project=project)
        for kind in ("assigned", "subscribed", "created", "other")
    }
    # BaseModel.save() takes created_by from the request user, so set it afterwards
    Issue.objects.filter(pk=issues["created"].pk).update(created_by=create_user)
    IssueAssignee.objects.create(issue=issues["assigned"], assignee=create_user, project=project, workspace=workspace)
    for kind in ("assigned", "subscribed"):
        IssueSubscriber.objects.create(issue=issues[kind], subscriber=create_user, project=project, workspace=workspace)
    return {
        kind: Notification.objects.create(
            workspace=workspace,
            project=project,
            receiver=create_user,
            triggered_by=author,
            entity_identifier=issue.id,
            entity_name="issue",
            title=f"{kind} update",
            sender="in_app:issue_activities:subscribed",
        )
        for kind, issue in issues.items()
    }


def _read(notifications):
    return {kind for kind, n in notifications.items() if Notification.objects.get(pk=n.pk).read_at is not None}


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "type_filter, expected",
    [
        ("assigned", {"assigned"}),
        ("subscribed", {"subscribed"}),
        ("assigned,subscribed", {"assigned", "subscribed"}),
        ("created", {"created"}),
        ("assigned,created", {"assigned", "created"}),
        ("assigned,created,subscribed", {"assigned", "created", "subscribed"}),
        (["assigned", "subscribed"], {"assigned", "subscribed"}),
        # older name of "subscribed"
        ("watching", {"subscribed"}),
        (None, {"assigned", "subscribed", "created", "other"}),
    ],
)
def test_mark_all_read_follows_the_type_filter(session_client, workspace, notifications, type_filter, expected):
    payload = {"snoozed": False, "archived": False}
    if type_filter is not None:
        payload["type"] = type_filter

    response = session_client.post(
        f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/", payload, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert _read(notifications) == expected


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "type_filter, expected",
    [
        # the list used to keep the assigned item here: it compared IssueAssignee.pk with the work item id
        ("subscribed", {"subscribed"}),
        ("assigned,subscribed", {"assigned", "subscribed"}),
        ("created", {"created"}),
    ],
)
def test_list_and_mark_all_read_apply_the_same_type_filter(
    session_client, workspace, notifications, type_filter, expected
):
    listed = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/", {"type": type_filter})
    assert listed.status_code == status.HTTP_200_OK
    listed_ids = {str(n["id"]) for n in listed.data}

    session_client.post(
        f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/",
        {"type": type_filter},
        format="json",
    )

    assert _read(notifications) == expected
    assert listed_ids == {str(notifications[kind].pk) for kind in expected}


@pytest.mark.contract
@pytest.mark.django_db
def test_subscribed_leaves_out_work_items_the_user_created(session_client, workspace, project, create_user):
    own = Issue.objects.create(name="own item", workspace=workspace, project=project)
    # BaseModel.save() takes created_by from the request user, so set it afterwards
    Issue.objects.filter(pk=own.pk).update(created_by=create_user)
    IssueSubscriber.objects.create(issue=own, subscriber=create_user, project=project, workspace=workspace)
    notification = Notification.objects.create(
        workspace=workspace,
        project=project,
        receiver=create_user,
        entity_identifier=own.id,
        entity_name="issue",
        title="own update",
        sender="in_app:issue_activities:subscribed",
    )

    session_client.post(
        f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/", {"type": "subscribed"}, format="json"
    )

    notification.refresh_from_db()
    assert notification.read_at is None


@pytest.mark.contract
@pytest.mark.django_db
def test_guest_selecting_created_marks_nothing(api_client, workspace, project, notifications):
    guest = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    IssueAssignee.objects.create(
        issue_id=notifications["assigned"].entity_identifier, assignee=guest, project=project, workspace=workspace
    )
    ids = [n.pk for n in notifications.values()]
    Notification.objects.filter(pk__in=ids).update(receiver=guest)
    api_client.force_authenticate(user=guest)
    url = f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/"

    # control: "assigned" alone marks the guest's assigned notification
    api_client.post(url, {"type": "assigned"}, format="json")
    assert _read(notifications) == {"assigned"}
    Notification.objects.filter(pk__in=ids).update(read_at=None)

    response = api_client.post(url, {"type": "assigned,created"}, format="json")

    assert response.status_code == status.HTTP_200_OK
    assert _read(notifications) == set()
