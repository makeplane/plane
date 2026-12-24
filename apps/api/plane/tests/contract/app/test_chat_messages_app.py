# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Writing, paging, editing and removing messages, and what counts as unread."""

import uuid

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import ChatMessage, ProjectMember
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
def room(session_client, workspace):
    """The id of the workspace chat."""
    return of_kind(session_client, workspace, "workspace")[0]["id"]


def page(client, workspace, conversation_id, **params):
    response = client.get(chat_url(workspace, "conversations", conversation_id, "messages"), params)
    assert response.status_code == 200, response.data
    return response.data


def message_url(workspace, conversation_id, message_id):
    return chat_url(workspace, "conversations", conversation_id, "messages", message_id)


def test_send_and_list_oldest_first(session_client, workspace, room):
    say(session_client, workspace, room, "<p>one</p>")
    say(session_client, workspace, room, "<p>two</p>")

    rows = page(session_client, workspace, room)

    assert [row["body_html"] for row in rows["results"]] == ["<p>one</p>", "<p>two</p>"]
    assert rows["has_more_before"] is False
    assert rows["has_more_after"] is False


def test_same_client_id_is_stored_once(session_client, workspace, room):
    client_id = str(uuid.uuid4())

    first = say(session_client, workspace, room, "<p>hi</p>", client_id=client_id)
    second = say(session_client, workspace, room, "<p>hi</p>", client_id=client_id)

    assert first.status_code == status.HTTP_201_CREATED, first.data
    assert second.status_code == status.HTTP_200_OK
    assert first.data["id"] == second.data["id"]
    assert ChatMessage.objects.count() == 1


@pytest.mark.parametrize("body", ["", "<p></p>", "<p>  &nbsp; </p>"])
def test_empty_message_is_rejected(session_client, workspace, room, body):
    assert say(session_client, workspace, room, body).status_code == status.HTTP_400_BAD_REQUEST


def test_mention_only_message_is_accepted(session_client, workspace, room, create_user):
    body = f'<p><mention-component entity_identifier="{create_user.id}" entity_name="user_mention"></mention-component></p>'

    response = say(session_client, workspace, room, body)

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert "mention-component" in response.data["body_html"]


def test_over_10000_characters_is_rejected(session_client, workspace, room):
    assert say(session_client, workspace, room, f"<p>{'a' * 10001}</p>").status_code == 400
    assert say(session_client, workspace, room, f"<p>{'a' * 10000}</p>").status_code == 201


def test_script_is_stripped(session_client, workspace, room):
    response = say(session_client, workspace, room, "<p>hi</p><script>alert(1)</script>")

    assert "script" not in response.data["body_html"]


def test_pages_of_50_do_not_lose_messages_with_equal_created_at(session_client, workspace, room, create_user):
    ChatMessage.objects.bulk_create(
        [
            ChatMessage(conversation_id=room, sender=create_user, body_html="<p>x</p>", client_id=uuid.uuid4())
            for _ in range(120)
        ]
    )
    ChatMessage.objects.update(created_at=timezone.now())

    seen, cursor = [], {}
    for expected in (50, 50, 20):
        rows = page(session_client, workspace, room, **cursor)
        assert len(rows["results"]) == expected
        seen += [row["id"] for row in rows["results"]]
        cursor = {"before": rows["results"][0]["id"]}

    assert len(set(seen)) == 120
    assert rows["has_more_before"] is False


def test_around_returns_the_message_in_context(session_client, workspace, room):
    ids = [say(session_client, workspace, room, f"<p>{n}</p>").data["id"] for n in range(60)]

    rows = page(session_client, workspace, room, around=ids[30])

    assert [row["id"] for row in rows["results"]] == ids[5:56]
    assert rows["has_more_before"] is True
    assert rows["has_more_after"] is True


def test_after_returns_only_newer_messages(session_client, workspace, room):
    ids = [say(session_client, workspace, room, f"<p>{n}</p>").data["id"] for n in range(3)]

    rows = page(session_client, workspace, room, after=ids[0])

    assert [row["id"] for row in rows["results"]] == ids[1:]


def test_only_the_sender_edits(session_client, workspace, room, make_member):
    _, other = make_member("other")
    message_id = say(session_client, workspace, room, "<p>mine</p>").data["id"]
    url = message_url(workspace, room, message_id)

    refused = other.patch(url, {"body_html": "<p>theirs</p>"}, format="json")
    edited = session_client.patch(url, {"body_html": "<p>fixed</p>"}, format="json")

    assert refused.status_code == status.HTTP_403_FORBIDDEN
    assert edited.data["body_html"] == "<p>fixed</p>"
    assert edited.data["edited_at"] is not None


def test_project_admin_removes_others_message_member_cannot(
    session_client, workspace, create_user, make_member, make_chat_project
):
    author, author_client = make_member("author")
    bystander, bystander_client = make_member("bystander")
    project = make_chat_project("AAA", author, bystander)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    room = of_kind(session_client, workspace, "project")[0]["id"]
    message_id = say(author_client, workspace, room, "<p>oops</p>").data["id"]
    url = message_url(workspace, room, message_id)

    assert bystander_client.delete(url).status_code == status.HTTP_403_FORBIDDEN
    assert session_client.delete(url).status_code == status.HTTP_204_NO_CONTENT


def test_nobody_moderates_a_private_chat(session_client, workspace, make_member):
    other, other_client = make_member("other")
    room = direct(session_client, workspace, other).data["id"]
    message_id = say(other_client, workspace, room, "<p>mine</p>").data["id"]

    response = session_client.delete(message_url(workspace, room, message_id))

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_removed_message_has_no_body(session_client, workspace, room):
    message_id = say(session_client, workspace, room, "<p>secret</p>").data["id"]

    session_client.delete(message_url(workspace, room, message_id))
    row = page(session_client, workspace, room)["results"][0]
    again = session_client.patch(message_url(workspace, room, message_id), {"body_html": "<p>x</p>"}, format="json")

    assert row["is_removed"] is True
    assert row["body_html"] == ""
    assert ChatMessage.objects.get(pk=message_id).body_stripped == ""
    assert again.status_code == status.HTTP_400_BAD_REQUEST


def test_archived_project_chat_is_read_only(session_client, workspace, create_user, make_chat_project):
    project = make_chat_project("AAA", create_user, role=20)
    room = of_kind(session_client, workspace, "project")[0]["id"]
    message_id = say(session_client, workspace, room, "<p>before</p>").data["id"]
    project.archived_at = timezone.now()
    project.save(update_fields=["archived_at"])
    url = message_url(workspace, room, message_id)

    assert say(session_client, workspace, room, "<p>after</p>").status_code == 403
    assert session_client.patch(url, {"body_html": "<p>x</p>"}, format="json").status_code == 403
    assert session_client.delete(url).status_code == 403
    assert len(page(session_client, workspace, room)["results"]) == 1


def test_unread_counts_others_messages_and_read_clears_it(session_client, workspace, make_member):
    other, other_client = make_member("other")
    room = direct(session_client, workspace, other).data["id"]
    say(session_client, workspace, room, "<p>mine</p>")
    say(other_client, workspace, room, "<p>one</p>")
    say(other_client, workspace, room, "<p>two</p>")

    def unread():
        return [row for row in of_kind(session_client, workspace, "private") if row["id"] == room][0]["unread_count"]

    assert unread() == 2
    session_client.post(chat_url(workspace, "conversations", room, "read"))
    assert unread() == 0


def test_messages_sent_before_the_first_visit_are_unread(session_client, workspace, room, make_member):
    _, other = make_member("late")
    say(session_client, workspace, room, "<p>welcome</p>")

    assert of_kind(other, workspace, "workspace")[0]["unread_count"] == 1


def test_mute_is_remembered(session_client, workspace, room):
    session_client.post(chat_url(workspace, "conversations", room, "state"), {"muted": True}, format="json")

    assert of_kind(session_client, workspace, "workspace")[0]["muted"] is True


def test_non_member_gets_404(session_client, workspace, make_member):
    first, _ = make_member("first")
    _, outsider = make_member("outsider")
    room = direct(session_client, workspace, first).data["id"]

    assert outsider.get(chat_url(workspace, "conversations", room, "messages")).status_code == 404
    assert say(outsider, workspace, room, "<p>hi</p>").status_code == 404
