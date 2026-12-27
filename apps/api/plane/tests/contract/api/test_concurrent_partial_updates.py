# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

import pytest
from django.db import close_old_connections
from rest_framework.test import APIClient

from plane.api.serializers import CycleUpdateSerializer, ModuleUpdateSerializer, ProjectUpdateSerializer
from plane.app.serializers import CycleWriteSerializer, ModuleWriteSerializer, ProjectSerializer
from plane.db.models import Cycle, Module, Project, ProjectMember, User


CASES = [
    ("app", "module", ModuleWriteSerializer),
    ("app", "cycle", CycleWriteSerializer),
    ("app", "project", ProjectSerializer),
    ("api", "module", ModuleUpdateSerializer),
    ("api", "cycle", CycleUpdateSerializer),
    ("api", "project", ProjectUpdateSerializer),
]


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


def create_resource(resource, workspace, user):
    project = Project.objects.create(
        name="Concurrent updates",
        identifier="CU",
        workspace=workspace,
        created_by=user,
    )
    ProjectMember.objects.create(
        project=project,
        member=user,
        workspace=workspace,
        role=20,
        is_active=True,
    )

    if resource == "module":
        return project, Module.objects.create(
            name="Original name",
            description="Original description",
            project=project,
            workspace=workspace,
        )

    if resource == "cycle":
        return project, Cycle.objects.create(
            name="Original name",
            description="Original description",
            project=project,
            workspace=workspace,
            owned_by=user,
        )

    return project, project


def get_url(surface, resource, workspace, project, instance):
    prefix = "/api" if surface == "app" else "/api/v1"

    if resource == "project":
        return f"{prefix}/workspaces/{workspace.slug}/projects/{instance.id}/"

    return f"{prefix}/workspaces/{workspace.slug}/projects/{project.id}/{resource}s/{instance.id}/"


@pytest.mark.contract
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("surface", "resource", "serializer_class"), CASES)
def test_concurrent_partial_updates_read_the_latest_row(
    surface,
    resource,
    serializer_class,
    workspace,
    create_user,
    api_token,
    monkeypatch,
):
    project, instance = create_resource(resource, workspace, create_user)
    url = get_url(surface, resource, workspace, project, instance)

    first_save_entered = Event()
    second_save_entered = Event()
    release_first_save = Event()
    call_lock = Lock()
    save_calls = 0
    original_save = serializer_class.save

    def controlled_save(self, *args, **kwargs):
        nonlocal save_calls
        with call_lock:
            save_calls += 1
            call_number = save_calls

        if call_number == 1:
            first_save_entered.set()
            assert release_first_save.wait(timeout=5), "first request did not get released"
        elif call_number == 2:
            second_save_entered.set()

        return original_save(self, *args, **kwargs)

    monkeypatch.setattr(serializer_class, "save", controlled_save)

    user_id = create_user.id
    token = api_token.token

    def patch_resource(data):
        close_old_connections()
        try:
            client = APIClient()
            if surface == "app":
                client.force_authenticate(user=User.objects.get(pk=user_id))
            else:
                client.credentials(HTTP_X_API_KEY=token)
            return client.patch(url, data, format="json")
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(patch_resource, {"name": "First update"})
        assert first_save_entered.wait(timeout=5), "first request did not reach serializer.save"

        second_future = executor.submit(patch_resource, {"description": "Second update"})
        second_request_completed = second_save_entered.wait(timeout=3)\n        assert not second_request_completed, (\n            "second request reached save before the row lock was released"\n        )

        release_first_save.set()

        first_response = first_future.result(timeout=5)
        second_response = second_future.result(timeout=5)

    assert first_response.status_code == 200, first_response.data
    assert second_response.status_code == 200, second_response.data

    instance.refresh_from_db()
    assert instance.name == "First update"
    assert instance.description == "Second update"
