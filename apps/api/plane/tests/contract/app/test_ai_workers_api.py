# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin adds worker servers, watches them and takes them out again."""

import hashlib
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.ai.workers import PROTOCOL
from plane.billing.tests.conftest import force_instance_admin_login, instance, instance_admin  # noqa: F401
from plane.db.models import AIJob, AIWorker, User

URL = "/api/instances/ai-workers/"


@pytest.fixture
def god(db, instance_admin):  # noqa: F811
    User.objects.filter(pk=instance_admin.pk).update(username="instance-admin")
    client = APIClient()
    force_instance_admin_login(client, instance_admin)
    return client


def _worker(**fields):
    fields = {"name": "w", "state": "active", "protocol_version": PROTOCOL, "last_seen_at": timezone.now(), **fields}
    return AIWorker.objects.create(**fields)


@pytest.mark.contract
class TestAddingAServer:
    def test_adding_returns_a_token_once_and_stores_only_its_hash(self, god, settings):
        settings.AI_HUB_PUBLIC_URL = "https://hub.example.test"
        settings.AI_WORKER_IMAGE = "registry.example.test/ai-hub:1"

        response = god.post(URL, {"name": " Server 2 "}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        token = response.data["token"]
        worker = AIWorker.objects.get(pk=response.data["worker"]["id"])
        assert worker.name == "Server 2"
        assert worker.state == "pending"
        assert worker.join_token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert timedelta(minutes=14) < worker.join_expires_at - timezone.now() <= timedelta(minutes=15)
        command = response.data["command"]
        assert f"JOIN_TOKEN={token}" in command
        assert "HUB_URL=https://hub.example.test" in command
        assert command.endswith("registry.example.test/ai-hub:1 ai-worker")
        listed = god.get(URL).data["workers"][0]
        assert listed["status"] == "waiting"
        assert "token" not in str(listed) and token not in str(listed)

    def test_a_name_is_required(self, god):
        assert god.post(URL, {"name": "  "}, format="json").status_code == status.HTTP_400_BAD_REQUEST

    def test_only_the_instance_admin_may_look(self, db):
        assert APIClient().get(URL).status_code in (401, 403)


@pytest.mark.contract
class TestStatus:
    @pytest.mark.parametrize(
        "fields, expected",
        [
            ({}, "online"),
            ({"last_seen_at": None}, "offline"),
            ({"state": "draining"}, "draining"),
            ({"state": "disabled"}, "disabled"),
            ({"protocol_version": PROTOCOL + 1}, "outdated"),
            ({"state": "pending", "join_expires_at": timezone.now() - timedelta(minutes=1)}, "expired"),
        ],
    )
    def test_status_follows_the_row(self, god, fields, expected):
        _worker(**fields)

        assert god.get(URL).data["workers"][0]["status"] == expected

    def test_a_silent_worker_is_offline(self, god):
        _worker(last_seen_at=timezone.now() - timedelta(seconds=30))

        assert god.get(URL).data["workers"][0]["status"] == "offline"

    def test_the_queue_and_each_workers_load_are_counted(self, god):
        worker = _worker()
        AIJob.objects.create(kind="ping")
        AIJob.objects.create(kind="ping", state="running", worker=worker)

        data = god.get(URL).data

        assert data["queue"] == {"queued": 1, "running": 1}
        assert data["workers"][0]["running"] == 1


@pytest.mark.contract
class TestManaging:
    def test_state_and_slots_can_be_changed(self, god):
        worker = _worker()

        response = god.patch(f"{URL}{worker.pk}/", {"state": "draining", "slots": 8}, format="json")

        assert response.status_code == status.HTTP_200_OK
        worker.refresh_from_db()
        assert (worker.state, worker.slots) == ("draining", 8)

    @pytest.mark.parametrize("data", [{"state": "pending"}, {"slots": 0}, {"slots": 65}, {"slots": "4"}])
    def test_wrong_values_are_refused(self, god, data):
        worker = _worker()

        assert god.patch(f"{URL}{worker.pk}/", data, format="json").status_code == status.HTTP_400_BAD_REQUEST

    def test_a_waiting_server_cannot_be_switched_on_by_hand(self, god):
        worker = _worker(state="pending")

        response = god.patch(f"{URL}{worker.pk}/", {"state": "active"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_deleting_removes_the_credential_but_not_a_connected_builtin_worker(self, god):
        worker, builtin = _worker(), _worker(builtin=True)
        lost = _worker(builtin=True, last_seen_at=None)
        assert god.delete(f"{URL}{lost.pk}/").status_code == status.HTTP_204_NO_CONTENT

        assert god.delete(f"{URL}{worker.pk}/").status_code == status.HTTP_204_NO_CONTENT
        assert god.delete(f"{URL}{builtin.pk}/").status_code == status.HTTP_400_BAD_REQUEST
        assert list(AIWorker.objects.values_list("pk", flat=True)) == [builtin.pk]

    def test_a_test_job_goes_to_that_server_and_can_be_followed(self, god):
        worker = _worker()

        response = god.post(f"{URL}{worker.pk}/test/")

        assert response.status_code == status.HTTP_201_CREATED
        job = AIJob.objects.get(pk=response.data["id"])
        assert (job.kind, job.target_id, job.state) == ("ping", worker.pk, "queued")
        followed = god.get(f"/api/instances/ai-jobs/{job.pk}/").data
        assert followed["state"] == "queued"

    def test_an_offline_server_cannot_be_tested(self, god):
        worker = _worker(last_seen_at=None)

        assert god.post(f"{URL}{worker.pk}/test/").status_code == status.HTTP_400_BAD_REQUEST
