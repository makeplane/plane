"""During the trial every active feature is on and has no numeric bound."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.billing.models import FeatureFlag, LIMIT_TYPE_NUMBER
from plane.billing.services.entitlements import feature_limit, has_feature
from plane.db.models import Workspace, WorkspaceMember, User


def _user(label):
    return User.objects.create(email=f"{label}-{uuid4().hex[:6]}@example.com", username=uuid4().hex)


def _workspace(label):
    owner = _user(label)
    workspace = Workspace.objects.create(name=label, owner=owner, slug=f"{label}-{uuid4().hex[:6]}")
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20, is_active=True)
    return workspace


def _end_trial(workspace):
    Workspace.objects.filter(pk=workspace.pk).update(trial_started_at=timezone.now() - timedelta(days=20))
    workspace.refresh_from_db()
    return workspace


@pytest.fixture
def gate_on(settings):
    settings.WORKSPACE_ACCESS_GATE_ENABLED = True


@pytest.fixture
def boolean_flag(db):
    return FeatureFlag.objects.create(code=f"trial-bool-{uuid4().hex[:6]}", name="Bool", is_active=True)


@pytest.fixture
def number_flag(db):
    return FeatureFlag.objects.create(
        code=f"trial-num-{uuid4().hex[:6]}",
        name="Number",
        is_active=True,
        limit_type=LIMIT_TYPE_NUMBER,
        unit_label="item",
    )


@pytest.mark.unit
@pytest.mark.django_db
class TestTrialFeatures:
    def test_trial_grants_a_flag_no_plan_grants(self, gate_on, boolean_flag):
        workspace = _workspace("trial-bool")

        assert has_feature(workspace, boolean_flag.code) is True

    def test_trial_number_flag_has_no_limit(self, gate_on, number_flag):
        workspace = _workspace("trial-num")

        assert feature_limit(workspace, number_flag.code) is None

    def test_inactive_flag_stays_off_during_trial(self, gate_on, boolean_flag):
        boolean_flag.is_active = False
        boolean_flag.save(update_fields=["is_active"])
        workspace = _workspace("trial-inactive")

        assert has_feature(workspace, boolean_flag.code) is False

    def test_after_trial_a_never_paid_workspace_gets_no_feature(self, gate_on, boolean_flag):
        workspace = _end_trial(_workspace("after-trial"))

        assert has_feature(workspace, boolean_flag.code) is False


from plane.billing.services.entitlements import feature_limit_rejection, get_feature_flag_rows  # noqa: E402


@pytest.mark.unit
@pytest.mark.django_db
class TestTrialLimitsAndRows:
    def test_trial_number_flag_is_not_refused_as_an_unset_limit(self, gate_on, number_flag):
        # Review finding: feature_limit is None in trial, which must mean "no bound", not "unset".
        workspace = _workspace("trial-reject")

        assert feature_limit_rejection(workspace, number_flag.code, used=0) is None

    def test_trial_feature_rows_show_every_active_flag_on(self, gate_on, boolean_flag):
        workspace = _workspace("trial-rows")

        row = next(r for r in get_feature_flag_rows(workspace) if r["code"] == boolean_flag.code)

        assert row["has_access"] is True
        assert row["is_enabled"] is True
