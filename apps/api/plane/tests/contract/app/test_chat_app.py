# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which conversations a person has, and starting a private one."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import CHAT_FLAG_CODE
from plane.db.models import ChatConversation, ProjectMember
from plane.tests.contract.app.chat_fixtures import (  # noqa: F401
    chat_url,
    conversations,
    direct,
    make_chat_project,
    make_member,
    of_kind,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


def test_list_creates_workspace_and_my_project_chats(session_client, workspace, create_user, make_chat_project):
    make_chat_project("AAA", create_user)

    first = conversations(session_client, workspace)
    second = conversations(session_client, workspace)

    assert sorted(row["kind"] for row in first) == ["project", "workspace"]
    assert [row["id"] for row in first] == [row["id"] for row in second]
    assert ChatConversation.objects.count() == 2


def test_workspace_admin_does_not_see_a_project_chat_they_are_not_in(
    session_client, workspace, make_member, make_chat_project
):
    other, _ = make_member("other")
    make_chat_project("AAA", other)

    assert of_kind(session_client, workspace, "project") == []


def test_guest_sees_workspace_and_project_chats(workspace, make_member, make_chat_project):
    guest, client = make_member("guest", role=5)
    make_chat_project("AAA", guest, role=5)

    rows = conversations(client, workspace)

    assert sorted(row["kind"] for row in rows) == ["project", "workspace"]
    assert str(guest.id) in rows[0]["member_ids"]


def test_removed_project_member_loses_the_project_chat(workspace, make_member, make_chat_project):
    user, client = make_member("leaver")
    project = make_chat_project("AAA", user)
    assert len(of_kind(client, workspace, "project")) == 1

    ProjectMember.objects.filter(project=project, member=user).update(is_active=False)

    assert of_kind(client, workspace, "project") == []


def test_direct_chat_is_reused_from_either_side(session_client, workspace, create_user, make_member):
    other, client = make_member("other")

    first = direct(session_client, workspace, other)
    second = direct(client, workspace, create_user)

    assert first.status_code == status.HTTP_201_CREATED, first.data
    assert second.status_code == status.HTTP_200_OK
    assert first.data["id"] == second.data["id"]
    assert first.data["is_direct"] is True
    assert sorted(first.data["member_ids"]) == sorted([str(create_user.id), str(other.id)])


def test_concurrent_direct_create_returns_the_existing_one(
    session_client, workspace, create_user, make_member, monkeypatch
):
    other, _ = make_member("other")
    existing = direct(session_client, workspace, other)
    from plane.utils.chat import access

    # the other request committed between the lookup and the insert
    real_find = access.find_direct
    calls = []

    def stale_once(*args):
        calls.append(args)
        return None if len(calls) == 1 else real_find(*args)

    monkeypatch.setattr(access, "find_direct", stale_once)

    response = direct(session_client, workspace, other)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["id"] == existing.data["id"]
    assert ChatConversation.objects.filter(kind="private").count() == 1


def test_several_people_make_a_named_group(session_client, workspace, make_member):
    first, _ = make_member("first")
    second, _ = make_member("second")

    response = session_client.post(
        chat_url(workspace, "conversations"),
        {"member_ids": [str(first.id), str(second.id)], "name": "launch"},
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert response.data["is_direct"] is False
    assert response.data["name"] == "launch"
    assert len(response.data["member_ids"]) == 3


def test_member_outside_workspace_is_rejected(session_client, workspace, make_member):
    stranger, _ = make_member("stranger", in_workspace=False)

    response = direct(session_client, workspace, stranger)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert ChatConversation.objects.filter(kind="private").count() == 0


def test_flag_off_refuses_reads_and_writes(session_client, workspace, make_member):
    other, _ = make_member("other")
    FeatureFlag.objects.filter(code=CHAT_FLAG_CODE).delete()
    FeatureFlag.objects.create(code=CHAT_FLAG_CODE, name="chat", is_active=True)

    read = session_client.get(chat_url(workspace, "conversations"))
    write = direct(session_client, workspace, other)

    for response in (read, write):
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data["code"] == "feature_not_in_plan"
    assert ChatConversation.objects.count() == 0
