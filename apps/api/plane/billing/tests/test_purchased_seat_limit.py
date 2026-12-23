# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A paid workspace can fill the seats it bought, not every seat its plan could sell."""

# Python imports
from uuid import uuid4

# Third party imports
import pytest
from rest_framework.test import APIClient

# Django imports
from django.urls import reverse
from django.utils import timezone

# Module imports
from plane.app.views.workspace import invite as invite_views
from plane.billing.models import Plan, Subscription, SubscriptionStatus
from plane.billing.services.entitlements import SEAT_LIMIT_REACHED_CODE, get_seat_limit
from plane.authentication.utils.workspace_project_join import process_workspace_project_invitations
from plane.db.models import APIToken, User, Workspace, WorkspaceMember, WorkspaceMemberInvite

pytestmark = pytest.mark.django_db


def make_user(email):
    return User.objects.create(email=email, username=uuid4().hex, first_name="Test", last_name="User")


def make_workspace(slug, bought=1, included=1, maximum=5):
    """A workspace with a paid subscription for ``bought`` seats; the owner holds one."""
    owner = make_user(f"{slug}-owner@example.com")
    workspace = Workspace.objects.create(name=slug, owner=owner, slug=slug)
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20, is_active=True)
    plan = Plan.objects.create(
        code=f"{slug}-plan", name=slug, included_seats=included, max_seats=maximum, is_active=True
    )
    Subscription.objects.create(
        user=owner,
        plan=plan,
        workspace=workspace,
        seats=bought,
        status=SubscriptionStatus.ACTIVE,
        starts_at=timezone.now(),
    )
    return workspace


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture(autouse=True)
def no_invitation_email(monkeypatch):
    monkeypatch.setattr(invite_views.workspace_invitation, "delay", lambda *args, **kwargs: None)


def invite(client, workspace, email):
    client.force_authenticate(user=workspace.owner)
    return client.post(
        reverse("workspace-invitations", kwargs={"slug": workspace.slug}),
        {"emails": [{"email": email, "role": 5}], "project_role": None},
        format="json",
    )


def test_a_workspace_that_bought_one_seat_cannot_invite_a_second_member(client):
    workspace = make_workspace("bought-one", bought=1)

    response = invite(client, workspace, "second@example.com")

    assert response.status_code == 403, response.content.decode()
    assert response.json()["code"] == SEAT_LIMIT_REACHED_CODE
    assert not WorkspaceMemberInvite.objects.filter(workspace=workspace).exists()


def test_the_public_api_cannot_invite_past_the_seats(client):
    workspace = make_workspace("public-api", bought=1)
    token = APIToken.objects.create(user=workspace.owner, label="seats")
    client.credentials(HTTP_X_API_KEY=token.token)

    response = client.post(
        f"/api/v1/workspaces/{workspace.slug}/invitations/",
        {"email": "second@example.com", "role": 5},
        format="json",
    )

    assert response.status_code == 403, response.content.decode()
    assert not WorkspaceMemberInvite.objects.filter(workspace=workspace).exists()


def test_seats_the_plan_gives_away_count_even_when_fewer_were_bought(client):
    workspace = make_workspace("included", bought=1, included=3)

    assert invite(client, workspace, "second@example.com").status_code == 200
    assert invite(client, workspace, "third@example.com").status_code == 200
    assert invite(client, workspace, "fourth@example.com").status_code == 403


def test_the_free_plan_keeps_its_own_cap(client):
    workspace = make_workspace("free-cap", bought=1, maximum=3)
    Plan.objects.filter(code="free-cap-plan").update(code="free")

    assert invite(client, workspace, "second@example.com").status_code == 200


def test_a_subscription_of_the_owner_limits_their_other_workspaces_too():
    paid = make_workspace("owner-paid", bought=2)
    Subscription.objects.filter(workspace=paid).update(workspace=None)
    other = Workspace.objects.create(name="other", owner=paid.owner, slug="owner-other")

    assert get_seat_limit(other) == 2


def pending_invite(workspace, email, **kwargs):
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace, email=email, role=15, token=uuid4().hex, created_by=workspace.owner, **kwargs
    )


def accept_all(client, user, *invitations):
    client.force_authenticate(user=user)
    return client.post(
        reverse("user-workspace-invitations"),
        {"invitations": [str(invitation.pk) for invitation in invitations]},
        format="json",
    )


def test_accepting_from_the_invitation_list_is_refused_when_over_the_seats(client):
    workspace = make_workspace("list-over", bought=1)
    invitation = pending_invite(workspace, "guest@example.com")
    guest = make_user("guest@example.com")

    response = accept_all(client, guest, invitation)

    assert response.status_code == 403, response.content.decode()
    assert response.json()["code"] == SEAT_LIMIT_REACHED_CODE
    assert not WorkspaceMember.objects.filter(workspace=workspace, member=guest).exists()
    assert WorkspaceMemberInvite.objects.filter(pk=invitation.pk).exists()


def test_accepting_from_the_invitation_list_works_within_the_seats(client):
    workspace = make_workspace("list-fits", bought=2)
    invitation = pending_invite(workspace, "fits@example.com")
    guest = make_user("fits@example.com")

    assert accept_all(client, guest, invitation).status_code == 204
    assert WorkspaceMember.objects.filter(workspace=workspace, member=guest, is_active=True).exists()


def test_signing_in_does_not_join_a_full_workspace():
    workspace = make_workspace("signin-full", bought=1)
    invitation = pending_invite(workspace, "late@example.com", accepted=True, responded_at=timezone.now())
    guest = make_user("late@example.com")

    process_workspace_project_invitations(guest)

    assert not WorkspaceMember.objects.filter(workspace=workspace, member=guest).exists()
    # the invitation waits for a seat
    assert WorkspaceMemberInvite.objects.filter(pk=invitation.pk).exists()


def test_signing_in_joins_a_workspace_with_a_free_seat():
    workspace = make_workspace("signin-free", bought=2)
    pending_invite(workspace, "soon@example.com", accepted=True, responded_at=timezone.now())
    guest = make_user("soon@example.com")

    process_workspace_project_invitations(guest)

    assert WorkspaceMember.objects.filter(workspace=workspace, member=guest, is_active=True).exists()
