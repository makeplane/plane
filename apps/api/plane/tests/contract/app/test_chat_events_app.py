# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What is published for the live server, and to whom."""

import json

import pytest

from plane.db.models import ProjectMember
from plane.tests.contract.app.chat_fixtures import (  # noqa: F401
    chat_url,
    direct,
    make_chat_project,
    make_member,
    of_kind,
    say,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture
def published(monkeypatch, django_capture_on_commit_callbacks):
    """Run a call and return the events it published."""
    events = []

    class Redis:
        def publish(self, channel, payload):
            assert channel == "chat:events"
            events.append(json.loads(payload))

    monkeypatch.setattr("plane.utils.chat.events.redis_instance", lambda: Redis())

    def run(call):
        events.clear()
        with django_capture_on_commit_callbacks(execute=True):
            call()
        return events

    return run


def of_type(events, event_type):
    return [event for event in events if event["type"] == event_type]


def test_message_is_published_to_members_only(session_client, workspace, create_user, make_member, published):
    other, _ = make_member("other")
    make_member("bystander")
    room = direct(session_client, workspace, other).data["id"]

    events = published(lambda: say(session_client, workspace, room, "<p>hi</p>"))

    [event] = of_type(events, "message.created")
    assert sorted(event["recipients"]) == sorted([str(create_user.id), str(other.id)])
    assert event["workspace_slug"] == workspace.slug
    assert event["conversation_id"] == room
    assert event["data"]["body_html"] == "<p>hi</p>"
    [notification] = of_type(events, "notification.created")
    assert notification["recipients"] == [str(other.id)]


def test_removed_project_member_is_not_a_recipient(
    session_client, workspace, create_user, make_member, make_chat_project, published
):
    leaver, _ = make_member("leaver")
    project = make_chat_project("AAA", create_user, leaver)
    room = of_kind(session_client, workspace, "project")[0]["id"]
    ProjectMember.objects.filter(project=project, member=leaver).update(is_active=False)

    [event] = of_type(published(lambda: say(session_client, workspace, room, "<p>hi</p>")), "message.created")

    assert event["recipients"] == [str(create_user.id)]


def test_edit_and_removal_are_published(session_client, workspace, published):
    room = of_kind(session_client, workspace, "workspace")[0]["id"]
    message_id = say(session_client, workspace, room, "<p>hi</p>").data["id"]
    url = chat_url(workspace, "conversations", room, "messages", message_id)

    edited = published(lambda: session_client.patch(url, {"body_html": "<p>yo</p>"}, format="json"))
    assert of_type(edited, "message.updated")[0]["data"]["body_html"] == "<p>yo</p>"
    removed = published(lambda: session_client.delete(url))
    assert of_type(removed, "message.removed")[0]["data"]["is_removed"] is True


def test_removed_participant_is_told_of_the_removal(session_client, workspace, make_member, published):
    second, _ = make_member("second")
    third, _ = make_member("third")
    room = direct(session_client, workspace, second, third).data["id"]
    url = chat_url(workspace, "conversations", room, "members", third.id)

    [event] = of_type(published(lambda: session_client.delete(url)), "conversation.updated")

    assert str(third.id) in event["recipients"]


def test_new_private_chat_is_announced(session_client, workspace, make_member, published):
    other, _ = make_member("other")

    events = published(lambda: direct(session_client, workspace, other))

    assert str(other.id) in of_type(events, "conversation.updated")[0]["recipients"]


def test_redis_down_still_stores_the_message(
    session_client, workspace, monkeypatch, django_capture_on_commit_callbacks
):
    def down():
        raise ConnectionError("redis is down")

    monkeypatch.setattr("plane.utils.chat.events.redis_instance", down)
    room = of_kind(session_client, workspace, "workspace")[0]["id"]

    with django_capture_on_commit_callbacks(execute=True):
        response = say(session_client, workspace, room, "<p>hi</p>")

    assert response.status_code == 201
