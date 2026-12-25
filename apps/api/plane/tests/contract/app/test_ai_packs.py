# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Token packs bought from the wallet, how they are spent, and when a sale is refused."""

# Python imports
import uuid
from datetime import timedelta

# Third party imports
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

# Module imports
from plane.ai import packs, quota, sales
from plane.billing.models import LedgerEntry, Plan
from plane.billing.services import wallet
from plane.db.models import (
    AIMemberQuota,
    AIPackPurchase,
    AIQuotaSettings,
    AITokenPack,
    AIWorkspaceQuota,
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


def _pack(**fields):
    return AITokenPack.objects.create(**{"name": "بسته", "tokens": 1000, "price_toman": 500, **fields})


def _fund(workspace, amount, user):
    wallet.grant_from_admin(
        workspace=workspace,
        amount_toman=amount,
        description="شارژ برای آزمون بسته‌ها",
        created_by=user,
        idempotency_key=str(uuid.uuid4()),
    )


def _buy(workspace, user, pack=None, **options):
    pack = pack or _pack()
    _fund(workspace, pack.price_toman, user)
    return packs.buy(workspace, pack, user, str(uuid.uuid4()), **options)


def _left(purchase):
    return AIPackPurchase.objects.get(pk=purchase.pk).remaining


def _share(workspace, tokens):
    AIWorkspaceQuota.objects.create(workspace=workspace, tokens_5h=tokens, tokens_daily=tokens, tokens_weekly=tokens)


@pytest.mark.contract
@pytest.mark.django_db
class TestBuying:
    def test_the_wallet_is_charged_once_for_one_request(self, workspace, create_user):
        pack = _pack()
        _fund(workspace, 2000, create_user)

        first = packs.buy(workspace, pack, create_user, "r1")
        again = packs.buy(workspace, pack, create_user, "r1")

        assert first.pk == again.pk
        assert LedgerEntry.objects.filter(source="ai_token_pack").count() == 1
        assert first.expires_at > timezone.now() + timedelta(days=29)

    def test_an_empty_wallet_buys_nothing(self, workspace, create_user):
        with pytest.raises(packs.PurchaseRefused) as refused:
            packs.buy(workspace, _pack(), create_user, "r1")

        assert refused.value.code == "insufficient_balance"
        assert not AIPackPurchase.objects.exists()

    def test_the_monthly_limit(self, workspace, create_user):
        pack = _pack(monthly_limit=1)
        _buy(workspace, create_user, pack)

        with pytest.raises(packs.PurchaseRefused) as refused:
            _buy(workspace, create_user, pack)

        assert refused.value.code == "pack_monthly_limit"

    def test_a_pack_for_other_plans_is_not_sold(self, workspace, create_user):
        pack = _pack()
        other, _ = Plan.objects.get_or_create(code="other-plan", defaults={"name": "Other"})
        pack.plans.add(other)

        with pytest.raises(packs.PurchaseRefused) as refused:
            _buy(workspace, create_user, pack)

        assert refused.value.code == "pack_not_on_sale"

    def test_the_flag_switched_off_refuses(self, workspace, create_user):
        from plane.billing.models import FeatureFlag, PlanFeatureFlag

        flag, _ = FeatureFlag.objects.update_or_create(code="ai_token_packs", defaults={"name": "p", "is_active": True})
        plan, _ = Plan.objects.update_or_create(code="free", defaults={"name": "Free", "is_active": True})
        PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": False})

        with pytest.raises(packs.PurchaseRefused):
            _buy(workspace, create_user)


@pytest.mark.contract
@pytest.mark.django_db
class TestSpending:
    def test_the_plan_is_spent_first_and_the_pack_after_it(self, workspace, create_user):
        _share(workspace, 100)
        bought = _buy(workspace, create_user)

        quota.reserve(workspace, create_user, 80)
        assert _left(bought) == 1000
        quota.reserve(workspace, create_user, 80)

        assert _left(bought) == 920
        # the pack's call does not eat the plan's share
        assert quota.usage(workspace)["weekly"]["used"] == 80
        assert quota.usage(workspace, user=create_user)["weekly"]["used"] == 160

    def test_a_pack_bought_to_be_used_first(self, workspace, create_user):
        bought = _buy(workspace, create_user, _pack(consume="before_plan"))

        quota.reserve(workspace, create_user, 80)

        assert _left(bought) == 920
        assert quota.usage(workspace)["daily"]["used"] == 0

    def test_what_a_call_does_not_use_goes_back(self, workspace, create_user):
        _share(workspace, 0)
        bought = _buy(workspace, create_user)

        held = quota.reserve(workspace, create_user, 600)
        quota.settle(held, 100, 50)
        assert _left(bought) == 850

        quota.release(quota.reserve(workspace, create_user, 600))
        assert _left(bought) == 850
        assert quota.usage(workspace, user=create_user)["5h"]["used"] == 150

    def test_two_packs_are_spent_the_one_ending_soonest_first(self, workspace, create_user):
        _share(workspace, 0)
        later = _buy(workspace, create_user, _pack(valid_days=60))
        sooner = _buy(workspace, create_user, _pack(valid_days=5))

        quota.reserve(workspace, create_user, 1200)

        assert (_left(sooner), _left(later)) == (0, 800)

    def test_an_ended_pack_is_not_spent(self, workspace, create_user):
        _share(workspace, 0)
        bought = _buy(workspace, create_user)
        AIPackPurchase.objects.filter(pk=bought.pk).update(expires_at=timezone.now() - timedelta(minutes=1))

        with pytest.raises(quota.QuotaExceeded):
            quota.reserve(workspace, create_user, 10)

    def test_a_pack_that_starts_at_first_use(self, workspace, create_user):
        _share(workspace, 0)
        bought = _buy(workspace, create_user, _pack(starts="first_use", valid_days=7))
        assert bought.expires_at is None

        quota.reserve(workspace, create_user, 10)

        assert AIPackPurchase.objects.get(pk=bought.pk).expires_at is not None

    @pytest.mark.parametrize("applies", [True, False])
    def test_the_member_cap_on_a_pack(self, workspace, create_user, applies):
        AIMemberQuota.objects.create(workspace=workspace, tokens_daily=50)
        _buy(workspace, create_user, _pack(member_cap_applies=applies))

        if applies:
            with pytest.raises(quota.QuotaExceeded) as refused:
                quota.reserve(workspace, create_user, 60)
            assert refused.value.scope == "member"
        else:
            quota.reserve(workspace, create_user, 60)

    def test_a_pack_that_keeps_the_five_hour_limit(self, workspace, create_user):
        AIWorkspaceQuota.objects.create(workspace=workspace, tokens_5h=100, tokens_daily=0, tokens_weekly=0)
        _buy(workspace, create_user, _pack(windows="only_5h"))

        quota.reserve(workspace, create_user, 80)
        with pytest.raises(quota.QuotaExceeded):
            quota.reserve(workspace, create_user, 80)

    def test_the_capacity_of_the_instance_binds_packs_too(self, workspace, create_user):
        _buy(workspace, create_user, _pack(consume="before_plan"))
        AIQuotaSettings.objects.create(capacity_daily=50, pack_policy="open")

        with pytest.raises(quota.QuotaExceeded) as refused:
            quota.reserve(workspace, create_user, 60)

        assert refused.value.scope == "instance"

    def test_rebuilt_counters_leave_pack_calls_out_of_the_share(self, workspace, create_user):
        _buy(workspace, create_user, _pack(consume="before_plan"))
        quota.reserve(workspace, create_user, 80)
        quota.forget_counters()

        assert quota.usage(workspace)["weekly"]["used"] == 0
        assert quota.usage(workspace, instance=True)["weekly"]["used"] == 80


@pytest.mark.contract
@pytest.mark.django_db
class TestSalesPolicy:
    @pytest.mark.parametrize(
        "policy,tokens,refused",
        [
            ("strict", 1000, False),
            ("strict", 1001, True),
            ("factor", 2000, False),
            ("factor", 2001, True),
            ("open", 10**9, False),
            ("stopped", 1, True),
        ],
    )
    def test_each_policy(self, policy, tokens, refused):
        config = AIQuotaSettings.objects.create(capacity_weekly=1000, pack_policy=policy)

        assert bool(sales.rejection(policy, {"weekly": tokens}, config)) is refused

    def test_without_a_capacity_nothing_is_refused(self):
        assert sales.rejection("strict", {"weekly": 10**12}) is None

    def test_by_real_usage(self, workspace, create_user):
        config = AIQuotaSettings.objects.create(capacity_daily=1000, usage_percent=50)
        assert sales.rejection("usage", {"daily": 1}, config) is None

        quota.reserve(workspace, create_user, 501)

        assert sales.rejection("usage", {"daily": 1}, config)

    def test_a_refused_pack_is_not_charged(self, workspace, create_user):
        AIQuotaSettings.objects.create(pack_policy="stopped")

        with pytest.raises(packs.PurchaseRefused) as refused:
            _buy(workspace, create_user)

        assert refused.value.code == "ai_sales_closed"
        assert not LedgerEntry.objects.filter(source="ai_token_pack").exists()

    def test_a_renewal_is_never_refused(self, workspace, create_user):
        from plane.billing.models import Subscription

        pro, _ = Plan.objects.get_or_create(code="pro-ai", defaults={"name": "Pro"})
        AIQuotaSettings.objects.create(plan_policy="stopped")
        assert sales.plan_rejection(workspace, "pro-ai")

        Subscription.objects.create(user=create_user, workspace=workspace, plan=pro, status="active")
        assert sales.plan_rejection(workspace, "pro-ai") is None
        assert sales.sold()["weekly"] == 4_000_000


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
class TestAPI:
    def test_a_pack_is_defined_in_god_mode_and_bought_in_the_workspace(
        self, god, session_client, workspace, create_user
    ):
        made = god.post(
            "/api/instances/ai-packs/", {"name": "Small", "tokens": 5000, "price_toman": 700}, format="json"
        )
        assert made.status_code == 201
        assert (made.data["valid_days"], made.data["consume"]) == (30, "after_plan")
        _fund(workspace, 1000, create_user)
        url = f"/api/workspaces/{workspace.slug}/ai-packs/{made.data['id']}/buy/"

        first = session_client.post(url, {"request_id": "request-1"}, format="json")
        again = session_client.post(url, {"request_id": "request-1"}, format="json")

        assert (first.status_code, again.data["id"]) == (201, first.data["id"])
        body = session_client.get(f"/api/workspaces/{workspace.slug}/ai-usage/").data
        assert body["shop"]["balance_toman"] == 300
        assert [row["remaining"] for row in body["packs"]] == [5000]

        broke = session_client.post(url, {"request_id": "request-2"}, format="json")
        assert (broke.status_code, broke.data["code"]) == (400, "insufficient_balance")

    def test_only_a_pack_that_lets_the_buyer_choose_can_be_switched(self, session_client, workspace, create_user):
        fixed = _buy(workspace, create_user)
        free = _buy(workspace, create_user, _pack(consume="buyer"), before_plan=True)
        assert free.before_plan is True
        base = f"/api/workspaces/{workspace.slug}/ai-purchases/"

        assert session_client.patch(f"{base}{free.pk}/", {"before_plan": False}, format="json").status_code == 200
        assert session_client.patch(f"{base}{fixed.pk}/", {"before_plan": True}, format="json").status_code == 400

    @pytest.mark.parametrize(
        "data", [{"tokens": 0}, {"price_toman": -1}, {"consume": "x"}, {"plans": ["nope"]}, {"valid_days": 0}]
    )
    def test_bad_packs_are_refused(self, god, data):
        body = {"name": "n", "tokens": 1, "price_toman": 1, **data}

        assert god.post("/api/instances/ai-packs/", body, format="json").status_code == 400

    def test_the_policies_are_changed_and_reported(self, god):
        response = god.patch(
            "/api/instances/ai-quota/",
            {"plan_policy": "strict", "congestion_policy": "priority", "sales_factor": 3, "usage_percent": 60},
            format="json",
        )

        assert response.status_code == 200
        body = god.get("/api/instances/ai-quota/").data
        assert body["settings"]["sales_factor"] == 3.0
        assert body["sold"]["weekly"] == 0 and body["alerts"] == []
        assert god.patch("/api/instances/ai-quota/", {"plan_policy": "nope"}, format="json").status_code == 400
