# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A plan costs its base price plus every seat, unless an admin gives some seats away."""

# Python imports
from importlib import import_module

# Third party imports
import pytest

# Django imports
from django.apps import apps
from django.utils import timezone

# Module imports
from plane.billing.models import (
    BillingCycle,
    Invoice,
    InvoiceStatus,
    Plan,
    Subscription,
    SubscriptionStatus,
)

pytestmark = pytest.mark.django_db


def test_every_seat_is_charged_on_top_of_the_base_price():
    plan = Plan.objects.create(code="p", name="p", monthly_price_toman=500_000, per_seat_price_toman=100_000)

    assert plan.included_seats == 0
    assert plan.calculate_subtotal(1, BillingCycle.MONTHLY) == 600_000
    assert plan.calculate_subtotal(4, BillingCycle.MONTHLY) == 900_000


def test_moving_to_per_seat_prices_keeps_the_seats_people_already_bought(django_user_model):
    migration = import_module("plane.billing.migrations.0049_every_seat_is_charged")
    user = django_user_model.objects.create_user(email="old@example.com", username="old", password="password1234")
    plan = Plan.objects.create(code="team", name="team", included_seats=3, monthly_price_toman=900_000)
    few = Subscription.objects.create(user=user, plan=plan, seats=1, status=SubscriptionStatus.ACTIVE)
    many = Subscription.objects.create(user=user, plan=plan, seats=7, status=SubscriptionStatus.ACTIVE)
    open_order = Invoice.objects.create(
        number="INV-OPEN",
        user=user,
        plan=plan,
        seats=1,
        subtotal_toman=900_000,
        total_toman=900_000,
        status=InvoiceStatus.ISSUED,
        issued_at=timezone.now(),
    )

    migration.move_included_seats_to_subscriptions(apps, None)

    for row in (few, many, open_order, plan):
        row.refresh_from_db()
    assert (few.seats, many.seats, open_order.seats) == (3, 7, 3)
    assert plan.included_seats == 0
    assert plan.monthly_price_toman == 900_000
