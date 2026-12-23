# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A purchase made without a workspace must not take a plan away from one."""

# Third party imports
import pytest

# Django imports
from django.utils import timezone

# Module imports
from plane.billing.models import (
    BillingCycle,
    PaymentTransaction,
    Plan,
    Subscription,
    SubscriptionStatus,
    TransactionStatus,
)
from plane.billing.services import payment as payment_service
from plane.billing.tests.conftest import make_gateway
from plane.billing.tests.gateways_stub import StubAdapter
from plane.billing.tests.test_payment_service import install_adapters, paid

pytestmark = [pytest.mark.unit, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def plan(db):
    return Plan.objects.create(
        code="pro", name="Pro", monthly_price_toman=1_000_000, included_seats=5, max_seats=10, is_active=True
    )


@pytest.fixture
def workspace(workspace_factory):
    return workspace_factory()


def subscribe(workspace, plan):
    return Subscription.objects.create(
        user=workspace.owner,
        plan=plan,
        workspace=workspace,
        status=SubscriptionStatus.ACTIVE,
        starts_at=timezone.now(),
        ends_at=timezone.now() + timezone.timedelta(days=10),
    )


def pay_for(monkeypatch, user, plan, token, workspace_slug=""):
    invoice = payment_service.issue_invoice(
        user=user, plan=plan, seats=1, cycle=BillingCycle.MONTHLY, workspace_slug=workspace_slug
    )
    transaction = PaymentTransaction.objects.create(
        invoice=invoice,
        user=user,
        gateway_code="zarinpal",
        gateway_token=token,
        amount_toman=invoice.total_toman,
        status=TransactionStatus.REDIRECTED,
    )
    install_adapters(
        monkeypatch, zarinpal=StubAdapter("zarinpal", verify_result=paid(invoice.total_toman), token=token)
    )
    payment_service.process_callback("zarinpal", {"Authority": token, "Status": "OK"}, transaction=transaction)
    transaction.refresh_from_db()
    assert transaction.status == TransactionStatus.PAID
    return transaction


def test_it_leaves_the_workspace_subscription_alone(monkeypatch, workspace, plan):
    make_gateway("zarinpal")
    bound = subscribe(workspace, plan)
    ends_before = bound.ends_at

    purchase = pay_for(monkeypatch, workspace.owner, plan, "T1")

    bound.refresh_from_db()
    assert bound.workspace == workspace
    assert bound.ends_at == ends_before
    own = Subscription.objects.get(source_transaction=purchase)
    assert own.workspace is None


def test_buying_again_renews_the_buyers_own_subscription(monkeypatch, workspace, plan):
    make_gateway("zarinpal")

    pay_for(monkeypatch, workspace.owner, plan, "T1")
    latest = pay_for(monkeypatch, workspace.owner, plan, "T2")

    own = Subscription.objects.get()
    assert own.workspace is None
    assert own.source_transaction == latest


@pytest.mark.parametrize("for_workspace", [True, False])
def test_the_order_status_names_the_workspace_of_the_order(client, monkeypatch, workspace, plan, for_workspace):
    make_gateway("zarinpal")
    slug = workspace.slug if for_workspace else ""
    purchase = pay_for(monkeypatch, workspace.owner, plan, "T1", workspace_slug=slug)
    client.force_login(workspace.owner)

    response = client.get(f"/api/billing/orders/{purchase.id}/")

    assert response.status_code == 200
    assert response.json()["workspace_slug"] == (slug or None)
