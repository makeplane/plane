"""Access state of a workspace: trial, paid, free, or locked."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.billing.models import Plan, Subscription, SubscriptionStatus
from plane.billing.services.entitlements import (
    FREE_PLAN_CODE,
    WORKSPACE_STATE_FREE,
    WORKSPACE_STATE_LOCKED,
    WORKSPACE_STATE_PAID,
    WORKSPACE_STATE_TRIAL,
    has_ever_paid,
    workspace_access_state,
)
from plane.db.models import User, Workspace, WorkspaceMember


def _user(label):
    return User.objects.create(email=f"{label}-{uuid4().hex[:6]}@example.com", username=uuid4().hex)


def _plan(code, **kwargs):
    defaults = {"name": code.title(), "max_seats": 10, "is_active": True}
    defaults.update(kwargs)
    return Plan.objects.create(code=code, **defaults)


def _workspace(label, owner):
    workspace = Workspace.objects.create(name=label, owner=owner, slug=f"{label}-{uuid4().hex[:6]}")
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20, is_active=True)
    return workspace


def _end_trial(workspace):
    Workspace.objects.filter(pk=workspace.pk).update(trial_started_at=timezone.now() - timedelta(days=20))
    workspace.refresh_from_db()
    return workspace


def _subscribe(user, plan, workspace=None, ends_at=None):
    return Subscription.objects.create(
        user=user,
        plan=plan,
        workspace=workspace,
        status=SubscriptionStatus.ACTIVE,
        starts_at=timezone.now() - timedelta(days=1),
        ends_at=ends_at if ends_at is not None else timezone.now() + timedelta(days=20),
        auto_renew=False,
    )


@pytest.fixture
def free_plan(db):
    return _plan(FREE_PLAN_CODE, name="Free")


@pytest.fixture
def paid_plan(db):
    return _plan("pro-state")


@pytest.mark.unit
@pytest.mark.django_db
class TestWorkspaceAccessState:
    @pytest.fixture(autouse=True)
    def gate_on(self, settings):
        # pytest classes cannot take override_settings; the settings fixture restores the value.
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True

    def test_new_workspace_is_in_trial(self, free_plan):
        owner = _user("new")
        workspace = _workspace("new", owner)

        assert workspace_access_state(workspace) == WORKSPACE_STATE_TRIAL

    def test_trial_over_with_active_paid_subscription_is_paid(self, free_plan, paid_plan):
        owner = _user("paid")
        workspace = _end_trial(_workspace("paid", owner))
        _subscribe(owner, paid_plan, workspace=workspace)

        assert workspace_access_state(workspace) == WORKSPACE_STATE_PAID

    def test_paid_subscription_ending_now_is_no_longer_paid(self, free_plan, paid_plan):
        # Review Focus 2: a subscription that has just run out no longer counts as paid.
        owner = _user("ended")
        workspace = _end_trial(_workspace("ended", owner))
        _subscribe(owner, paid_plan, workspace=workspace, ends_at=timezone.now() - timedelta(seconds=1))

        assert workspace_access_state(workspace) == WORKSPACE_STATE_FREE

    def test_owner_paid_subscription_on_another_workspace_counts_as_paid(self, free_plan, paid_plan):
        owner = _user("owner-paid")
        other = _workspace("other", owner)
        workspace = _end_trial(_workspace("owner-paid", owner))
        _subscribe(owner, paid_plan, workspace=other)

        assert workspace_access_state(workspace) == WORKSPACE_STATE_PAID

    def test_trial_over_never_paid_is_locked(self, free_plan):
        owner = _user("never")
        workspace = _end_trial(_workspace("never", owner))

        assert workspace_access_state(workspace) == WORKSPACE_STATE_LOCKED

    def test_has_ever_paid_is_false_for_a_workspace_that_never_paid(self, free_plan):
        owner = _user("never-paid")
        workspace = _workspace("never-paid", owner)

        assert has_ever_paid(workspace) is False

    def test_gate_off_reports_paid_even_when_locked(self, free_plan, settings):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = False
        owner = _user("gate-off")
        workspace = _end_trial(_workspace("gate-off", owner))

        assert workspace_access_state(workspace) == WORKSPACE_STATE_PAID


@pytest.mark.unit
@pytest.mark.django_db
class TestInstanceWithoutPlans:
    def test_trial_over_with_no_plans_at_all_is_not_locked(self, settings):
        # Review finding 10: with no active plan there is nothing to buy, so nothing is locked.
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True
        owner = _user("no-plans")
        workspace = _end_trial(_workspace("no-plans", owner))

        assert workspace_access_state(workspace) == WORKSPACE_STATE_PAID


@pytest.mark.unit
@pytest.mark.django_db
class TestAdminSubscriptionCountsAsEverPaid:
    def test_ended_admin_subscription_moves_workspace_to_free_not_locked(self, free_plan, paid_plan, settings):
        # Review finding 6: a subscription that made a workspace paid via an admin must end in "free".
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True
        owner = _user("owner-admin-case")
        workspace = _end_trial(_workspace("owner-admin-case", owner))
        admin = _user("admin-paid")
        WorkspaceMember.objects.create(workspace=workspace, member=admin, role=20, is_active=True)
        _subscribe(admin, paid_plan, ends_at=timezone.now() - timedelta(days=1))

        assert has_ever_paid(workspace) is True
        assert workspace_access_state(workspace) == WORKSPACE_STATE_FREE
