# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import datetime, timezone

import pytest

from plane.db.models import Issue, Project, State, Workspace

FINISHED_AT = datetime(2026, 1, 15, 9, 30, tzinfo=timezone.utc)


@pytest.fixture
def project(create_user):
    """Create a test project"""
    workspace = Workspace.objects.create(name="Test Workspace", slug="test-workspace", owner=create_user)
    return Project.objects.create(name="Test Project", identifier="TP", workspace=workspace, created_by=create_user)


@pytest.fixture
def todo(project):
    """Create a state in the unstarted group"""
    return State.objects.create(name="Todo", project=project, group="unstarted", default=True)


@pytest.fixture
def done(project):
    """Create a state in the completed group"""
    return State.objects.create(name="Done", project=project, group="completed")


@pytest.fixture
def released(project):
    """Create a second state in the completed group"""
    return State.objects.create(name="Released", project=project, group="completed")


@pytest.fixture
def create_issue(project):
    """Create an issue in the given state, stored with the given completed_at"""

    def _create_issue(state, completed_at=None):
        issue = Issue.objects.create(name="Test Issue", project=project, state=state)
        # Queryset update skips Issue.save(), so the date is stored as given
        Issue.objects.filter(pk=issue.pk).update(completed_at=completed_at)
        return Issue.objects.get(pk=issue.pk)

    return _create_issue


def now():
    """Return the current time, to check that a date was set between two calls"""
    return datetime.now(timezone.utc)


def move(issue, state, **save_kwargs):
    """Move the issue to the state and return the stored completed_at"""
    issue.state = state
    issue.save(**save_kwargs)
    return Issue.objects.get(pk=issue.pk).completed_at


@pytest.mark.unit
class TestIssueCompletedAt:
    """Test how Issue.save() keeps completed_at in step with the state"""

    @pytest.mark.django_db
    @pytest.mark.parametrize("save_kwargs", [{}, {"update_fields": ["state"]}])
    def test_move_between_completed_states_keeps_date(self, create_issue, done, released, save_kwargs):
        """Test that a finished issue keeps its date when it moves to another completed state"""
        issue = create_issue(done, completed_at=FINISHED_AT)

        assert move(issue, released, **save_kwargs) == FINISHED_AT

    @pytest.mark.django_db
    def test_move_between_completed_states_fills_empty_date(self, create_issue, done, released):
        """Test that a finished issue without a date gets one when it moves to another completed state"""
        issue = create_issue(done, completed_at=None)

        before = now()
        assert before <= move(issue, released) <= now()

    @pytest.mark.django_db
    @pytest.mark.parametrize("save_kwargs", [{}, {"update_fields": ["state"]}])
    def test_completing_reopening_and_completing_again(self, create_issue, todo, done, save_kwargs):
        """Test that completing sets the date, reopening clears it and completing again sets a new one"""
        issue = create_issue(todo)

        before = now()
        assert before <= move(issue, done, **save_kwargs) <= now()
        assert move(issue, todo, **save_kwargs) is None
        before = now()
        assert before <= move(issue, done, **save_kwargs) <= now()

    @pytest.mark.django_db
    def test_completing_replaces_leftover_date(self, create_issue, todo, done):
        """Test that a date left on an unfinished issue is replaced when the issue is completed"""
        issue = create_issue(todo, completed_at=FINISHED_AT)

        before = now()
        assert before <= move(issue, done) <= now()

    @pytest.mark.django_db
    def test_create_in_completed_state_sets_date(self, project, done):
        """Test that an issue created in a completed state is dated now, even if a date is passed"""
        before = now()
        issue = Issue.objects.create(name="Test Issue", project=project, state=done, completed_at=FINISHED_AT)

        assert before <= Issue.objects.get(pk=issue.pk).completed_at <= now()
