# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A cheaper plan bought mid-period waits for the paid period to end, and nothing paid is lost."""

# the fixtures imported from the wiring tests are taken as arguments
# ruff: noqa: F811

# Python imports
from datetime import timedelta

# Third party imports
import pytest

# Django imports
from django.utils import timezone

# Module imports
from plane.billing.models import BillingCycle, Subscription, SubscriptionStatus
from plane.billing.services import payment as payment_service
from plane.billing.services.entitlements import get_workspace_entitlement, resolve_workspace_plan
from plane.billing.tests.conftest import make_gateway
from plane.billing.tests.test_upgrade_wiring import buy, make_plan, member, no_retry, pay, subscribe  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)

MONTH = timedelta(days=31)


def two_plans():
    return make_plan("basic", 1, 1_000_000), make_plan("pro", 2, 2_000_000)


def active(workspace):
    return Subscription.objects.filter(workspace=workspace, status=SubscriptionStatus.ACTIVE)


def time_passes(workspace, days):
    """Move every date of the workspace's subscriptions into the past."""
    for subscription in active(workspace):
        subscription.starts_at -= timedelta(days=days)
        subscription.ends_at -= timedelta(days=days)
        subscription.save()


def test_a_downgrade_leaves_the_running_plan_until_its_end(member, monkeypatch, no_retry):
    workspace, user = member
    basic, pro = two_plans()
    running = subscribe(workspace, user, pro, days_left=15, charge=2_000_000)

    order = buy(monkeypatch, user, workspace, basic, "DOWN")

    assert order["invoice"].total_toman == 1_000_000
    running.refresh_from_db()
    assert running.status == SubscriptionStatus.ACTIVE
    assert resolve_workspace_plan(workspace) == pro
    queued = active(workspace).get(plan=basic)
    assert queued.starts_at == running.ends_at
    assert queued.ends_at == running.ends_at + MONTH


def test_the_cheaper_plan_takes_over_when_the_paid_period_ends(member, monkeypatch, no_retry):
    workspace, user = member
    basic, pro = two_plans()
    subscribe(workspace, user, pro, days_left=15, charge=2_000_000)
    buy(monkeypatch, user, workspace, basic, "DOWN")

    time_passes(workspace, 16)

    assert resolve_workspace_plan(workspace) == basic


def test_the_entitlement_names_the_plan_that_is_queued(member, monkeypatch, no_retry):
    workspace, user = member
    basic, pro = two_plans()
    running = subscribe(workspace, user, pro, days_left=15, charge=2_000_000)
    assert get_workspace_entitlement(workspace)["scheduled_plan"] is None

    buy(monkeypatch, user, workspace, basic, "DOWN")

    queued = get_workspace_entitlement(workspace)["scheduled_plan"]
    assert queued["code"] == "basic"
    assert queued["starts_at"] == running.ends_at.isoformat()


def test_renewing_the_running_plan_pushes_the_queued_one_back(member, monkeypatch, no_retry):
    workspace, user = member
    basic, pro = two_plans()
    running = subscribe(workspace, user, pro, days_left=15, charge=2_000_000)
    buy(monkeypatch, user, workspace, basic, "DOWN")

    buy(monkeypatch, user, workspace, pro, "RENEW")

    renewed = active(workspace).get(plan=pro)
    queued = active(workspace).get(plan=basic)
    assert renewed.ends_at == running.ends_at + MONTH
    assert (queued.starts_at, queued.ends_at) == (renewed.ends_at, renewed.ends_at + MONTH)


def test_an_upgrade_keeps_the_queued_plan_for_afterwards(member, monkeypatch, no_retry):
    workspace, user = member
    basic, pro = two_plans()
    top = make_plan("top", 3, 3_000_000)
    subscribe(workspace, user, pro, days_left=15, charge=2_000_000)
    buy(monkeypatch, user, workspace, basic, "DOWN")

    buy(monkeypatch, user, workspace, top, "UP")

    upgraded = active(workspace).get(plan=top)
    queued = active(workspace).get(plan=basic)
    assert resolve_workspace_plan(workspace) == top
    assert (queued.starts_at, queued.ends_at) == (upgraded.ends_at, upgraded.ends_at + MONTH)


def test_an_order_with_fewer_seats_does_not_shrink_the_running_period(member, monkeypatch, no_retry):
    workspace, user = member
    plan = make_plan("pro", 1, 1_000_000)
    running = subscribe(workspace, user, plan, days_left=15, charge=1_000_000)
    running.seats = 5
    running.save()
    # a renewal proforma carries no quote, so the callback has to protect the seats itself
    invoice = payment_service.issue_invoice(
        user=user, plan=plan, seats=3, cycle=BillingCycle.MONTHLY, workspace_slug=workspace.slug
    )
    make_gateway("zarinpal")
    transaction = payment_service.PaymentTransaction.objects.create(
        invoice=invoice,
        user=user,
        gateway_code="zarinpal",
        gateway_token="FEW",
        amount_toman=invoice.total_toman,
        status="redirected",
    )

    pay(monkeypatch, {"invoice": invoice, "transaction": transaction}, "FEW")

    running.refresh_from_db()
    assert (running.seats, running.status) == (5, SubscriptionStatus.ACTIVE)
    queued = active(workspace).exclude(pk=running.pk).get()
    assert (queued.seats, queued.starts_at) == (3, running.ends_at)


def test_a_no_extension_upgrade_charges_the_difference_and_keeps_the_end_date(member, monkeypatch, no_retry):
    workspace, user = member
    basic, pro = two_plans()
    basic.proration_mode = basic.PRORATION_NO_EXTENSION
    basic.save()
    running = subscribe(workspace, user, basic, days_left=15.5, charge=1_000_000)

    order = buy(monkeypatch, user, workspace, pro, "UP-FLAT")

    # half a month of pro (1,000,000) less the unused half of basic (500,000)
    assert order["invoice"].total_toman == 500_000
    upgraded = active(workspace).get()
    assert upgraded.plan == pro
    assert upgraded.ends_at == running.ends_at
    assert upgraded.starts_at <= timezone.now()
