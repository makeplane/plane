# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which models a workspace and its members may use."""

# Python imports
import importlib

# Third party imports
import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

# Module imports
from plane.ai import access, client as ai_client
from plane.billing.models import FeatureFlag, PlanFeatureFlag
from plane.billing.tests.conftest import force_instance_admin_login, instance, instance_admin  # noqa: F401
from plane.db.models import AIModel, AIProvider, User, WorkspaceMember


@pytest.fixture(autouse=True)
def flags(db):
    for name in ("0056_register_ai_assistant_flag", "0057_register_ai_model_access_flag"):
        importlib.import_module(f"plane.billing.migrations.{name}").register_flag(django_apps, None)


@pytest.fixture
def models(db):
    provider = AIProvider.objects.create(name="p", base_url="https://api.example.com")
    first = AIModel.objects.create(provider=provider, model_id="first", label="Fast", default_rank=1)
    second = AIModel.objects.create(provider=provider, model_id="second", supports_vision=True)
    return first, second


@pytest.fixture
def admin_client(db, instance_admin):  # noqa: F811
    User.objects.filter(pk=instance_admin.pk).update(username="instance-admin")
    api = APIClient()
    force_instance_admin_login(api, instance_admin)
    return api


@pytest.fixture
def member(workspace):
    user = User.objects.create(email="member@plane.so", username="member", display_name="member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


def client_of(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


def url(workspace, name):
    return f"/api/workspaces/{workspace.slug}/{name}/"


def labels(response):
    return [m["label"] for m in response.data["models"]]


@pytest.fixture
def called(monkeypatch):
    """The models that would have been called."""
    seen = []
    monkeypatch.setattr(ai_client, "call", lambda model, messages, **options: seen.append(model.model_id) or {})
    return seen


def ask(workspace, user, **options):
    return ai_client.complete("default", [{"role": "user", "content": "x"}], workspace=workspace, user=user, **options)


@pytest.mark.django_db
class TestWhatIsOpen:
    def test_every_model_is_open_at_first(self, workspace, member, models):
        response = client_of(member).get(url(workspace, "ai-models"))
        assert sorted(labels(response)) == ["Fast", "second"]
        shown = next(m for m in response.data["models"] if m["label"] == "second")
        assert shown["supports_vision"] is True and shown["supports_documents"] is False
        # what is behind a model is not a member's business
        assert not {"model_id", "provider", "base_url"} & set(shown)

    def test_off_for_the_workspace(self, session_client, workspace, member, models):
        body = {"model": str(models[0].pk), "allowed": False}
        response = session_client.patch(url(workspace, "ai-model-access"), body, format="json")
        assert response.status_code == 200
        assert [m["allowed"] for m in response.data["models"] if m["label"] == "Fast"] == [False]
        assert labels(client_of(member).get(url(workspace, "ai-models"))) == ["second"]

    def test_off_for_one_member_only(self, session_client, workspace, member, models, create_user):
        body = {"model": str(models[1].pk), "allowed": False, "member": str(member.pk)}
        assert session_client.patch(url(workspace, "ai-model-access"), body, format="json").status_code == 200
        assert labels(client_of(member).get(url(workspace, "ai-models"))) == ["Fast"]
        assert len(access.available(workspace, create_user)) == 2

    def test_on_again(self, session_client, workspace, models):
        for allowed in (False, False, True):
            body = {"model": str(models[0].pk), "allowed": allowed}
            session_client.patch(url(workspace, "ai-model-access"), body, format="json")
        assert len(access.available(workspace)) == 2

    def test_a_member_may_not_manage(self, workspace, member, models):
        api = client_of(member)
        assert api.get(url(workspace, "ai-model-access")).status_code == 403
        body = {"model": str(models[0].pk), "allowed": False}
        assert api.patch(url(workspace, "ai-model-access"), body, format="json").status_code == 403

    def test_bad_requests(self, session_client, workspace, models):
        for body in ({"model": "x", "allowed": False}, {"model": str(models[0].pk)}, {}):
            assert session_client.patch(url(workspace, "ai-model-access"), body, format="json").status_code == 400
        outsider = User.objects.create(email="o@plane.so", username="o")
        body = {"model": str(models[0].pk), "allowed": False, "member": str(outsider.pk)}
        assert session_client.patch(url(workspace, "ai-model-access"), body, format="json").status_code == 400

    def test_flag_off_opens_everything_and_hides_the_switches(self, session_client, workspace, models):
        access.set_allowed(workspace, models[0], False)
        # an active flag is one a plan has to grant
        FeatureFlag.objects.filter(code="ai_model_access").update(is_active=True)
        PlanFeatureFlag.objects.filter(feature_flag__code="ai_model_access").delete()
        assert len(access.available(workspace)) == 2
        assert session_client.get(url(workspace, "ai-model-access")).status_code == 403


@pytest.mark.django_db
class TestCalls:
    def test_the_chosen_model_is_called(self, workspace, member, models, called):
        ask(workspace, member, model=str(models[1].pk))
        assert called == ["second"]

    def test_without_a_choice_the_ranked_one(self, workspace, member, models, called):
        ask(workspace, member)
        assert called == ["first"]

    def test_a_model_switched_off_is_never_called(self, workspace, member, models, called):
        access.set_allowed(workspace, models[0], False, user=member)
        with pytest.raises(ai_client.ModelNotAllowed):
            ask(workspace, member, model=str(models[0].pk))
        ask(workspace, member)  # the unranked one serves
        assert called == ["second"]

    def test_nothing_open(self, workspace, member, models, called):
        for model in models:
            access.set_allowed(workspace, model, False)
        with pytest.raises(ai_client.AIError):
            ask(workspace, member)
        assert called == []

    def test_the_assistant_refuses_a_model_that_is_not_open(self, session_client, workspace, models):
        access.set_allowed(workspace, models[1], False)
        response = session_client.get(url(workspace, "assistant"))
        assert [m["label"] for m in response.data["models"]] == ["Fast"]
        body = {"message": "hi", "model": str(models[1].pk)}
        response = session_client.post(url(workspace, "assistant") + "conversations/", body, format="json")
        assert response.status_code == 403 and response.data["code"] == "model_not_allowed"

    def test_the_assistant_keeps_the_choice(self, session_client, workspace, models):
        body = {"message": "hi", "model": str(models[1].pk)}
        response = session_client.post(url(workspace, "assistant") + "conversations/", body, format="json")
        assert response.status_code == 201 and response.data["model"] == str(models[1].pk)


@pytest.mark.django_db
class TestAdmin:
    URL = "/api/instances/ai-providers/"

    def test_a_service_with_its_models_at_once(self, admin_client):
        body = {
            "name": "DeepSeek",
            "base_url": "https://api.deepseek.com",
            "api_key": "test-key",
            "models": [
                {"model_id": "deepseek-chat", "label": "سریع", "context_length": 128000, "supports_documents": True},
                {"model_id": "deepseek-reasoner", "enabled": False},
            ],
        }
        response = admin_client.post(self.URL, body, format="json")
        assert response.status_code == 201, response.data
        first, second = response.data["models"]
        assert (first["label"], first["context_length"], first["supports_documents"]) == ("سریع", 128000, True)
        assert (first["default_rank"], second["default_rank"], second["enabled"]) == (1, 2, False)

    @pytest.mark.parametrize("models", ["x", [{"model_id": "a"}, {"model_id": "a"}], [{"model_id": ""}]])
    def test_a_bad_model_writes_nothing(self, admin_client, models):
        body = {"name": "n", "base_url": "https://api.example.com", "models": models}
        assert admin_client.post(self.URL, body, format="json").status_code == 400
        assert AIProvider.objects.count() == 0
