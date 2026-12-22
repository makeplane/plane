# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The nightly purge removes only the work items that are due, never the sub-work items kept under them."""

from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from freezegun import freeze_time

from plane.bgtasks.deletion_task import hard_delete
from plane.db.models import DraftIssue, Issue, Project, State, Workspace
from plane.tests.factories import ProjectFactory

pytestmark = [pytest.mark.unit, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def project():
    return ProjectFactory()


def make_issue(project, **fields):
    return Issue.objects.create(project=project, workspace=project.workspace, name="Work item", **fields)


def delete_days_ago(instance, days):
    """Soft-delete one row the way a queryset delete does, leaving everything under it alone."""
    type(instance).all_objects.filter(pk=instance.pk).update(deleted_at=timezone.now() - timedelta(days=days))


def is_purged(instance):
    return not type(instance).all_objects.filter(pk=instance.pk).exists()


EXPIRED = settings.HARD_DELETE_AFTER_DAYS + 1


@pytest.mark.parametrize("fields", [{}, {"archived_at": "2026-01-01"}, {"is_draft": True}])
def test_active_sub_item_outlives_its_purged_parent(project, fields):
    parent = make_issue(project)
    child = make_issue(project, parent=parent, **fields)
    delete_days_ago(parent, EXPIRED)

    hard_delete()

    assert is_purged(parent)
    child.refresh_from_db()
    assert child.parent_id is None
    assert child.deleted_at is None


def test_active_sub_item_outlives_a_purge_further_up_the_tree(project):
    parent = make_issue(project)
    child = make_issue(project, parent=parent)
    grandchild = make_issue(project, parent=child)
    delete_days_ago(parent, EXPIRED)
    delete_days_ago(child, 1)

    hard_delete()

    assert is_purged(parent)
    assert not is_purged(child)
    grandchild.refresh_from_db()
    assert grandchild.parent_id == child.pk


@pytest.mark.parametrize("purged_with", [Project, Workspace, State])
def test_active_sub_item_outlives_a_parent_purged_with_its_container(project, purged_with):
    state = State.objects.create(project=project, workspace=project.workspace, name="Old state")
    parent = make_issue(project, state=state)
    child = make_issue(ProjectFactory(), parent=parent)
    delete_days_ago(parent, 1)
    delete_days_ago({Project: project, Workspace: project.workspace, State: state}[purged_with], EXPIRED)

    hard_delete()

    assert is_purged(parent)
    child.refresh_from_db()
    assert child.parent_id is None


def test_draft_outlives_its_purged_parent(project):
    parent = make_issue(project)
    draft = DraftIssue.objects.create(workspace=project.workspace, project=project, parent=parent, name="Draft")
    delete_days_ago(parent, EXPIRED)

    hard_delete()

    assert is_purged(parent)
    draft.refresh_from_db()
    assert draft.parent_id is None


def test_expired_sub_item_is_purged_with_its_parent(project):
    parent = make_issue(project)
    child = make_issue(project, parent=parent)
    delete_days_ago(parent, EXPIRED)
    delete_days_ago(child, EXPIRED)

    hard_delete()

    assert is_purged(parent)
    assert is_purged(child)


def test_sub_item_stays_attached_until_its_parent_is_due(project):
    parent = make_issue(project)
    child = make_issue(project, parent=parent)
    delete_days_ago(parent, 1)

    hard_delete()

    assert not is_purged(parent)
    child.refresh_from_db()
    assert child.parent_id == parent.pk


def test_parent_that_becomes_due_during_the_run_waits_for_the_next_one(project):
    parent = make_issue(project)
    child = make_issue(project, parent=parent)

    # Every reading moves the clock on by a minute, so the parent becomes due a few readings into the run
    with freeze_time("2026-01-15 12:00:00", auto_tick_seconds=60):
        due = timezone.now() - timedelta(days=settings.HARD_DELETE_AFTER_DAYS)
        Issue.all_objects.filter(pk=parent.pk).update(deleted_at=due + timedelta(minutes=5))
        hard_delete()

    assert not is_purged(parent)
    child.refresh_from_db()
    assert child.parent_id == parent.pk
