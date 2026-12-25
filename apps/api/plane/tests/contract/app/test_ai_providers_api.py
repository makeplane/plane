# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin connects an AI service; calls go to it through a worker job."""

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.ai import client as ai_client
from plane.ai.workers import PROTOCOL
from plane.billing.tests.conftest import force_instance_admin_login, instance, instance_admin  # noqa: F401
from plane.db.models import AIJob, AIModel, AIProvider, AIWorker, User
from plane.license.utils.encryption import decrypt_data

URL = "/api/instances/ai-providers/"
MODELS = "/api/instances/ai-models/"
# a public address literal, so no name has to resolve in the test network
ADDRESS = "https://93.184.216.34/v1"


@pytest.fixture
def god(db, instance_admin):  # noqa: F811
    User.objects.filter(pk=instance_admin.pk).update(username="instance-admin")
    api = APIClient()
    force_instance_admin_login(api, instance_admin)
    return api


def _provider(**fields):
    return AIProvider.objects.create(**{"name": "p", "base_url": ADDRESS, **fields})


def _model(provider=None, **fields):
    return AIModel.objects.create(**{"provider": provider or _provider(), "model_id": "m", "default_rank": 1, **fields})


def _online_worker():
    return AIWorker.objects.create(name="w", state="active", protocol_version=PROTOCOL, last_seen_at=timezone.now())


def _answer(monkeypatch, **answers):
    """Stands in for the worker: finishes the job while the caller sleeps."""
    seen = []

    def work(_seconds):
        for job in AIJob.objects.filter(state="queued"):
            seen.append(job.payload["body"])
            answer = answers.get(job.payload["body"]["model"], {"error": "HTTP 500"})
            state = "failed" if "error" in answer else "done"
            AIJob.objects.filter(pk=job.pk).update(
                state=state, error=answer.get("error", ""), output=None if "error" in answer else answer
            )

    monkeypatch.setattr(ai_client.time, "sleep", work)
    return seen


def _reply(text):
    return {"choices": [{"message": {"role": "assistant", "content": text}}], "usage": {"total_tokens": 3}}


@pytest.mark.contract
class TestProviders:
    def test_the_key_is_encrypted_and_never_returned(self, god):
        response = god.post(URL, {"name": "DeepSeek", "base_url": ADDRESS + "/", "api_key": "sk-secret"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert response.data["has_key"] is True and "api_key" not in response.data
        assert "sk-secret" not in str(god.get(URL).data)
        provider = AIProvider.objects.get()
        assert provider.base_url == ADDRESS
        assert provider.api_key != "sk-secret" and decrypt_data(provider.api_key) == "sk-secret"

    def test_an_internal_address_needs_explicit_leave(self, god):
        data = {"name": "local", "base_url": "http://127.0.0.1:3999/v1"}

        assert god.post(URL, data, format="json").status_code == status.HTTP_400_BAD_REQUEST
        allowed = god.post(URL, {**data, "allow_internal": True}, format="json")
        assert allowed.status_code == status.HTTP_201_CREATED

    def test_a_new_address_needs_the_key_again(self, god):
        provider = _provider(api_key="stored")

        moved = god.patch(f"{URL}{provider.pk}/", {"base_url": "https://93.184.216.35/v1"}, format="json")

        assert moved.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize("data", [{"base_url": "ftp://x"}, {"max_concurrency": 0}, {"enabled": "yes"}])
    def test_wrong_values_are_refused(self, god, data):
        provider = _provider()

        assert god.patch(f"{URL}{provider.pk}/", data, format="json").status_code == status.HTTP_400_BAD_REQUEST

    def test_models_are_added_and_ranked(self, god):
        provider = _provider()

        created = god.post(f"{URL}{provider.pk}/models/", {"model_id": "chat", "default_rank": 1}, format="json")

        assert created.status_code == status.HTTP_201_CREATED, created.data
        changed = god.patch(f"{MODELS}{created.data['id']}/", {"small_rank": 2}, format="json")
        assert (changed.data["default_rank"], changed.data["small_rank"]) == (1, 2)
        assert god.get(URL).data["providers"][0]["models"][0]["model_id"] == "chat"
        assert god.delete(f"{URL}{provider.pk}/").status_code == status.HTTP_204_NO_CONTENT
        assert not AIModel.objects.exists()


@pytest.mark.contract
class TestCalling:
    def test_the_test_button_makes_a_real_call_and_keeps_nothing(self, god, monkeypatch):
        _online_worker()
        model = _model(model_id="chat")
        sent = _answer(monkeypatch, chat=_reply("OK"))

        response = god.post(f"{MODELS}{model.pk}/test/")

        assert response.data["ok"] is True and response.data["reply"] == "OK"
        assert sent[0]["max_tokens"] == 16
        job = AIJob.objects.get()
        assert (job.provider_id, job.payload, job.output) == (model.provider_id, {}, None)

    def test_without_a_worker_it_fails_at_once(self, god):
        model = _model()

        assert god.post(f"{MODELS}{model.pk}/test/").data == {"ok": False, "error": "No AI worker is online"}

    def test_the_next_model_of_the_role_is_tried(self, db, monkeypatch):
        _online_worker()
        provider = _provider()
        _model(provider, model_id="broken", default_rank=1)
        _model(provider, model_id="spare", default_rank=2)
        _model(provider, model_id="off", default_rank=0, enabled=False)
        _answer(monkeypatch, spare=_reply("hi"))

        response = ai_client.complete("default", [{"role": "user", "content": "x"}])

        assert ai_client.text_of(response) == "hi"

    def test_a_call_nobody_takes_times_out(self, db, monkeypatch):
        _online_worker()

        with pytest.raises(ai_client.AIError, match="in time"):
            ai_client.call(_model(), [], timeout=0.1)

        assert AIJob.objects.get().state == "failed"
