# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The chat's own notification centre: mentions, private messages and invitations."""

import pytest

from plane.db.models import ChatNotification, Notification, User
from plane.tests.contract.app.chat_fixtures import (  # noqa: F401
    chat_url,
    direct,
    make_chat_project,
    make_member,
    of_kind,
    say,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


def mention(user):
    return f'<p><mention-component entity_identifier="{user.id}" entity_name="user_mention"></mention-component> hi</p>'


def inbox(client, workspace):
    response = client.get(chat_url(workspace, "notifications"))
    assert response.status_code == 200, response.data
    return response.data


@pytest.fixture
def room(session_client, workspace):
    return of_kind(session_client, workspace, "workspace")[0]["id"]


def test_mention_in_group_chat_notifies_only_the_mentioned(session_client, workspace, room, make_member):
    first, first_client = make_member("first")
    _, second_client = make_member("second")

    say(session_client, workspace, room, mention(first))

    assert [row["kind"] for row in inbox(first_client, workspace)] == ["mention"]
    assert inbox(second_client, workspace) == []
    assert Notification.objects.count() == 0


def test_plain_group_message_notifies_nobody(session_client, workspace, room, make_member):
    make_member("first")

    say(session_client, workspace, room, "<p>hello all</p>")

    assert ChatNotification.objects.count() == 0


def test_mentioning_yourself_notifies_nobody(session_client, workspace, room, create_user):
    say(session_client, workspace, room, mention(create_user))

    assert ChatNotification.objects.count() == 0


def test_private_messages_collapse_into_one_unread_notification(session_client, workspace, make_member):
    other, other_client = make_member("other")
    room = direct(session_client, workspace, other).data["id"]

    say(session_client, workspace, room, "<p>one</p>")
    last = say(session_client, workspace, room, "<p>two</p>").data["id"]

    rows = inbox(other_client, workspace)
    assert [(row["kind"], row["message_id"], row["preview"]) for row in rows] == [("message", last, "two")]

    other_client.post(chat_url(workspace, "conversations", room, "read"))
    say(session_client, workspace, room, "<p>three</p>")
    assert len(inbox(other_client, workspace)) == 2


def test_muted_chat_notifies_only_mentions(session_client, workspace, make_member):
    other, other_client = make_member("other")
    room = direct(session_client, workspace, other).data["id"]
    other_client.post(chat_url(workspace, "conversations", room, "state"), {"muted": True}, format="json")

    say(session_client, workspace, room, "<p>quiet</p>")
    say(session_client, workspace, room, mention(other))

    assert [row["kind"] for row in inbox(other_client, workspace)] == ["mention"]


def test_mention_of_a_non_member_is_ignored(session_client, workspace, make_member):
    other, _ = make_member("other")
    _, outsider_client = make_member("outsider")
    room = direct(session_client, workspace, other).data["id"]
    say(session_client, workspace, room, mention(User.objects.get(username="outsider")))

    assert inbox(outsider_client, workspace) == []


def test_edit_notifies_only_newly_mentioned(session_client, workspace, room, make_member):
    first, first_client = make_member("first")
    second, second_client = make_member("second")
    message_id = say(session_client, workspace, room, mention(first)).data["id"]

    session_client.patch(
        chat_url(workspace, "conversations", room, "messages", message_id),
        {"body_html": mention(first) + mention(second)},
        format="json",
    )

    assert len(inbox(first_client, workspace)) == 1
    assert len(inbox(second_client, workspace)) == 1


def test_invite_notifies_the_invited(session_client, workspace, make_member):
    second, second_client = make_member("second")
    third, third_client = make_member("third")
    room = direct(session_client, workspace, second).data["id"]
    assert inbox(second_client, workspace) == []

    session_client.post(
        chat_url(workspace, "conversations", room, "members"), {"member_ids": [str(third.id)]}, format="json"
    )

    assert [row["kind"] for row in inbox(third_client, workspace)] == ["invite"]


def test_removing_the_message_removes_its_notification(session_client, workspace, room, make_member):
    first, first_client = make_member("first")
    message_id = say(session_client, workspace, room, mention(first)).data["id"]

    session_client.delete(chat_url(workspace, "conversations", room, "messages", message_id))

    assert inbox(first_client, workspace) == []


def test_notifications_of_a_left_chat_are_hidden(session_client, workspace, make_member):
    second, second_client = make_member("second")
    third, _ = make_member("third")
    room = direct(session_client, workspace, second, third).data["id"]
    say(session_client, workspace, room, "<p>hi</p>")
    assert inbox(second_client, workspace) != []

    second_client.delete(chat_url(workspace, "conversations", room, "members", second.id))

    assert inbox(second_client, workspace) == []


def test_mark_all_read(session_client, workspace, room, make_member):
    first, first_client = make_member("first")
    say(session_client, workspace, room, mention(first))

    assert first_client.post(chat_url(workspace, "notifications", "read")).status_code == 204

    assert inbox(first_client, workspace)[0]["read_at"] is not None
