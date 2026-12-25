# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Token quota: three layers, three windows, reserved before the call and settled after it."""

# Python imports
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

# Third party imports
import pytest
from django.db import connections
from django.utils import timezone
from rest_framework.test import APIClient

# Module imports
from plane.ai import client as ai_client
from plane.ai import quota
from plane.ai.workers import PROTOCOL
from plane.db.models import (
    AIJob,
    AIMemberQuota,
    AIModel,
    AIProvider,
    AIQuotaSettings,
    AIUsage,
    AIWorker,
    AIWorkspaceQuota,
    DomainEvent,
    User,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin
from plane.settings.redis import redis_instance


@pytest.fixture(autouse=True)
def clean_counters(db):
    def wipe():
        redis = redis_instance()
        for key in redis.scan_iter("aiq:*"):
            redis.delete(key)

    wipe()
    yield
    wipe()


def _limit(workspace, **values):
    AIWorkspaceQuota.objects.create(workspace=workspace, **values)


def _used(workspace, user=None, instance=False):
    return {w: row["used"] for w, row in quota.usage(workspace, user=user, instance=instance).items()}


@pytest.mark.contract
@pytest.mark.django_db
class TestReserve:
    def test_defaults_apply_without_any_setting(self, workspace, create_user):
        shares = quota.usage(workspace)
        assert [shares[w]["limit"] for w in quota.WINDOWS] == [200_000, 1_000_000, 4_000_000]
        assert quota.usage(workspace, user=create_user)["5h"]["limit"] is None
        assert quota.usage(workspace, instance=True)["5h"]["limit"] is None

    def test_a_reservation_counts_on_every_layer_and_settles_to_what_was_used(self, workspace, create_user):
        held = quota.reserve(workspace, create_user, 1000)
        assert _used(workspace)["weekly"] == 1000

        quota.settle(held, 100, 50)

        for counted in (_used(workspace), _used(workspace, user=create_user), _used(workspace, instance=True)):
            assert counted == {"5h": 150, "daily": 150, "weekly": 150}
        row = AIUsage.objects.get(pk=held.usage_id)
        assert (row.state, row.input_tokens, row.output_tokens, row.tokens) == ("settled", 100, 50, 150)

    def test_settling_twice_or_releasing_after_changes_nothing(self, workspace, create_user):
        held = quota.reserve(workspace, create_user, 1000)
        quota.settle(held, 10, 0)
        quota.settle(held, 500, 0)
        quota.release(held)

        assert _used(workspace)["daily"] == 10

    def test_a_released_call_costs_nothing(self, workspace, create_user):
        quota.release(quota.reserve(workspace, create_user, 1000))

        assert _used(workspace)["5h"] == 0

    @pytest.mark.parametrize("window", quota.WINDOWS)
    def test_each_window_of_the_workspace_is_enforced(self, workspace, create_user, window):
        _limit(workspace, **{f"tokens_{window}": 500})
        quota.reserve(workspace, create_user, 400)

        with pytest.raises(quota.QuotaExceeded) as refused:
            quota.reserve(workspace, create_user, 101)

        assert (refused.value.scope, refused.value.window) == ("workspace", window)
        assert refused.value.resets_at > timezone.now()
        # nothing of the refused call was counted anywhere
        assert _used(workspace, user=create_user)["5h"] == 400
        quota.reserve(workspace, create_user, 100)

    def test_a_call_that_can_never_fit_has_no_reset_time(self, workspace, create_user):
        _limit(workspace, tokens_5h=100)

        with pytest.raises(quota.QuotaExceeded) as refused:
            quota.reserve(workspace, create_user, 101)

        assert refused.value.resets_at is None

    def test_the_cap_of_a_member_and_the_general_cap(self, workspace, create_user):
        AIMemberQuota.objects.create(workspace=workspace, tokens_daily=100)
        with pytest.raises(quota.QuotaExceeded) as refused:
            quota.reserve(workspace, create_user, 101)
        assert refused.value.scope == "member"

        AIMemberQuota.objects.create(workspace=workspace, member=create_user, tokens_daily=1000)
        quota.reserve(workspace, create_user, 101)

    def test_the_capacity_of_the_instance(self, workspace, create_user):
        AIQuotaSettings.objects.create(capacity_weekly=100)

        with pytest.raises(quota.QuotaExceeded) as refused:
            quota.reserve(workspace, create_user, 101)

        assert (refused.value.scope, refused.value.window) == ("instance", "weekly")

    def test_one_event_is_written_when_a_quota_runs_out(self, workspace, create_user):
        _limit(workspace, tokens_5h=10)
        for _ in range(3):
            with pytest.raises(quota.QuotaExceeded):
                quota.reserve(workspace, create_user, 11)

        assert DomainEvent.objects.filter(type="ai.quota_exhausted", workspace_id=workspace.id).count() == 1

    def test_lost_counters_are_rebuilt_from_the_ledger(self, workspace, create_user):
        quota.settle(quota.reserve(workspace, create_user, 1000), 70, 30)
        quota.reserve(workspace, create_user, 500)
        old = quota.reserve(workspace, create_user, 900)
        AIUsage.objects.filter(pk=old.usage_id).update(created_at=timezone.now() - timedelta(days=30))
        for key in redis_instance().scan_iter("aiq:*"):
            redis_instance().delete(key)

        assert _used(workspace, user=create_user) == {"5h": 600, "daily": 600, "weekly": 600}

    def test_the_five_hour_window_slides(self, workspace, create_user):
        held = quota.reserve(workspace, create_user, 300)
        AIUsage.objects.filter(pk=held.usage_id).update(created_at=timezone.now() - timedelta(hours=6))
        for key in redis_instance().scan_iter("aiq:*"):
            redis_instance().delete(key)

        assert _used(workspace)["5h"] == 0


@pytest.mark.contract
@pytest.mark.django_db(transaction=True)
def test_calls_at_the_same_time_never_pass_a_limit(workspace, create_user):
    _limit(workspace, tokens_5h=1000)

    def attempt(_):
        try:
            quota.reserve(workspace, create_user, 100)
            return True
        except quota.QuotaExceeded:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(40)))

    assert results.count(True) == 10
    assert _used(workspace)["5h"] == 1000


@pytest.mark.contract
@pytest.mark.django_db
class TestPlanShares:
    """The plan's flags: their figure is the share, and switched off they give nothing."""

    def test_the_admin_figure_wins_over_the_plan_and_the_flag_off_gives_zero(self, workspace):
        from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag

        flag, _ = FeatureFlag.objects.update_or_create(
            code="ai_tokens_5h", defaults={"name": "5h", "limit_type": "number", "is_active": True}
        )
        plan, _ = Plan.objects.update_or_create(code="free", defaults={"name": "Free", "is_active": True})
        grant, _ = PlanFeatureFlag.objects.update_or_create(
            plan=plan, feature_flag=flag, defaults={"is_enabled": True, "limit_value": 700}
        )
        assert quota.workspace_limits(workspace)["5h"] == 700

        grant.is_enabled = False
        grant.save()
        assert quota.workspace_limits(workspace)["5h"] == 0

        _limit(workspace, tokens_5h=50)
        assert quota.workspace_limits(workspace)["5h"] == 50


@pytest.fixture
def model(db):
    provider = AIProvider.objects.create(name="p", base_url="https://api.example.com")
    AIWorker.objects.create(name="w", state="active", protocol_version=PROTOCOL, last_seen_at=timezone.now())
    return AIModel.objects.create(provider=provider, model_id="m", default_rank=1, max_output=100)


def _worker_answers(monkeypatch, state="done", output=None, error=""):
    def work(_seconds):
        AIJob.objects.filter(state="queued").update(state=state, output=output, error=error)

    monkeypatch.setattr(ai_client.time, "sleep", work)


def _ask(workspace, user):
    return ai_client.complete("default", [{"role": "user", "content": "hello"}], workspace=workspace, user=user)


@pytest.mark.contract
@pytest.mark.django_db
class TestCalls:
    def test_an_answered_call_is_charged_what_the_service_says(self, workspace, create_user, model, monkeypatch):
        _worker_answers(monkeypatch, output={"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}})

        _ask(workspace, create_user)

        row = AIUsage.objects.get()
        assert (row.state, row.tokens, row.model_id) == ("settled", 10, model.id)
        assert _used(workspace)["daily"] == 10

    def test_a_service_silent_about_usage_is_charged_the_reservation(self, workspace, create_user, model, monkeypatch):
        _worker_answers(monkeypatch, output={"choices": []})

        _ask(workspace, create_user)

        assert AIUsage.objects.get().tokens > 100

    def test_a_failed_call_costs_nothing(self, workspace, create_user, model, monkeypatch):
        _worker_answers(monkeypatch, state="failed", error="HTTP 500")

        with pytest.raises(ai_client.AIError):
            _ask(workspace, create_user)

        assert (AIUsage.objects.get().state, _used(workspace)["daily"]) == ("released", 0)

    def test_no_job_is_made_once_the_quota_is_used_up(self, workspace, create_user, model):
        _limit(workspace, tokens_5h=50)

        with pytest.raises(quota.QuotaExceeded):
            _ask(workspace, create_user)

        assert not AIJob.objects.exists()

    def test_the_assistant_endpoint_answers_429_with_the_reason(self, session_client, workspace, model):
        _limit(workspace, tokens_5h=50)

        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/ai-assistant/", {"task": "t", "prompt": "p"}, format="json"
        )

        assert response.status_code == 429
        assert response.data["code"] == "ai_quota_exhausted"
        assert (response.data["scope"], response.data["window"]) == ("workspace", "5h")


@pytest.mark.contract
@pytest.mark.django_db
def test_the_reject_policy_refuses_instead_of_queueing(workspace, create_user, model):
    AIQuotaSettings.objects.create(congestion_policy="reject")
    for _ in range(model.provider.max_concurrency):
        AIJob.objects.create(kind="chat", provider=model.provider)

    with pytest.raises(ai_client.AIBusy):
        _ask(workspace, create_user)

    assert AIJob.objects.count() == model.provider.max_concurrency
    assert _used(workspace)["daily"] == 0


@pytest.fixture
def member_client(db, workspace):
    member = User.objects.create(email="member@example.com", username="member")
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15, is_active=True)
    client = APIClient()
    client.force_authenticate(user=member)
    client.user = member
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceAPI:
    def test_the_admin_sees_everyone_and_sets_caps(self, session_client, workspace, member_client):
        url = f"/api/workspaces/{workspace.slug}/ai-quotas/"
        member = str(member_client.user.id)
        assert session_client.put(url, {"member": None, "tokens_daily": 500}, format="json").status_code == 204
        assert session_client.put(url, {"member": member, "tokens_daily": 90}, format="json").status_code == 204
        quota.reserve(workspace, member_client.user, 40)

        body = session_client.get(f"/api/workspaces/{workspace.slug}/ai-usage/").data

        assert body["can_manage"] is True
        assert body["default_cap"]["tokens_daily"] == 500
        [row] = [row for row in body["members"] if row["id"] == member]
        assert (row["cap"]["tokens_daily"], row["used"]["daily"]) == (90, 40)
        assert body["workspace"]["daily"]["used"] == 40

        assert session_client.put(url, {"member": member}, format="json").status_code == 204
        assert quota.member_limits(workspace, member_client.user)["daily"] == 500

    def test_a_member_sees_only_their_own_and_cannot_set_caps(self, workspace, member_client):
        body = member_client.get(f"/api/workspaces/{workspace.slug}/ai-usage/").data

        assert body["can_manage"] is False
        assert set(body) == {"can_manage", "me", "blocked"}
        url = f"/api/workspaces/{workspace.slug}/ai-quotas/"
        assert member_client.put(url, {"member": None, "tokens_daily": 1}, format="json").status_code == 403

    def test_a_member_is_told_when_the_workspace_has_nothing_left(self, workspace, member_client):
        _limit(workspace, tokens_daily=0)

        body = member_client.get(f"/api/workspaces/{workspace.slug}/ai-usage/").data

        assert list(body["blocked"]) == ["daily"]

    @pytest.mark.parametrize("data", [{"tokens_daily": -1}, {"tokens_daily": "5"}, {"member": "nobody"}])
    def test_bad_figures_are_refused(self, session_client, workspace, data):
        url = f"/api/workspaces/{workspace.slug}/ai-quotas/"

        assert session_client.put(url, data, format="json").status_code == 400


@pytest.fixture
def god(db, create_user):
    instance = Instance.objects.create(
        instance_name="i", instance_id="i", current_version="1", last_checked_at=timezone.now()
    )
    InstanceAdmin.objects.create(instance=instance, user=create_user, role=20)
    client = APIClient()
    client.force_authenticate(user=create_user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestInstanceAPI:
    def test_capacity_defaults_and_one_workspaces_own_figure(self, god, workspace, create_user):
        response = god.patch("/api/instances/ai-quota/", {"capacity_daily": 1000, "default_5h": 123}, format="json")
        assert response.status_code == 200
        assert response.data["capacity_daily"] == 1000
        assert quota.workspace_limits(workspace)["5h"] in (123, 200_000)

        url = f"/api/instances/ai-quota/workspaces/{workspace.id}/"
        assert god.put(url, {"tokens_5h": 77}, format="json").status_code == 204
        quota.reserve(workspace, create_user, 10)

        body = god.get("/api/instances/ai-quota/").data

        assert body["usage"]["daily"] == {**body["usage"]["daily"], "limit": 1000, "used": 10}
        [row] = body["workspaces"]
        assert (row["slug"], row["limits"]["5h"], row["used"]["weekly"]) == (workspace.slug, 77, 10)

    @pytest.mark.parametrize(
        "data", [{"capacity_5h": -1}, {"default_5h": None}, {"timezone": "Mars/Base"}, {"week_start": 7}]
    )
    def test_bad_settings_are_refused(self, god, data):
        assert god.patch("/api/instances/ai-quota/", data, format="json").status_code == 400

    def test_only_the_instance_admin_gets_in(self, session_client):
        assert session_client.get("/api/instances/ai-quota/").status_code in (401, 403)
