"""Which billing views stay open to a locked workspace, and proof a locked admin can still pay."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.billing.api import urls as billing_urls
from plane.billing.models import Plan
from plane.db.models import Workspace, WorkspaceMember

# Workspace-scoped billing views that stay reachable for a locked workspace.
EXEMPT_CLASSES = {
    "WorkspaceEntitlementEndpoint",
    "WorkspaceFreePlanEndpoint",
    "WorkspaceLedgerView",
    "WorkspaceWalletView",
    "AdminWorkspaceBillingEndpoint",
    "AdminWorkspaceWalletView",
    "AdminWorkspaceLedgerView",
    "AdminWorkspaceGrantView",
    "AdminWorkspaceRevokeView",
}

# Workspace-scoped billing views that a locked workspace must not reach.
REFUSED_CLASSES = {
    "WorkspaceFeatureFlagListEndpoint",
    "WorkspaceFeatureFlagEnableEndpoint",
    "WorkspaceFeatureFlagDisableEndpoint",
}


def _workspace_scoped_views():
    """(route, view class) for every billing URL that carries a workspace slug."""
    found = []
    for pattern in billing_urls.urlpatterns:
        route = str(pattern.pattern)
        if "<slug:slug>" in route or "<str:slug>" in route:
            found.append((route, pattern.callback.cls))
    return found


@pytest.mark.unit
def test_every_workspace_scoped_billing_view_has_a_decision():
    # A new workspace-scoped billing endpoint must be added to one of the two sets above.
    decided = EXEMPT_CLASSES | REFUSED_CLASSES
    undecided = sorted(
        f"{route} -> {cls.__name__}" for route, cls in _workspace_scoped_views() if cls.__name__ not in decided
    )
    assert undecided == []


@pytest.mark.unit
@pytest.mark.parametrize("route,cls", _workspace_scoped_views(), ids=lambda v: getattr(v, "__name__", v))
def test_billing_view_exemption_matches_the_decision(route, cls):
    if cls.__name__ in EXEMPT_CLASSES:
        assert cls.workspace_access_exempt is True, route
    elif cls.__name__ in REFUSED_CLASSES:
        assert cls.workspace_access_exempt is False, route


@pytest.fixture
def locked_admin_workspace(db, workspace_factory, settings):
    settings.WORKSPACE_ACCESS_GATE_ENABLED = True
    Plan.objects.get_or_create(code="free", defaults={"name": "Free", "max_seats": 10, "is_active": True})
    workspace = workspace_factory()
    WorkspaceMember.objects.create(workspace=workspace, member=workspace.owner, role=20, is_active=True)
    Workspace.objects.filter(pk=workspace.pk).update(trial_started_at=timezone.now() - timedelta(days=20))
    workspace.refresh_from_db()
    return workspace


@pytest.mark.contract
@pytest.mark.django_db
def test_locked_admin_can_read_the_entitlement_to_see_the_paywall(client, locked_admin_workspace):
    client.force_login(locked_admin_workspace.owner)

    response = client.get(f"/api/billing/workspaces/{locked_admin_workspace.slug}/billing/entitlement/")

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.contract
@pytest.mark.django_db
def test_locked_workspace_cannot_toggle_feature_flags(client, locked_admin_workspace):
    client.force_login(locked_admin_workspace.owner)

    response = client.get(f"/api/billing/workspaces/{locked_admin_workspace.slug}/feature-flags/")

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["error_code"] == "workspace_locked"
