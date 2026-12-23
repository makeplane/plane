# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who may change a workspace's plan, by paying or by going free.

Its admins, and its managers: members who start as project manager, while the plan has that role.
"""

# Python imports
from uuid import uuid4

# Third party imports
import pytest

# Module imports
from plane.billing.models import (
    FeatureFlag,
    Invoice,
    Plan,
    PlanFeatureFlag,
    RoutingStrategy,
    WorkspaceFeatureFlag,
)
from plane.billing.services import payment as payment_service
from plane.billing.services.entitlements import FREE_PLAN_CODE, PROJECT_MANAGER_ROLE_FLAG_CODE
from plane.billing.tests.conftest import make_gateway
from plane.billing.tests.gateways_stub import StubAdapter
from plane.billing.tests.test_payment_service import configuring, install_adapters
from plane.db.models import User, WorkspaceMember

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

ADMIN, MEMBER, GUEST = 20, 15, 5

# role, starts as manager, the plan has the manager role
ALLOWED = [
    pytest.param(ADMIN, False, True, id="admin"),
    pytest.param(ADMIN, False, False, id="admin-without-manager-role"),
    pytest.param(MEMBER, True, True, id="manager"),
]
REFUSED = [
    pytest.param(MEMBER, False, True, id="member"),
    pytest.param(GUEST, False, True, id="guest"),
    pytest.param(GUEST, True, True, id="guest-flagged-as-manager"),
    pytest.param(MEMBER, True, False, id="manager-without-manager-role"),
]


@pytest.fixture
def workspace(workspace_factory):
    return workspace_factory()


@pytest.fixture
def free_plan(db):
    return Plan.objects.create(code=FREE_PLAN_CODE, name="Free", is_active=True)


@pytest.fixture
def paid_plan(db):
    return Plan.objects.create(
        code="pro", name="Pro", monthly_price_toman=1_000_000, included_seats=5, max_seats=10, is_active=True
    )


@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.setattr(payment_service, "schedule_verification_retry", lambda *a, **k: None)
    make_gateway("zarinpal")
    configuring(monkeypatch, RoutingStrategy.PRIORITY, ["zarinpal"])
    install_adapters(monkeypatch, zarinpal=StubAdapter("zarinpal"))


def set_manager_role(workspace, plan, enabled):
    flag, _ = FeatureFlag.objects.update_or_create(
        code=PROJECT_MANAGER_ROLE_FLAG_CODE, defaults={"name": "Project Manager role", "is_active": True}
    )
    if not enabled:
        PlanFeatureFlag.objects.filter(feature_flag=flag).delete()
        return
    PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": True})
    WorkspaceFeatureFlag.objects.update_or_create(
        workspace=workspace, feature_flag=flag, defaults={"is_enabled": True}
    )


def sign_in(client, workspace, role, is_manager=False):
    unique = uuid4().hex
    user = User.objects.create(username=unique, email=f"{unique[:12]}@example.com")
    WorkspaceMember.objects.create(
        workspace=workspace, member=user, role=role, default_project_manager=is_manager, is_active=True
    )
    client.force_login(user)
    return user


def place_order(client, plan, workspace):
    return client.post(
        "/api/billing/orders/",
        {"plan_code": plan.code, "seats": 1, "cycle": "monthly", "workspace_slug": workspace.slug},
        format="json",
    )


def move_to_free(client, workspace):
    return client.post(f"/api/billing/workspaces/{workspace.slug}/billing/free-plan/")


def entitlement(client, workspace):
    return client.get(f"/api/billing/workspaces/{workspace.slug}/billing/entitlement/")


@pytest.mark.parametrize("role, is_manager, manager_role", ALLOWED)
def test_admin_and_manager_can_change_the_plan(
    client, workspace, free_plan, paid_plan, gateway, role, is_manager, manager_role
):
    set_manager_role(workspace, free_plan, manager_role)
    sign_in(client, workspace, role, is_manager)

    assert entitlement(client, workspace).json()["can_change_plan"] is True
    assert move_to_free(client, workspace).status_code == 200
    response = place_order(client, paid_plan, workspace)

    assert response.status_code == 201
    assert Invoice.objects.get().metadata["workspace_slug"] == workspace.slug


@pytest.mark.parametrize("role, is_manager, manager_role", REFUSED)
def test_others_cannot_order_a_plan_for_the_workspace(
    client, workspace, free_plan, paid_plan, gateway, role, is_manager, manager_role
):
    set_manager_role(workspace, free_plan, manager_role)
    sign_in(client, workspace, role, is_manager)

    response = place_order(client, paid_plan, workspace)

    assert response.status_code == 403
    assert "مدیر ورک‌اسپیس" in response.json()["error"]
    assert Invoice.objects.count() == 0


@pytest.mark.parametrize("role, is_manager, manager_role", REFUSED)
def test_others_cannot_move_the_workspace_to_the_free_plan(
    client, workspace, free_plan, role, is_manager, manager_role
):
    set_manager_role(workspace, free_plan, manager_role)
    sign_in(client, workspace, role, is_manager)

    assert move_to_free(client, workspace).status_code == 403


@pytest.mark.parametrize("role, is_manager, manager_role", REFUSED)
def test_the_entitlement_tells_others_they_cannot_change_the_plan(
    client, workspace, free_plan, role, is_manager, manager_role
):
    set_manager_role(workspace, free_plan, manager_role)
    sign_in(client, workspace, role, is_manager)

    assert entitlement(client, workspace).json()["can_change_plan"] is False
