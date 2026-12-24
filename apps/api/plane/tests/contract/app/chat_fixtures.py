# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Shared helpers of the chat tests."""

import uuid

import pytest
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


@pytest.fixture
def make_member(db, workspace):
    """A second user of the workspace, with a client signed in as them."""

    def make(name, role=15, in_workspace=True):
        user = User.objects.create(email=f"{name}@example.com", username=name, display_name=name)
        if in_workspace:
            WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        client = APIClient()
        client.force_authenticate(user=user)
        return user, client

    return make


@pytest.fixture
def make_chat_project(db, workspace):
    def make(identifier, *members, role=15):
        project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace)
        for user in members:
            ProjectMember.objects.create(project=project, workspace=workspace, member=user, role=role)
        return project

    return make


def chat_url(workspace, *parts):
    tail = "".join(f"{part}/" for part in parts)
    return f"/api/workspaces/{workspace.slug}/chat/{tail}"


def conversations(client, workspace):
    response = client.get(chat_url(workspace, "conversations"))
    assert response.status_code == 200, response.data
    return response.data


def of_kind(client, workspace, kind):
    return [row for row in conversations(client, workspace) if row["kind"] == kind]


def direct(client, workspace, *users):
    return client.post(
        chat_url(workspace, "conversations"), {"member_ids": [str(user.id) for user in users]}, format="json"
    )


def say(client, workspace, conversation_id, body_html, client_id=None):
    return client.post(
        chat_url(workspace, "conversations", conversation_id, "messages"),
        {"body_html": body_html, "client_id": client_id or str(uuid.uuid4())},
        format="json",
    )
