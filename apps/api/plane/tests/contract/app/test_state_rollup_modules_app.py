# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A module follows its work items and child modules, behind a plan flag."""

import pytest
from django.utils import timezone

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import STATE_ROLLUP_FLAG_CODE
from plane.db.models import Issue, Module, ModuleIssue, Project, ProjectMember, State
from plane.utils.state_rollup import _recompute_module, _recompute_modules_containing, propagate_from_module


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


@pytest.fixture
def module(project):
    return Module.objects.create(name="M", project=project, status="in-progress")


def _task(project, module, state, name="T"):
    item = Issue.objects.create(name=name, project=project, state=state)
    ModuleIssue.objects.create(module=module, issue=item, project=project)
    return item


def _status(module):
    module.refresh_from_db()
    return module.status


@pytest.mark.contract
@pytest.mark.django_db
def test_module_completes_when_all_its_tasks_complete(project, states, module):
    a = _task(project, module, states["started"], "A")
    b = _task(project, module, states["started"], "B")

    Issue.objects.filter(pk=a.pk).update(state=states["completed"])
    _recompute_modules_containing(a.pk)
    assert _status(module) == "in-progress"  # b is still open

    Issue.objects.filter(pk=b.pk).update(state=states["completed"])
    _recompute_modules_containing(b.pk)
    assert _status(module) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_removing_last_open_task_completes_module(project, states, module):
    _task(project, module, states["completed"], "A")
    open_item = _task(project, module, states["started"], "B")
    assert _recompute_module(module) is False

    ModuleIssue.objects.filter(module=module, issue=open_item).delete()
    assert _recompute_module(module) is True
    assert _status(module) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_module_reverts_to_in_progress_when_open_task_added(project, states, module):
    _task(project, module, states["completed"], "A")
    assert _recompute_module(module) is True
    assert _status(module) == "completed"

    _task(project, module, states["unstarted"], "B")
    assert _recompute_module(module) is True
    assert _status(module) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_parent_module_completes_when_child_modules_complete(project, states):
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    one = Module.objects.create(name="one", project=project, parent=epic, status="in-progress")
    two = Module.objects.create(name="two", project=project, parent=epic, status="in-progress")
    a = _task(project, one, states["completed"], "A")
    b = _task(project, two, states["started"], "B")

    _recompute_modules_containing(a.pk)
    assert _status(one) == "completed"
    assert _status(epic) == "in-progress"  # child two is still open

    Issue.objects.filter(pk=b.pk).update(state=states["completed"])
    _recompute_modules_containing(b.pk)
    assert _status(two) == "completed"
    assert _status(epic) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_direct_tasks_of_parent_module_block_completion(project, states):
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    _task(project, epic, states["started"], "direct")
    child = Module.objects.create(name="child", project=project, parent=epic, status="completed")

    assert _recompute_module(epic) is False
    assert _status(epic) == "in-progress"
    assert _status(child) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_cancelled_members_and_archived_modules_are_ignored(project, states, module):
    _task(project, module, states["completed"], "A")
    _task(project, module, states["cancelled"], "B")
    assert _recompute_module(module) is True
    assert _status(module) == "completed"

    archived = Module.objects.create(name="old", project=project, status="in-progress", archived_at=timezone.now())
    _task(project, archived, states["completed"], "C")
    assert _recompute_module(archived) is False
    assert _status(archived) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_flag_off_writes_nothing(project, states, module):
    # An ACTIVE flag row with no plan grant means "off": the gate rejects a workspace whose plan is not granted it.
    FeatureFlag.objects.update_or_create(code=STATE_ROLLUP_FLAG_CODE, defaults={"name": "roll", "is_active": True})
    a = _task(project, module, states["completed"], "A")

    _recompute_modules_containing(a.pk)
    assert _status(module) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_flag_off_module_walk_writes_nothing(project, states):
    FeatureFlag.objects.update_or_create(code=STATE_ROLLUP_FLAG_CODE, defaults={"name": "roll", "is_active": True})
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    child = Module.objects.create(name="child", project=project, parent=epic, status="in-progress")
    Module.objects.filter(pk=child.pk).update(status="completed")

    propagate_from_module(child.pk)

    assert _status(epic) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_parent_module_ignores_archived_and_cancelled_children(project, states):
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    Module.objects.create(
        name="archived", project=project, parent=epic, status="in-progress", archived_at=timezone.now()
    )
    Module.objects.create(name="cancelled", project=project, parent=epic, status="cancelled")
    assert _status(epic) == "in-progress"

    Module.objects.create(name="done", project=project, parent=epic, status="completed")

    assert _status(epic) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_module_parent_recomputed_when_child_module_status_changes(project, states):
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    one = Module.objects.create(name="one", project=project, parent=epic, status="in-progress")
    two = Module.objects.create(name="two", project=project, parent=epic, status="in-progress")

    one.status = "completed"
    one.save()
    assert _status(epic) == "in-progress"  # two is still open

    two.status = "completed"
    two.save()
    assert _status(epic) == "completed"

    two.status = "in-progress"
    two.save()
    assert _status(epic) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_archiving_last_open_child_module_completes_parent(project, states):
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    Module.objects.create(name="done", project=project, parent=epic, status="completed")
    open_child = Module.objects.create(name="open", project=project, parent=epic, status="in-progress")
    assert _status(epic) == "in-progress"

    open_child.archived_at = timezone.now()
    open_child.save()

    assert _status(epic) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_soft_deleting_last_open_member_completes_module(project, states, module):
    _task(project, module, states["completed"], "done")
    open_item = _task(project, module, states["started"], "open")
    assert _status(module) == "in-progress"

    open_item.delete()

    assert _status(module) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_module_save_does_nothing_when_flag_is_off(project, states):
    FeatureFlag.objects.update_or_create(code=STATE_ROLLUP_FLAG_CODE, defaults={"name": "roll", "is_active": True})
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    child = Module.objects.create(name="child", project=project, parent=epic, status="in-progress")

    child.status = "completed"
    child.save()

    assert _status(epic) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_moving_module_to_another_parent_updates_both_parents(project, states):
    old_epic = Module.objects.create(name="old", project=project, status="in-progress")
    Module.objects.create(name="done", project=project, parent=old_epic, status="completed")
    mover = Module.objects.create(name="mover", project=project, parent=old_epic, status="in-progress")
    new_epic = Module.objects.create(name="new", project=project, status="in-progress")
    Module.objects.create(name="done2", project=project, parent=new_epic, status="completed")
    assert _status(new_epic) == "completed"

    mover.parent = new_epic
    mover.save()

    assert _status(old_epic) == "completed"
    assert _status(new_epic) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_saving_a_task_updates_its_module(project, states, module):
    a = _task(project, module, states["started"], "A")

    a.state = states["completed"]
    a.save()

    assert _status(module) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_bulk_add_to_module_reopens_completed_module(session_client, workspace, project, states, module):
    from unittest import mock

    _task(project, module, states["completed"], "A")
    _recompute_module(module)
    assert _status(module) == "completed"
    open_item = Issue.objects.create(name="B", project=project, state=states["started"])

    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/modules/{module.id}/issues/"
    with mock.patch("plane.app.views.module.issue.issue_activity"):
        response = session_client.post(url, {"issues": [str(open_item.id)]}, format="json")

    assert response.status_code == 201
    assert _status(module) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_issue_modules_post_adds_and_removes_membership(session_client, workspace, project, states, module):
    from unittest import mock

    done = _task(project, module, states["completed"], "A")
    other = Module.objects.create(name="other", project=project, status="completed")
    _task(project, other, states["completed"], "C")
    open_item = _task(project, module, states["started"], "B")
    assert _recompute_module(other) is False

    # open_item leaves `module` (which completes) and joins `other` (which reopens)
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{open_item.id}/modules/"
    with mock.patch("plane.app.views.module.issue.issue_activity"):
        response = session_client.post(
            url, {"modules": [str(other.id)], "removed_modules": [str(module.id)]}, format="json"
        )

    assert response.status_code == 201
    assert _status(module) == "completed"
    assert _status(other) == "in-progress"
    assert done.pk


@pytest.mark.contract
@pytest.mark.django_db
def test_module_issue_destroy_completes_module(session_client, workspace, project, states, module):
    from unittest import mock

    _task(project, module, states["completed"], "A")
    open_item = _task(project, module, states["started"], "B")
    assert _status(module) == "in-progress"

    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/modules/{module.id}/issues/{open_item.id}/"
    with mock.patch("plane.app.views.module.issue.issue_activity"):
        response = session_client.delete(url)

    assert response.status_code == 204
    assert _status(module) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_module_delete_recomputes_former_parent(session_client, workspace, project, states):
    from unittest import mock

    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    open_child = Module.objects.create(name="open", project=project, parent=epic, status="in-progress")
    done_child = Module.objects.create(name="done", project=project, parent=epic, status="completed")
    _task(project, open_child, states["started"], "A")
    _task(project, done_child, states["completed"], "B")
    assert _status(epic) == "in-progress"

    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/modules/{open_child.id}/"
    with mock.patch("plane.app.views.module.base.issue_activity"):
        response = session_client.delete(url)

    assert response.status_code == 204
    assert _status(epic) == "completed"



@pytest.mark.contract
@pytest.mark.django_db
def test_bulk_entry_points_write_nothing_when_flag_is_off(project, states, module):
    # An ACTIVE flag row with no plan grant means "off": the gate rejects a workspace whose plan is not granted it.
    FeatureFlag.objects.update_or_create(code=STATE_ROLLUP_FLAG_CODE, defaults={"name": "roll", "is_active": True})
    from plane.utils.state_rollup import propagate_for_changed_issues, propagate_for_changed_modules

    item = _task(project, module, states["completed"], "A")
    epic = Module.objects.create(name="epic", project=project, status="in-progress")
    Module.objects.filter(pk=module.pk).update(parent=epic)

    propagate_for_changed_issues([item.pk, item.pk])
    propagate_for_changed_modules([module.pk])

    assert _status(module) == "in-progress"
    assert _status(epic) == "in-progress"


@pytest.mark.contract
@pytest.mark.django_db
def test_bulk_delete_updates_parent_and_module(session_client, workspace, project, states, module):
    parent = Issue.objects.create(name="P", project=project, state=states["started"])
    Issue.objects.create(name="done", project=project, state=states["completed"], parent=parent)
    open_child = Issue.objects.create(name="open", project=project, state=states["started"], parent=parent)
    ModuleIssue.objects.create(module=module, issue=open_child, project=project)
    finished = Issue.objects.create(name="X", project=project, state=states["completed"])
    ModuleIssue.objects.create(module=module, issue=finished, project=project)
    _recompute_module(module)
    assert _status(module) == "in-progress"

    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/"
    response = session_client.delete(url, {"issue_ids": [str(open_child.id)]}, format="json")

    assert response.status_code == 200
    parent.refresh_from_db()
    assert parent.state.group == "completed"
    assert _status(module) == "completed"
