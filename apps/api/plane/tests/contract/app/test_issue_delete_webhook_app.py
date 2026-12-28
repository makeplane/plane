# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""In-app work item delete, bulk delete, and intake delete queue deleted webhooks."""

import time
import threading
from collections import Counter
from unittest import mock

import pytest
from django.db import connection, connections, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    Intake,
    IntakeIssue,
    Issue,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
)

pytestmark = pytest.mark.contract


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Webhook Project",
        identifier="WHA",
        workspace=workspace,
        created_by=create_user,
        intake_view=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def state(db, workspace, project):
    return State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)


def _issue(workspace, project, state, create_user, name):
    issue = Issue(name=name, workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    return issue


def _deleted_event_ids(webhook_activity):
    return [
        str(call.kwargs["event_id"])
        for call in webhook_activity.delay.call_args_list
        if call.kwargs.get("verb") == "deleted" and call.kwargs.get("event") == "issue"
    ]


@pytest.mark.django_db
def test_app_delete_queues_issue_deleted_webhook(session_client, workspace, project, state, create_user):
    issue = _issue(workspace, project, state, create_user, "App issue")

    with (
        mock.patch("plane.app.views.issue.base.issue_activity"),
        mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity,
    ):
        response = session_client.delete(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/")

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    assert _deleted_event_ids(webhook_activity) == [str(issue.id)]


@pytest.mark.django_db
def test_bulk_delete_queues_issue_deleted_webhook_per_issue(session_client, workspace, project, state, create_user):
    first = _issue(workspace, project, state, create_user, "First")
    second = _issue(workspace, project, state, create_user, "Second")

    with mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity:
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {"issue_ids": [str(first.id), str(second.id)]},
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert Counter(_deleted_event_ids(webhook_activity)) == Counter([str(first.id), str(second.id)])


def _attach_cycle_and_module(workspace, project, create_user, issue):
    cycle = Cycle.objects.create(name=f"Cycle {issue.name}", project=project, workspace=workspace, owned_by=create_user)
    module = Module.objects.create(name=f"Module {issue.name}", project=project, workspace=workspace)
    CycleIssue.objects.create(issue=issue, cycle=cycle, project=project, workspace=workspace)
    ModuleIssue.objects.create(issue=issue, module=module, project=project, workspace=workspace)


@pytest.mark.django_db
def test_bulk_delete_skips_webhook_for_issue_this_request_did_not_delete(
    session_client, workspace, project, state, create_user
):
    live = _issue(workspace, project, state, create_user, "Live")
    archived = _issue(workspace, project, state, create_user, "Archived")
    already_deleted = _issue(workspace, project, state, create_user, "Deleted")
    moved_to_triage = _issue(workspace, project, state, create_user, "Triage")
    triage_state = State.objects.create(name="Triage", project=project, workspace=workspace, group="triage")
    _attach_cycle_and_module(workspace, project, create_user, live)
    _attach_cycle_and_module(workspace, project, create_user, archived)
    real_now = timezone.now

    def mutate_then_now():
        # Candidate IDs are captured before the bulk update writes deleted_at.
        Issue.objects.filter(pk=archived.id).update(archived_at=real_now().date())
        Issue.all_objects.filter(pk=already_deleted.id).update(deleted_at=real_now())
        Issue.objects.filter(pk=moved_to_triage.id).update(state=triage_state)
        return real_now()

    with (
        mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity,
        mock.patch("plane.app.views.issue.base.timezone.now", side_effect=mutate_then_now),
    ):
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {
                "issue_ids": [
                    str(live.id),
                    str(archived.id),
                    str(already_deleted.id),
                    str(moved_to_triage.id),
                ]
            },
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["message"] == "1 issues were deleted"
    assert _deleted_event_ids(webhook_activity) == [str(live.id)]
    assert Issue.all_objects.filter(pk=archived.id, deleted_at__isnull=True).exists()
    assert Issue.all_objects.filter(pk=moved_to_triage.id, deleted_at__isnull=True).exists()
    assert Issue.all_objects.filter(pk=already_deleted.id, deleted_at__isnull=False).exists()
    assert not CycleIssue.objects.filter(issue_id=live.id).exists()
    assert not ModuleIssue.objects.filter(issue_id=live.id).exists()
    assert CycleIssue.objects.filter(issue_id=archived.id).exists()
    assert ModuleIssue.objects.filter(issue_id=archived.id).exists()


@pytest.mark.django_db
def test_bulk_delete_skips_issue_unarchived_after_candidate_capture(
    session_client, workspace, project, state, create_user
):
    live = _issue(workspace, project, state, create_user, "Live")
    archived = _issue(workspace, project, state, create_user, "Archived")
    Issue.objects.filter(pk=archived.id).update(archived_at=timezone.now().date())
    real_now = timezone.now

    def unarchive_then_now():
        # The archived issue is requested, but it is not a candidate at capture.
        Issue.objects.filter(pk=archived.id).update(archived_at=None)
        return real_now()

    with (
        mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity,
        mock.patch("plane.app.views.issue.base.timezone.now", side_effect=unarchive_then_now),
    ):
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {"issue_ids": [str(live.id), str(archived.id)]},
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["message"] == "1 issues were deleted"
    assert _deleted_event_ids(webhook_activity) == [str(live.id)]
    assert Issue.issue_objects.filter(pk=archived.id, deleted_at__isnull=True).exists()


def _auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _wait_for_lock_waiters(count, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with connection.cursor() as cursor:
            # pg_locks is live; pg_stat_activity freezes inside this transaction.
            cursor.execute("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted")
            if cursor.fetchone()[0] >= count:
                return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {count} lock waiters")


def _run_while_row_locked(model, pk, targets):
    errors = []

    def run(target):
        try:
            target()
        except Exception as exc:  # noqa: BLE001 - surface thread failures in the assertion
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=(target,)) for target in targets]
    wait_error = None
    with transaction.atomic():
        model.all_objects.select_for_update().get(pk=pk)
        for thread in threads:
            thread.start()
        try:
            _wait_for_lock_waiters(len(threads))
        except AssertionError as exc:
            wait_error = exc
    for thread in threads:
        thread.join(timeout=10)
        assert not thread.is_alive()
    if wait_error is not None:
        raise wait_error
    assert errors == []


@pytest.mark.django_db(transaction=True)
def test_concurrent_app_delete_queues_one_issue_deleted_webhook(workspace, project, state, create_user):
    issue = _issue(workspace, project, state, create_user, "Concurrent")
    statuses = []

    def delete_issue():
        client = _auth_client(create_user)
        response = client.delete(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/")
        statuses.append(response.status_code)

    with (
        mock.patch("plane.app.views.issue.base.issue_activity"),
        mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity,
        mock.patch("plane.app.views.issue.base.soft_delete_related_objects"),
    ):
        _run_while_row_locked(Issue, issue.id, [delete_issue, delete_issue])

    assert statuses == [status.HTTP_204_NO_CONTENT, status.HTTP_204_NO_CONTENT]
    assert _deleted_event_ids(webhook_activity) == [str(issue.id)]
    assert Issue.all_objects.filter(pk=issue.id, deleted_at__isnull=False).count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_bulk_delete_queues_one_issue_deleted_webhook(workspace, project, state, create_user):
    issue = _issue(workspace, project, state, create_user, "Concurrent bulk")
    statuses = []

    def delete_issue():
        client = _auth_client(create_user)
        response = client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {"issue_ids": [str(issue.id)]},
            format="json",
        )
        statuses.append(response.status_code)

    with mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity:
        _run_while_row_locked(Issue, issue.id, [delete_issue, delete_issue])

    assert statuses == [status.HTTP_200_OK, status.HTTP_200_OK]
    assert _deleted_event_ids(webhook_activity) == [str(issue.id)]
    assert Issue.all_objects.filter(pk=issue.id, deleted_at__isnull=False).count() == 1


@pytest.mark.django_db
def test_app_intake_delete_queues_issue_deleted_webhook(session_client, workspace, project, state, create_user):
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    issue = Issue(name="Intake issue", workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    IntakeIssue.objects.create(
        intake=intake, issue=issue, project=project, workspace=workspace, status=-2, created_by=create_user
    )

    with mock.patch("plane.app.views.intake.base.webhook_activity") as webhook_activity:
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    assert _deleted_event_ids(webhook_activity) == [str(issue.id)]
