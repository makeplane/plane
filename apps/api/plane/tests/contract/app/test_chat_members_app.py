# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Inviting people into a private chat, leaving it and removing them."""

import pytest
from rest_framework import status

from plane.db.models import ChatConversation, WorkspaceMember
from plane.tests.contract.app.chat_fixtures import (  # noqa: F401
    chat_url,
    direct,
    make_chat_project,
    make_member,
    of_kind,
    say,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


def invite(client, workspace, conversation_id, *users):
    url = chat_url(workspace, "conversations", conversation_id, "members")
    return client.post(url, {"member_ids": [str(user.id) for user in users]}, format="json")


def remove(client, workspace, conversation_id, user):
    return client.delete(chat_url(workspace, "conversations", conversation_id, "members", user.id))


@pytest.fixture
def trio(session_client, workspace, make_member):
    """A group of the signed in user (owner), ``second`` and ``third``."""
    second, second_client = make_member("second")
    third, third_client = make_member("third")
    room = direct(session_client, workspace, second, third).data["id"]
    return room, (second, second_client), (third, third_client)


def test_invite_turns_direct_into_group_and_newcomer_reads_history(session_client, workspace, make_member):
    second, _ = make_member("second")
    third, third_client = make_member("third")
    room = direct(session_client, workspace, second).data["id"]
    say(session_client, workspace, room, "<p>before</p>")

    response = invite(session_client, workspace, room, third)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["is_direct"] is False
    assert len(response.data["member_ids"]) == 3
    history = third_client.get(chat_url(workspace, "conversations", room, "messages")).data["results"]
    assert [row["body_html"] for row in history] == ["<p>before</p>"]


def test_a_new_direct_chat_of_the_same_two_is_a_different_one(session_client, workspace, make_member):
    second, _ = make_member("second")
    third, _ = make_member("third")
    room = direct(session_client, workspace, second).data["id"]
    invite(session_client, workspace, room, third)

    again = direct(session_client, workspace, second)

    assert again.status_code == status.HTTP_201_CREATED
    assert again.data["id"] != room


def test_group_kinds_refuse_member_changes(session_client, workspace, create_user, make_member):
    other, _ = make_member("other")
    room = of_kind(session_client, workspace, "workspace")[0]["id"]

    assert invite(session_client, workspace, room, other).status_code == 400
    assert remove(session_client, workspace, room, create_user).status_code == 400


def test_direct_chat_cannot_be_left(session_client, workspace, create_user, make_member):
    second, _ = make_member("second")
    room = direct(session_client, workspace, second).data["id"]

    assert remove(session_client, workspace, room, create_user).status_code == 400


def test_only_owner_removes_others(session_client, workspace, trio):
    room, (second, second_client), (third, third_client) = trio

    assert remove(second_client, workspace, room, third).status_code == status.HTTP_403_FORBIDDEN
    assert remove(session_client, workspace, room, third).status_code == status.HTTP_204_NO_CONTENT
    assert third_client.get(chat_url(workspace, "conversations", room, "messages")).status_code == 404


def test_owner_leaving_passes_ownership_to_the_oldest(session_client, workspace, create_user, trio):
    room, (second, _), _ = trio

    assert remove(session_client, workspace, room, create_user).status_code == 204

    assert ChatConversation.objects.get(pk=room).owner_id == second.id


def test_someone_who_left_can_be_invited_again(session_client, workspace, trio):
    room, (second, second_client), _ = trio
    remove(second_client, workspace, room, second)

    assert invite(session_client, workspace, room, second).status_code == 200
    assert second_client.get(chat_url(workspace, "conversations", room, "messages")).status_code == 200


def test_outsiders_of_the_workspace_cannot_be_invited(session_client, workspace, make_member, trio):
    room = trio[0]
    stranger, _ = make_member("stranger", in_workspace=False)

    assert invite(session_client, workspace, room, stranger).status_code == 400


def test_group_can_be_renamed_by_any_participant(workspace, trio):
    room, (_, second_client), _ = trio

    response = second_client.patch(chat_url(workspace, "conversations", room), {"name": "plans"}, format="json")

    assert response.data["name"] == "plans"


def test_user_removed_from_workspace_loses_private_chat(workspace, trio):
    room, (second, second_client), _ = trio
    WorkspaceMember.objects.filter(member=second).update(is_active=False)

    response = second_client.get(chat_url(workspace, "conversations", room, "messages"))

    assert response.status_code in (403, 404)
