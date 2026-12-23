# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A plan with no yearly price is sold monthly only.

A zero yearly price used to be charged as it stood, so a paid monthly plan was
free by the year.
"""

# Third party imports
import pytest

# Module imports
from plane.billing.models import BillingCycle, Invoice
from plane.billing.services import payment as payment_service
from plane.billing.services.payment import BillingError
from plane.billing.services.renewal import get_or_create_renewal_invoice
from plane.billing.tests.test_upgrade_wiring import make_plan, member, subscribe  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


def monthly_only_plan():
    plan = make_plan("monthly-only", 1, 1_000_000)
    plan.yearly_price_toman = 0
    plan.per_seat_price_toman = 1_000_000
    plan.save()
    return plan


def test_the_quote_refuses_a_cycle_the_plan_does_not_sell(client, member):  # noqa: F811
    _, user = member
    plan = monthly_only_plan()
    client.force_login(user)

    response = client.get(f"/api/billing/plans/{plan.code}/quote/?cycle=yearly&seats=1")

    assert response.status_code == 400


def test_an_order_for_a_missing_yearly_price_is_refused(member):  # noqa: F811
    workspace, user = member
    plan = monthly_only_plan()

    with pytest.raises(BillingError, match="yearly"):
        payment_service.create_payment_order(
            user=user, plan_code=plan.code, seats=1, cycle=BillingCycle.YEARLY, workspace_slug=workspace.slug
        )
    assert Invoice.objects.count() == 0


def test_no_renewal_invoice_is_raised_for_a_yearly_price_that_was_withdrawn(member):  # noqa: F811
    workspace, user = member
    plan = monthly_only_plan()
    subscription = subscribe(workspace, user, plan, days_left=7, charge=1_000_000)
    subscription.cycle = BillingCycle.YEARLY
    subscription.save()

    assert get_or_create_renewal_invoice(subscription) is None
    assert Invoice.objects.count() == 0
