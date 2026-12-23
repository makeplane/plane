# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Seat prices: a yearly seat, and seats added while a period is running.

A yearly extra seat costs twelve monthly seats less twenty percent. More seats
on the running plan and cycle cost only their price for the time left, and the
end date stays where it was.
"""

# Python imports
from datetime import datetime

# Third party imports
import pytest

# Django imports
from django.utils import timezone

# Module imports
from plane.billing.models import BillingCycle, Invoice, RoutingStrategy, Subscription
from plane.billing.services import payment as payment_service
from plane.billing.services.payment import BillingError
from plane.billing.services.renewal import get_or_create_renewal_invoice
from plane.billing.services.upgrade import quote_for_workspace
from plane.billing.tests.conftest import force_instance_admin_login, make_gateway
from plane.billing.tests.gateways_stub import StubAdapter
from plane.billing.tests.test_payment_service import configuring, install_adapters
from plane.billing.tests.test_upgrade_wiring import (
    buy,
    live_subscription,
    make_plan,
    member,  # noqa: F401
    no_retry,  # noqa: F401
    pay,
    subscribe,
)

pytestmark = pytest.mark.django_db(transaction=True)


def seat_plan(lock_days=0):
    """1,000,000 a month with one seat, 1,000,000 a month for each further one."""
    plan = make_plan("team", 1, 1_000_000, lock_days=lock_days)
    plan.yearly_price_toman = 10_000_000
    plan.per_seat_price_toman = 1_000_000
    plan.included_seats = 1
    plan.max_seats = 20
    plan.save()
    return plan


def seated(workspace, user, plan, days_left, seats=1):
    subscription = subscribe(workspace, user, plan, days_left=days_left, charge=1_000_000)
    subscription.seats = seats
    subscription.save()
    return subscription


def order_only(monkeypatch, user, workspace, plan, token, seats, cycle=BillingCycle.MONTHLY):
    """Place an order and leave it unpaid."""
    make_gateway("zarinpal")
    configuring(monkeypatch, RoutingStrategy.PRIORITY, ["zarinpal"])
    install_adapters(monkeypatch, zarinpal=StubAdapter("zarinpal", redirect_url="https://pay/1", token=token))
    return payment_service.create_payment_order(
        user=user, plan_code=plan.code, seats=seats, cycle=cycle, workspace_slug=workspace.slug
    )


def blocked_reason(order):
    return Invoice.objects.get(pk=order["invoice"].pk).metadata.get("activation_blocked")


# ----------------------------------------------------------------- yearly seats


def test_a_yearly_seat_costs_twelve_months_less_twenty_percent():
    plan = seat_plan()

    assert plan.calculate_subtotal(10, BillingCycle.YEARLY) == 10_000_000 + 9 * 9_600_000
    assert plan.calculate_subtotal(10, BillingCycle.MONTHLY) == 10_000_000


def test_the_yearly_quote_and_plan_list_show_the_yearly_seat_price(client, member):  # noqa: F811
    _, user = member
    plan = seat_plan()
    client.force_login(user)

    body = client.get(f"/api/billing/plans/{plan.code}/quote/?cycle=yearly&seats=3").json()
    listed = client.get("/api/billing/plans/").json()["results"][0]

    assert body["per_seat_price_toman"] == 9_600_000
    assert body["extra_seats_total_toman"] == 19_200_000
    assert body["total_toman"] == 29_200_000
    assert listed["per_seat_price_yearly_toman"] == 9_600_000


def test_monthly_recurring_revenue_uses_the_yearly_seat_price(client, member, instance_admin):  # noqa: F811
    workspace, user = member
    subscription = seated(workspace, user, seat_plan(), days_left=200, seats=2)
    subscription.cycle = BillingCycle.YEARLY
    subscription.save()
    force_instance_admin_login(client, instance_admin)

    body = client.get("/api/billing/admin/analytics/").json()

    assert body["summary"]["mrr_toman"] == (10_000_000 + 9_600_000) // 12


# ------------------------------------------------------- seats added mid-period


def test_added_seats_cost_their_share_of_the_time_left(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    existing = seated(workspace, user, plan, days_left=20)

    order = buy(monkeypatch, user, workspace, plan, "ADD", seats=3)

    # two more seats at 1,000,000 a month for 20 of 31 days
    assert order["invoice"].total_toman == 1_290_000
    assert order["invoice"].subtotal_toman == 1_290_000
    assert order["invoice"].discount_toman == 0
    renewed = live_subscription(workspace)
    assert renewed.seats == 3
    assert renewed.ends_at == existing.ends_at


def test_the_quote_says_it_is_adding_seats(client, member):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    existing = seated(workspace, user, plan, days_left=20)
    client.force_login(user)

    body = client.get(f"/api/billing/plans/{plan.code}/quote/?seats=3&workspace_slug={workspace.slug}").json()

    assert body["purchase_kind"] == "seat_addon"
    assert body["total_toman"] == 1_290_000
    assert body["added_seats"] == 2
    assert datetime.fromisoformat(body["new_ends_at"]) == existing.ends_at


def test_time_left_from_an_earlier_renewal_is_charged_too(member):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    seated(workspace, user, plan, days_left=51)

    quoted = quote_for_workspace(workspace=workspace, plan=plan, seats=3, cycle=BillingCycle.MONTHLY)

    assert quoted.payable_toman == 3_290_000


def test_a_few_minutes_left_still_costs_something(member):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    seated(workspace, user, plan, days_left=0.001)

    quoted = quote_for_workspace(workspace=workspace, plan=plan, seats=3, cycle=BillingCycle.MONTHLY)

    assert quoted.payable_toman == 1000


def test_seats_can_be_added_inside_the_renewal_lock(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan(lock_days=25)
    seated(workspace, user, plan, days_left=20)

    buy(monkeypatch, user, workspace, plan, "ADD", seats=3)

    assert live_subscription(workspace).seats == 3
    with pytest.raises(BillingError, match="locked"):
        payment_service.create_payment_order(
            user=user,
            plan_code=plan.code,
            seats=3,
            cycle=BillingCycle.MONTHLY,
            workspace_slug=workspace.slug,
        )


def test_fewer_seats_start_after_the_running_period(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    existing = seated(workspace, user, plan, days_left=20, seats=3)

    order = buy(monkeypatch, user, workspace, plan, "LESS", seats=2)

    assert order["invoice"].total_toman == 2_000_000
    existing.refresh_from_db()
    assert existing.seats == 3
    queued = Subscription.objects.exclude(pk=existing.pk).get()
    assert (queued.seats, queued.starts_at) == (2, existing.ends_at)
    assert queued.ends_at == existing.ends_at + timezone.timedelta(days=31)


def test_more_seats_with_another_cycle_renews_and_pays_for_the_time_left(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    existing = seated(workspace, user, plan, days_left=20)

    order = buy(monkeypatch, user, workspace, plan, "YEAR", seats=3, cycle=BillingCycle.YEARLY)

    # a year with three seats, plus the two new seats for the 20 days left of the month
    assert order["invoice"].total_toman == 29_200_000 + 1_290_000
    assert order["invoice"].subtotal_toman == order["invoice"].total_toman
    renewed = live_subscription(workspace)
    assert renewed.seats == 3
    assert renewed.ends_at == existing.ends_at + timezone.timedelta(days=365)


def test_an_upgrade_after_adding_seats_credits_what_they_cost(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    seated(workspace, user, plan, days_left=20)
    buy(monkeypatch, user, workspace, plan, "ADD", seats=3)
    high = make_plan("high", 2, 5_000_000)

    quoted = quote_for_workspace(workspace=workspace, plan=high, seats=1, cycle=BillingCycle.MONTHLY)

    # 20 of 31 days of the first payment (645,161) and the whole seat payment
    assert quoted.credit_applied_toman == 1_935_000


def test_seats_paid_after_the_period_ended_change_nothing(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    existing = seated(workspace, user, plan, days_left=20)
    order = order_only(monkeypatch, user, workspace, plan, "LATE", seats=3)
    ended = timezone.now() - timezone.timedelta(days=1)
    Subscription.objects.filter(pk=existing.pk).update(ends_at=ended)

    pay(monkeypatch, order, "LATE")

    existing.refresh_from_db()
    assert (existing.seats, existing.ends_at) == (1, ended)
    assert Subscription.objects.count() == 1
    assert blocked_reason(order) == "seat_addon_stale"


def test_seats_priced_before_a_renewal_are_not_granted_over_the_longer_period(
    member,  # noqa: F811
    monkeypatch,
    no_retry,  # noqa: F811
):
    workspace, user = member
    plan = seat_plan()
    seated(workspace, user, plan, days_left=20)
    order = order_only(monkeypatch, user, workspace, plan, "STALE", seats=3)
    buy(monkeypatch, user, workspace, plan, "RENEW", seats=1)

    pay(monkeypatch, order, "STALE")

    assert live_subscription(workspace).seats == 1
    assert blocked_reason(order) == "seat_addon_stale"


def test_the_renewal_proforma_follows_the_new_seat_count(member, monkeypatch, no_retry):  # noqa: F811
    workspace, user = member
    plan = seat_plan()
    existing = seated(workspace, user, plan, days_left=7)
    assert get_or_create_renewal_invoice(existing).seats == 1

    buy(monkeypatch, user, workspace, plan, "ADD", seats=3)

    assert get_or_create_renewal_invoice(live_subscription(workspace)).seats == 3
