# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A work item follows the state of its sub-work items, behind a plan flag."""

import logging

import pytest
from django.utils import timezone

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import STATE_ROLLUP_FLAG_CODE
from plane.db.models import Issue, Project, ProjectMember, State
from plane.utils.state_rollup import propagate_from_issue


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Roll", identifier="ROL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def states(project):
    made = {}
    for group in ("backlog", "unstarted", "started", "completed", "cancelled"):
        made[group] = State.objects.create(name=group, color="#000000", group=group, project=project)
    return made


def _issue(project, name, state, parent=None):
    return Issue.objects.create(name=name, project=project, state=state, parent=parent)


def _move(issue, state):
    """Set the state without the save path: this task walks only when told to."""
    Issue.objects.filter(pk=issue.pk).update(state=state)


def _state_of(issue):
    issue.refresh_from_db()
    return issue.state.group


@pytest.mark.contract
@pytest.mark.django_db
def test_all_children_done_completes_parent(project, states):
    parent = _issue(project, "P", states["started"])
    a = _issue(project, "A", states["started"], parent=parent)
    b = _issue(project, "B", states["started"], parent=parent)

    _move(a, states["completed"])
    propagate_from_issue(a.pk)
    assert _state_of(parent) == "started"  # one open child

    _move(b, states["completed"])
    propagate_from_issue(b.pk)
    assert _state_of(parent) == "completed"
    assert parent.completed_at is not None


@pytest.mark.contract
@pytest.mark.django_db
def test_reopened_child_reverts_auto_completed_parent(project, states):
    parent = _issue(project, "P", states["started"])
    a = _issue(project, "A", states["completed"], parent=parent)
    b = _issue(project, "B", states["completed"], parent=parent)
    propagate_from_issue(a.pk)
    assert _state_of(parent) == "completed"

    _move(b, states["started"])
    propagate_from_issue(b.pk)
    assert _state_of(parent) == "started"
    assert parent.completed_at is None


@pytest.mark.contract
@pytest.mark.django_db
def test_cancelled_child_does_not_block_parent_done(project, states):
    parent = _issue(project, "P", states["started"])
    a = _issue(project, "A", states["completed"], parent=parent)
    _issue(project, "B", states["cancelled"], parent=parent)

    propagate_from_issue(a.pk)

    assert _state_of(parent) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_change_climbs_through_ancestors_and_stops_where_nothing_changes(project, states):
    root = _issue(project, "root", states["started"])
    middle = _issue(project, "middle", states["started"], parent=root)
    other = _issue(project, "other", states["started"], parent=root)
    leaf = _issue(project, "leaf", states["started"], parent=middle)

    _move(leaf, states["completed"])
    propagate_from_issue(leaf.pk)

    assert _state_of(middle) == "completed"
    assert _state_of(root) == "started"  # `other` is still open
    assert _state_of(other) == "started"


@pytest.mark.contract
@pytest.mark.django_db
def test_cyclic_parent_chain_terminates(project, states):
    a = _issue(project, "A", states["started"])
    b = _issue(project, "B", states["started"])
    Issue.objects.filter(pk=a.pk).update(parent=b)
    Issue.objects.filter(pk=b.pk).update(parent=a)
    _move(a, states["completed"])

    propagate_from_issue(a.pk)

    assert _state_of(b) == "completed"
    assert _state_of(a) == "completed"  # the walk never recomputes the node it starts from


@pytest.mark.contract
@pytest.mark.django_db
def test_missing_target_state_leaves_parent_and_stops(project, states, workspace, create_user, caplog):
    bare = Project.objects.create(name="Bare", identifier="BAR", workspace=workspace, created_by=create_user)
    only_started = State.objects.create(name="started", color="#000000", group="started", project=bare)
    parent = _issue(bare, "P", only_started)  # its project has no completed state
    a = _issue(project, "A", states["completed"], parent=parent)
    states_before = State.objects.count()

    with caplog.at_level(logging.WARNING, logger="plane.worker"):
        propagate_from_issue(a.pk)

    assert _state_of(parent) == "started"
    assert f"project {bare.pk} has no completed state, work item {parent.pk} left as is" in caplog.text
    assert State.objects.count() == states_before


@pytest.mark.contract
@pytest.mark.django_db
def test_nothing_changes_when_flag_is_off(project, states, workspace):
    # An ACTIVE flag row with no plan grant means "off": the gate rejects a workspace whose plan is not granted it.
    FeatureFlag.objects.update_or_create(code=STATE_ROLLUP_FLAG_CODE, defaults={"name": "roll", "is_active": True})
    parent = _issue(project, "P", states["started"])
    a = _issue(project, "A", states["completed"], parent=parent)

    propagate_from_issue(a.pk)

    assert _state_of(parent) == "started"


@pytest.mark.contract
@pytest.mark.django_db
def test_moving_child_to_another_parent_updates_both_parents(project, states):
    old_parent = _issue(project, "old", states["started"])
    _issue(project, "stays", states["completed"], parent=old_parent)
    mover = _issue(project, "mover", states["started"], parent=old_parent)
    new_parent = _issue(project, "new", states["started"])
    _issue(project, "done", states["completed"], parent=new_parent)
    assert _state_of(old_parent) == "started"
    assert _state_of(new_parent) == "completed"

    mover.parent = new_parent
    mover.save()

    assert _state_of(old_parent) == "completed"  # only the done child is left
    assert _state_of(new_parent) == "started"  # it gained an open child


@pytest.mark.contract
@pytest.mark.django_db
def test_soft_deleting_last_open_child_completes_parent(project, states):
    parent = _issue(project, "P", states["started"])
    _issue(project, "done", states["completed"], parent=parent)
    open_child = _issue(project, "open", states["started"], parent=parent)
    assert _state_of(parent) == "started"

    open_child.delete()

    assert _state_of(parent) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_plain_save_of_child_state_updates_parent(project, states):
    parent = _issue(project, "P", states["started"])
    child = _issue(project, "C", states["started"], parent=parent)

    child.state = states["completed"]
    child.save()

    assert _state_of(parent) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_archiving_last_open_child_completes_parent(project, states):
    parent = _issue(project, "P", states["started"])
    _issue(project, "done", states["completed"], parent=parent)
    open_child = _issue(project, "open", states["started"], parent=parent)
    assert _state_of(parent) == "started"

    open_child.archived_at = timezone.now().date()
    open_child.save()

    assert _state_of(parent) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_new_open_child_reverts_done_parent(project, states):
    parent = _issue(project, "P", states["started"])
    _issue(project, "done", states["completed"], parent=parent)
    assert _state_of(parent) == "completed"

    _issue(project, "new", states["unstarted"], parent=parent)
    assert _state_of(parent) == "unstarted"  # no open child is in progress

    parent_done = _issue(project, "P2", states["started"])
    _issue(project, "done2", states["completed"], parent=parent_done)
    assert _state_of(parent_done) == "completed"

    _issue(project, "wip", states["started"], parent=parent_done)
    assert _state_of(parent_done) == "started"  # an open child is in progress


@pytest.mark.contract
@pytest.mark.django_db
def test_plain_save_does_nothing_when_flag_is_off(project, states):
    FeatureFlag.objects.update_or_create(code=STATE_ROLLUP_FLAG_CODE, defaults={"name": "roll", "is_active": True})
    parent = _issue(project, "P", states["started"])
    child = _issue(project, "C", states["started"], parent=parent)

    child.state = states["completed"]
    child.save()

    assert _state_of(parent) == "started"


@pytest.mark.contract
@pytest.mark.django_db
def test_auto_close_updates_parent_and_module(project, states):
    """Review Focus 3: the nightly close writes with bulk_update, so it must walk up on its own."""
    from datetime import timedelta
    from unittest import mock

    from plane.bgtasks.issue_automation_task import close_old_issues
    from plane.db.models import Module, ModuleIssue

    project.close_in = 1
    project.default_state = states["completed"]
    project.save()

    parent = _issue(project, "parent", states["started"])
    done = _issue(project, "done", states["completed"], parent=parent)
    stale = _issue(project, "stale", states["started"], parent=parent)
    module = Module.objects.create(
        name="M", project=project, status="in-progress", target_date=timezone.now().date() - timedelta(days=1)
    )
    ModuleIssue.objects.create(module=module, issue=stale, project=project)
    Issue.objects.filter(pk=stale.pk).update(updated_at=timezone.now() - timedelta(days=60))
    assert _state_of(parent) == "started"

    with mock.patch("plane.bgtasks.issue_automation_task.issue_activity"):
        close_old_issues()

    assert _state_of(stale) == "completed"
    assert _state_of(parent) == "completed"
    module.refresh_from_db()
    assert module.status == "completed"
    assert done.pk


@pytest.mark.contract
@pytest.mark.django_db
def test_bulk_reparent_updates_old_and_new_parent(session_client, workspace, project, states):
    from unittest import mock

    old_parent = _issue(project, "old", states["backlog"])
    new_parent = _issue(project, "new", states["backlog"])
    _issue(project, "done", states["completed"], parent=old_parent)
    moving = _issue(project, "moving", states["started"], parent=old_parent)
    _issue(project, "other done", states["completed"], parent=new_parent)
    assert _state_of(new_parent) == "completed"
    assert _state_of(old_parent) == "started"

    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{new_parent.id}/sub-issues/"
    with mock.patch("plane.app.views.issue.sub_issue.issue_activity"):
        response = session_client.post(url, {"sub_issue_ids": [str(moving.id)]}, format="json")

    assert response.status_code == 200
    assert _state_of(old_parent) == "completed"  # the open child left
    assert _state_of(new_parent) == "started"  # an open child arrived


@pytest.mark.contract
@pytest.mark.django_db
def test_bulk_archive_updates_parent(session_client, workspace, project, states):
    from unittest import mock

    parent = _issue(project, "parent", states["backlog"])
    keep = _issue(project, "keep", states["completed"], parent=parent)
    gone = _issue(project, "gone", states["completed"], parent=parent)
    Issue.objects.filter(pk=parent.pk).update(state=states["started"])
    assert keep.pk

    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-archive-issues/"
    with mock.patch("plane.app.views.issue.archive.issue_activity"):
        response = session_client.post(url, {"issue_ids": [str(gone.id)]}, format="json")

    assert response.status_code == 200
    assert _state_of(parent) == "completed"
