# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Buying several months at once, with a discount the instance admin sets."""

# Third party imports
import pytest

# Django imports
from django.utils import timezone

# Module imports
from plane.billing.models import (
    BillingCycle,
    BillingTerm,
    FeatureFlag,
    Invoice,
    PaymentTransaction,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    TransactionStatus,
)
from plane.billing.services import payment as payment_service
from plane.billing.services import terms
from plane.billing.services.payment import BillingError
from plane.billing.services.renewal import get_or_create_renewal_invoice
from plane.billing.services.upgrade import quote_for_workspace
from plane.billing.tests.conftest import force_instance_admin_login
from plane.billing.tests.test_upgrade_wiring import make_plan, member, subscribe  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


def term_plan(code="pro", rank=1, seat_price=1_000_000):
    """1,000,000 a month plus every seat, the shape the examples are worked with."""
    plan = make_plan(code, rank, 1_000_000)
    plan.yearly_price_toman = 0
    plan.per_seat_price_toman = seat_price
    plan.included_seats = 0
    plan.save()
    return plan


def switch_terms(on=True):
    # ``is_active`` False is what "on by default" is stored as
    flag, _ = FeatureFlag.objects.update_or_create(
        code="multi_month_billing", defaults={"name": "terms", "is_active": not on}
    )
    return flag


def test_the_starting_percentages_apply_without_any_saved_row():
    assert terms.term_discounts() == {1: 0, 2: 0, 3: 5, 6: 10, 9: 15, 12: 20}


def test_a_saved_percentage_wins_and_one_month_never_has_one():
    BillingTerm.objects.create(months=6, discount_percent=25)
    BillingTerm.objects.create(months=1, discount_percent=50)

    assert terms.discount_for(6) == 25
    assert terms.discount_for(1) == 0
    assert terms.discount_for(3) == 5


@pytest.mark.parametrize(
    "months,total",
    [(1, 4_000_000), (2, 8_000_000), (3, 11_400_000), (6, 21_600_000), (9, 30_600_000), (12, 38_400_000)],
)
def test_the_discount_is_taken_off_the_whole_term(months, total):
    plan = term_plan()

    assert plan.calculate_subtotal(3, BillingCycle.MONTHLY, months, terms.discount_for(months)) == total


def test_the_discount_is_in_whole_thousands():
    plan = term_plan(seat_price=1_234_000)

    # three months of 2,234,000 is 6,702,000 and 5% of it is 335,100
    assert plan.calculate_subtotal(1, BillingCycle.MONTHLY, 3, 5) == 6_702_000 - 335_000


def test_a_plan_sells_every_term_while_the_flag_is_on():
    switch_terms()
    plan = term_plan()

    assert terms.offered_months(plan) == [1, 2, 3, 6, 9, 12]
    assert {"months": 6, "discount_percent": 10} in terms.terms_for_plan(plan)


def test_a_plan_the_default_does_not_reach_sells_one_month_only():
    # a plan made before the flag holds no grant, so the system default answers
    plan = term_plan()
    switch_terms(on=False)

    assert terms.offered_months(plan) == [1]


def test_a_plans_own_grant_decides_over_the_default():
    flag = switch_terms()
    plan = term_plan()
    PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": False})

    assert terms.offered_months(plan) == [1]


def test_without_the_flag_only_one_month_is_sold():
    assert terms.offered_months(term_plan()) == [1]


# ---------------------------------------------------------------- quote, order, running period

DAY = timezone.timedelta(days=1)


def quote(client, plan, months, seats=3, workspace=None, cycle=None):
    query = f"seats={seats}&months={months}"
    if workspace is not None:
        query += f"&workspace_slug={workspace.slug}"
    if cycle:
        query += f"&cycle={cycle}"
    return client.get(f"/api/billing/plans/{plan.code}/quote/?{query}")


def buy(workspace, user, plan, months, seats=3):
    """Order a term and let its gateway callback succeed."""
    quote_ = quote_for_workspace(workspace=workspace, plan=plan, seats=seats, cycle=BillingCycle.MONTHLY, months=months)
    invoice = payment_service.issue_invoice(
        user=user,
        plan=plan,
        seats=seats,
        cycle=BillingCycle.MONTHLY,
        months=months,
        workspace_slug=workspace.slug,
        quote=quote_,
    )
    transaction = PaymentTransaction.objects.create(
        user=user,
        invoice=invoice,
        gateway_code="zarinpal",
        gateway_token=invoice.number,
        amount_toman=invoice.total_toman,
        status=TransactionStatus.PAID,
    )
    payment_service._activate_subscription(invoice, transaction)
    return invoice


def running(workspace):
    return Subscription.objects.get(workspace=workspace, status=SubscriptionStatus.ACTIVE)


def days_left(subscription):
    return round((subscription.ends_at - timezone.now()) / DAY)


def test_the_quote_shows_what_the_term_costs_and_saves(client, member):  # noqa: F811
    _, user = member
    switch_terms()
    plan = term_plan()
    client.force_login(user)

    body = quote(client, plan, 6).json()

    assert body["months"] == 6
    assert body["discount_percent"] == 10
    assert body["gross_total_toman"] == 24_000_000
    assert body["term_discount_toman"] == 2_400_000
    assert body["total_toman"] == 21_600_000
    assert body["base_price_toman"] == 6_000_000
    assert body["extra_seats_total_toman"] == 18_000_000


@pytest.mark.parametrize("query", ["months=5", "months=x", "months=0", "months=12&cycle=yearly"])
def test_a_term_that_is_not_sold_is_refused(client, member, query):  # noqa: F811
    _, user = member
    switch_terms()
    plan = term_plan()
    client.force_login(user)

    assert client.get(f"/api/billing/plans/{plan.code}/quote/?seats=1&{query}").status_code == 400


def test_a_long_term_is_refused_while_the_plan_does_not_grant_it(client, member):  # noqa: F811
    workspace, user = member
    plan = term_plan()
    client.force_login(user)

    assert quote(client, plan, 3).status_code == 400
    assert quote(client, plan, 1).status_code == 200
    with pytest.raises(BillingError, match="month"):
        payment_service.create_payment_order(
            user=user, plan_code=plan.code, seats=1, cycle="monthly", months=3, workspace_slug=workspace.slug
        )
    assert Invoice.objects.count() == 0


def test_a_paid_term_charges_what_was_quoted_and_lasts_that_long(member):  # noqa: F811
    workspace, user = member
    switch_terms()
    plan = term_plan()

    invoice = buy(workspace, user, plan, months=6)

    assert (invoice.months, invoice.term_discount_percent, invoice.total_toman) == (6, 10, 21_600_000)
    subscription = running(workspace)
    assert (subscription.months, subscription.term_discount_percent) == (6, 10)
    assert days_left(subscription) == 186


def test_twelve_months_are_a_year(member):  # noqa: F811
    workspace, user = member
    switch_terms()

    buy(workspace, user, term_plan(), months=12)

    assert days_left(running(workspace)) == 365


def test_an_added_seat_is_priced_at_the_percentage_the_period_was_bought_with(member):  # noqa: F811
    workspace, user = member
    switch_terms()
    plan = term_plan()
    buy(workspace, user, plan, months=6)
    BillingTerm.objects.create(months=6, discount_percent=50)

    result = quote_for_workspace(workspace=workspace, plan=plan, seats=4, cycle="monthly", months=6)

    assert result.kind == "seat_addon"
    # one seat for six months at 10% off, for the whole period that is still left
    assert result.payable_toman == 5_400_000
    assert (result.months, result.discount_percent) == (6, 10)


def test_a_renewal_repeats_the_term_at_the_percentage_of_the_day(member):  # noqa: F811
    workspace, user = member
    switch_terms()
    plan = term_plan()
    buy(workspace, user, plan, months=3)
    BillingTerm.objects.create(months=3, discount_percent=25)

    invoice = get_or_create_renewal_invoice(running(workspace))

    assert (invoice.months, invoice.term_discount_percent, invoice.total_toman) == (3, 25, 9_000_000)


def test_a_renewal_is_one_month_once_the_plan_stops_granting_terms(member):  # noqa: F811
    workspace, user = member
    flag = switch_terms()
    plan = term_plan()
    buy(workspace, user, plan, months=3)
    PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": False})

    invoice = get_or_create_renewal_invoice(running(workspace))

    assert (invoice.months, invoice.total_toman) == (1, 4_000_000)


def test_a_subscription_bought_yearly_renews_at_its_yearly_price(member):  # noqa: F811
    workspace, user = member
    plan = make_plan("old", 1, 1_000_000)
    subscription = subscribe(workspace, user, plan, days_left=7, charge=10_000_000)
    subscription.cycle = BillingCycle.YEARLY
    subscription.save()

    invoice = get_or_create_renewal_invoice(subscription)

    assert (invoice.cycle, invoice.months, invoice.total_toman) == ("yearly", 1, 10_000_000)


# ---------------------------------------------------------------- admin and catalogue

ADMIN_URL = "/api/billing/admin/terms/"


def save_terms(client, values):
    body = {"terms": [{"months": months, "discount_percent": percent} for months, percent in values]}
    return client.patch(ADMIN_URL, body, content_type="application/json")


def percentages(payload):
    return {term["months"]: term["discount_percent"] for term in payload["terms"]}


def test_only_an_instance_admin_reads_or_sets_the_percentages(client, member):  # noqa: F811
    _, user = member
    client.force_login(user)

    assert client.get(ADMIN_URL).status_code in (401, 403)
    assert save_terms(client, [(6, 50)]).status_code in (401, 403)
    assert terms.discount_for(6) == 10


def test_the_admin_sets_percentages_and_the_catalogue_follows(client, member, instance_admin):  # noqa: F811
    _, user = member
    switch_terms()
    term_plan()
    force_instance_admin_login(client, instance_admin)

    assert percentages(client.get(ADMIN_URL).json()) == {1: 0, 2: 0, 3: 5, 6: 10, 9: 15, 12: 20}
    saved = save_terms(client, [(2, 3), (6, 12)])

    assert saved.status_code == 200, saved.content
    assert percentages(saved.json()) == {1: 0, 2: 3, 3: 5, 6: 12, 9: 15, 12: 20}
    client.logout()
    client.force_login(user)
    listed = client.get("/api/billing/plans/").json()["results"][0]
    assert {"months": 6, "discount_percent": 12} in listed["terms"]


@pytest.mark.parametrize(
    "values",
    [[(6, 91)], [(6, -1)], [(1, 5)], [(5, 5)], [(6, "x")], [(3, 7), (6, 91)], []],
)
def test_a_percentage_the_terms_cannot_hold_is_refused_whole(client, instance_admin, values):
    force_instance_admin_login(client, instance_admin)

    assert save_terms(client, values).status_code == 400
    assert terms.term_discounts() == terms.DEFAULT_DISCOUNTS


def test_checkout_is_told_the_term_the_workspace_holds(client, member):  # noqa: F811
    workspace, user = member
    switch_terms()
    buy(workspace, user, term_plan(), months=6)
    client.force_login(user)

    response = client.get(f"/api/billing/workspaces/{workspace.slug}/billing/entitlement/")

    assert response.status_code == 200, response.content
    assert response.json()["subscription_months"] == 6


def test_monthly_recurring_revenue_counts_the_discounted_month(client, member, instance_admin):  # noqa: F811
    workspace, user = member
    switch_terms()
    buy(workspace, user, term_plan(), months=6)
    force_instance_admin_login(client, instance_admin)

    body = client.get("/api/billing/admin/analytics/").json()

    assert body["summary"]["mrr_toman"] == 3_600_000
