# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Rolled-up progress of the module tree: descendants, inherited sub-work items and the plan gate."""

from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import FEATURE_NOT_IN_PLAN_CODE, MODULE_HIERARCHY_FLAG_CODE
from plane.db.models import Issue, Module, ModuleIssue, Project, ProjectMember, State
from plane.utils.module_rollup import module_scope


@pytest.fixture(autouse=True)
def quiet_tasks():
    with mock.patch("plane.app.views.module.base.recent_visited_task"):
        yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Roll",
        identifier="ROL",
        workspace=workspace,
        created_by=create_user,
        module_view=True,
        module_epic_enabled=True,
        module_story_enabled=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def tree(project):
    """epic > story > feature, a work item on each of two levels and a chain of sub-work items."""
    open_state = State.objects.create(name="Todo", group="unstarted", project=project, color="#000")
    done = State.objects.create(name="Done", group="completed", project=project, color="#000")
    epic = Module.objects.create(
        name="epic",
        level="epic",
        project=project,
        start_date=timezone.now().date() - timedelta(days=2),
        target_date=timezone.now().date() + timedelta(days=2),
    )
    story = Module.objects.create(name="story", level="story", project=project, parent=epic)
    feature = Module.objects.create(name="feature", project=project, parent=story)
    other = Module.objects.create(name="other", project=project)

    def issue(name, state=open_state, parent=None, module=None):
        item = Issue.objects.create(name=name, project=project, state=state, parent=parent)
        if module:
            ModuleIssue.objects.create(module=module, issue=item, project=project)
        return item

    task = issue("task", module=feature)
    sub = issue("sub", state=done, parent=task)
    subsub = issue("subsub", parent=sub)
    moved = issue("moved", parent=task, module=other)
    on_story = issue("on story", state=done, module=story)
    # the save path rolls states up: put back the hand-built mix of done and open levels
    Issue.objects.filter(pk=sub.pk).update(state=done)
    # linked at two places of the same branch: counted once
    ModuleIssue.objects.create(module=epic, issue=on_story, project=project)
    return {
        "epic": epic,
        "story": story,
        "feature": feature,
        "other": other,
        "task": task,
        "sub": sub,
        "subsub": subsub,
        "moved": moved,
        "on_story": on_story,
    }


def _url(project, tail=""):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/{tail}"


def _refuse():
    FeatureFlag.objects.update_or_create(
        code=MODULE_HIERARCHY_FLAG_CODE, defaults={"name": "hierarchy", "is_active": True}
    )


@pytest.mark.contract
@pytest.mark.django_db
def test_scope_covers_descendants_and_inheriting_sub_work_items(project, tree):
    scope = module_scope(project.id, [tree["epic"].id, tree["feature"].id, tree["other"].id])
    inherited = {tree[name].id for name in ("task", "sub", "subsub")}

    assert scope[tree["feature"].id] == inherited
    assert scope[tree["epic"].id] == inherited | {tree["on_story"].id}
    assert scope[tree["other"].id] == {tree["moved"].id}


@pytest.mark.contract
@pytest.mark.django_db
def test_scope_stops_on_a_parent_loop(project, tree):
    Issue.objects.filter(pk=tree["task"].pk).update(parent=tree["subsub"])

    assert len(module_scope(project.id, [tree["feature"].id])[tree["feature"].id]) == 3


@pytest.mark.contract
@pytest.mark.django_db
def test_hierarchy_progress_counts_each_work_item_once(session_client, project, tree):
    response = session_client.get(_url(project, "modules/hierarchy-progress/"))

    assert response.status_code == status.HTTP_200_OK
    epic = response.data[str(tree["epic"].id)]
    assert (epic["total_issues"], epic["completed_issues"], epic["unstarted_issues"]) == (4, 2, 2)
    assert response.data[str(tree["other"].id)]["total_issues"] == 1


@pytest.mark.contract
@pytest.mark.django_db
def test_detail_and_list_can_read_the_rolled_up_scope(session_client, project, tree):
    epic = tree["epic"]
    direct = session_client.get(_url(project, f"modules/{epic.id}/"))
    rolled = session_client.get(_url(project, f"modules/{epic.id}/?include_descendants=true"))

    assert rolled.status_code == status.HTTP_200_OK, rolled.data
    assert "rollup" not in direct.data
    assert direct.data["total_issues"] == rolled.data["total_issues"] == 1
    assert rolled.data["rollup"]["total_issues"] == 4
    today = str(timezone.now().date())
    assert rolled.data["distribution"]["completion_chart"][today] is not None

    issues = _url(project, f"modules/{epic.id}/issues/")
    assert session_client.get(issues).data["total_count"] == 1
    assert session_client.get(issues + "?include_descendants=true").data["total_count"] == 4


@pytest.mark.contract
@pytest.mark.django_db
def test_a_sub_work_item_without_a_module_inherits(session_client, project, tree):
    def effective(name):
        return session_client.get(_url(project, f"issues/{tree[name].id}/effective-modules/")).data

    assert effective("subsub") == {"module_ids": [tree["feature"].id], "inherited_from": tree["task"].id}
    assert effective("moved") == {"module_ids": [tree["other"].id], "inherited_from": None}


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_the_rolled_up_reads_are_refused(session_client, project, tree):
    _refuse()
    epic = tree["epic"]

    for tail in (
        "modules/hierarchy-progress/",
        f"modules/{epic.id}/?include_descendants=true",
        f"modules/{epic.id}/issues/?include_descendants=true",
        f"issues/{tree['sub'].id}/effective-modules/",
    ):
        response = session_client.get(_url(project, tail))
        assert response.status_code == status.HTTP_403_FORBIDDEN, tail
        assert response.data["code"] == FEATURE_NOT_IN_PLAN_CODE

    # the direct numbers stay as they are today
    assert session_client.get(_url(project, f"modules/{epic.id}/issues/")).status_code == status.HTTP_200_OK
