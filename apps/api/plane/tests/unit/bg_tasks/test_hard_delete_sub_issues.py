# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The nightly purge removes only the work items that are due, never the sub-work items kept under them."""

import time
from datetime import timedelta
from queue import Queue
from threading import Thread

import pytest
from django.conf import settings
from django.db import IntegrityError, connection
from django.utils import timezone
from freezegun import freeze_time

from plane.bgtasks import deletion_task
from plane.bgtasks.deletion_task import hard_delete
from plane.db.models import DraftIssue, Issue, Project, ProjectMember, State, Workspace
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


def purge_during(*writes):
    """Run the purge and, each time it has just detached sub-items, every write on a connection of its own.

    The purge goes on once a write is committed or waits for a lock. Returns what the writes raised.
    """
    threads, errors = [], []

    def run(write, pid):
        try:
            connection.ensure_connection()
            pid.put(connection.connection.info.backend_pid)
            write()
        except Exception as e:
            errors.append(e)
        finally:
            connection.close()

    def is_blocked(pid):
        with connection.cursor() as cursor:
            cursor.execute("SELECT cardinality(pg_blocking_pids(%s)) > 0", [pid])
            return cursor.fetchone()[0]

    def write_after_detach(execute, sql, params, many, context):
        result = execute(sql, params, many, context)
        if sql.startswith('UPDATE "issues"') and '"parent_id" = NULL' in sql:
            for write in writes:
                pid = Queue()
                thread = Thread(target=run, args=(write, pid), daemon=True)
                threads.append(thread)
                thread.start()
                backend, deadline = pid.get(timeout=10), time.monotonic() + 10
                while thread.is_alive() and not is_blocked(backend):
                    assert time.monotonic() < deadline, "the write neither finished nor waits for a lock"
                    time.sleep(0.01)
        return result

    with connection.execute_wrapper(write_after_detach):
        hard_delete()
    for thread in threads:
        thread.join(timeout=10)
        assert not thread.is_alive()
    assert threads, "the purge detached nothing"
    return errors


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


@pytest.mark.parametrize("purged_with", [Project, Workspace])
def test_active_sub_item_outlives_a_parent_in_a_state_of_a_purged_container(project, purged_with):
    """A work item goes with its state, also when that state belongs to another project."""
    state = State.objects.create(project=project, workspace=project.workspace, name="Old state")
    other_project = ProjectFactory()
    parent = make_issue(other_project)
    Issue.objects.filter(pk=parent.pk).update(state=state)
    child = make_issue(other_project, parent=parent)
    delete_days_ago({Project: project, Workspace: project.workspace}[purged_with], EXPIRED)

    hard_delete()

    assert is_purged(parent)
    child.refresh_from_db()
    assert child.parent_id is None


@pytest.mark.parametrize("purged_with", [Issue, Project, Workspace, State])
def test_a_save_during_the_purge_does_not_lose_the_sub_item(project, purged_with):
    """A save that puts the parent back after the detach waits for the purge and is then refused."""
    state = State.objects.create(project=project, workspace=project.workspace, name="Old state")
    parent = make_issue(project, state=state)
    other_project = ProjectFactory()
    child = make_issue(other_project, parent=parent)
    draft = DraftIssue.objects.create(
        workspace=other_project.workspace, project=other_project, parent=parent, name="Draft"
    )
    delete_days_ago(parent, 1)
    delete_days_ago({Issue: parent, Project: project, Workspace: project.workspace, State: state}[purged_with], EXPIRED)

    # Loaded while still attached, saved after the detach
    loaded_child = Issue.objects.get(pk=child.pk)
    loaded_draft = DraftIssue.objects.get(pk=draft.pk)
    added = []
    errors = purge_during(
        loaded_child.save, loaded_draft.save, lambda: added.append(make_issue(other_project, parent=parent))
    )

    assert is_purged(parent)
    assert not any(is_purged(issue) for issue in added)
    for kept in (child, draft):
        assert not is_purged(kept)
        kept.refresh_from_db()
        assert kept.parent_id is None
        assert kept.deleted_at is None
    assert {type(e) for e in errors} == {IntegrityError}


def test_a_save_during_the_purge_does_not_return_a_work_item_to_the_purged_state(project):
    old_state = State.objects.create(project=project, workspace=project.workspace, name="Old state")
    new_state = State.objects.create(project=project, workspace=project.workspace, name="New state")
    issue = make_issue(project, state=old_state)
    loaded_issue = Issue.objects.get(pk=issue.pk)
    Issue.objects.filter(pk=issue.pk).update(state=new_state)
    delete_days_ago(old_state, EXPIRED)

    errors = purge_during(loaded_issue.save)

    assert is_purged(old_state)
    assert Issue.objects.get(pk=issue.pk).state_id == new_state.pk
    assert [type(e) for e in errors] == [IntegrityError]


def test_active_sub_item_outlives_expired_parents_purged_in_separate_batches(project, monkeypatch):
    monkeypatch.setattr(deletion_task, "PURGE_BATCH_SIZE", 1)
    expired_child = make_issue(project)
    # The newest row is purged first, so the parent goes before the expired child under it
    parent = make_issue(project)
    Issue.objects.filter(pk=expired_child.pk).update(parent=parent)
    grandchild = make_issue(project, parent=expired_child)
    for expired in (parent, expired_child):
        delete_days_ago(expired, EXPIRED)

    hard_delete()

    assert is_purged(parent)
    assert is_purged(expired_child)
    grandchild.refresh_from_db()
    assert grandchild.parent_id is None


def test_incremental_sync_returns_the_detached_sub_item(project, create_user, session_client):
    ProjectMember.objects.create(project=project, workspace=project.workspace, member=create_user, role=20)
    parent = make_issue(project)
    child = make_issue(project, parent=parent)
    make_issue(project)
    delete_days_ago(parent, EXPIRED)
    synced_at = timezone.now().isoformat()

    hard_delete()

    response = session_client.get(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/v2/issues/", {"updated_at__gt": synced_at}
    )
    assert response.status_code == 200, response.data
    assert [(row["id"], row["parent_id"]) for row in response.data["results"]] == [(child.pk, None)]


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


def test_work_item_restored_during_the_run_is_kept_with_its_sub_item(project):
    parent = make_issue(project)
    child = make_issue(project, parent=parent)
    delete_days_ago(parent, EXPIRED)

    def restore_before_lock(execute, sql, params, many, context):
        # The purge has listed what is due by now, and is about to lock some of it
        if "FOR UPDATE" in sql:
            Issue.all_objects.filter(pk=parent.pk).update(deleted_at=None)
        return execute(sql, params, many, context)

    with connection.execute_wrapper(restore_before_lock):
        hard_delete()

    assert not is_purged(parent)
    child.refresh_from_db()
    assert child.parent_id == parent.pk
