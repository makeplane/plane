"""Trial window helpers for the workspace access gate."""

from datetime import datetime, timedelta, timezone as dt_timezone
from types import SimpleNamespace

from plane.billing.services.access import TRIAL_DAYS, is_in_trial, trial_ends_at

NOW = datetime(2026, 12, 22, 12, 0, 0, tzinfo=dt_timezone.utc)


def _workspace(trial_started_at):
    # Task 1 runs before Workspace.trial_started_at exists (Task 2), so the helpers
    # only read the attribute and a stand-in object is enough here.
    return SimpleNamespace(trial_started_at=trial_started_at)


def test_trial_length_is_fourteen_days():
    assert TRIAL_DAYS == 14


def test_trial_ends_fourteen_days_after_start():
    start = NOW - timedelta(days=3)
    assert trial_ends_at(_workspace(start)) == start + timedelta(days=14)


def test_trial_is_active_until_exactly_fourteen_days():
    workspace = _workspace(NOW - timedelta(days=14) + timedelta(seconds=1))
    assert is_in_trial(workspace, now=NOW) is True


def test_trial_is_over_at_exactly_fourteen_days():
    workspace = _workspace(NOW - timedelta(days=14))
    assert is_in_trial(workspace, now=NOW) is False


def test_is_in_trial_defaults_to_the_current_time():
    workspace = _workspace(NOW - timedelta(days=1))
    assert is_in_trial(workspace) is True


import pytest  # noqa: E402
from django.utils import timezone  # noqa: E402


@pytest.fixture
def workspace(workspace_factory):
    return workspace_factory()


def test_new_workspace_starts_its_trial_now(workspace):
    assert abs((workspace.trial_started_at - timezone.now()).total_seconds()) < 60
